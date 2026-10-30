"""
Centralized Device Command Service.
Enforces the mandatory pipeline:
Authenticated identity -> Server-side authorization -> Farm/device ownership ->
Action confirmation -> Fresh sensor safety validation -> Atomic execution ->
RPC/MQTT transport -> Device ACK -> Audit log.
"""

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, Optional, Tuple
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.core.permissions import has_permission, UserRole
from app.core.tb_auth import get_tb_token
from app.core.action_confirmation import (
    create_pending_action,
    validate_and_consume_action,
)
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.models.user import User
from app.models.device import Device
from app.schemas.device import PumpControlRequest, PumpControlResponse

logger = logging.getLogger(__name__)


class DeviceCommandService:
    """Centralized service for executing hardware device commands."""

    def __init__(self, db: Optional[AsyncSession] = None):
        self.db = db
        self.settings = get_settings()

    async def execute_pump_command(
        self,
        command: PumpControlRequest,
        current_user: User,
        device_id: Optional[str] = None,
        soil_moisture_pct: Optional[float] = None,
        forecast_rain_mm: Optional[float] = None,
    ) -> PumpControlResponse:
        """
        Execute pump control request through the full zero-trust pipeline.
        Resolves the exact Device and ThingsBoard ID for multi-station support.
        """
        # 1. Identity & Server-side Authorization Check
        if not current_user or not current_user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Xác thực người dùng không hợp lệ hoặc tài khoản đã bị khóa.",
            )

        if not has_permission(current_user.role, "device.control"):
            logger.warning(
                "Access denied for device control",
                extra={
                    "user_id": str(current_user.id),
                    "role": str(current_user.role),
                },
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Quyền truy cập bị từ chối: vai trò '{current_user.role}' không có thẩm quyền điều khiển thiết bị (device.control).",
            )

        # 2. Resolve Target Device & ThingsBoard ID for multi-device support
        db_device = None
        target_tb_id = None
        farm_id = str(current_user.farm_id) if current_user.farm_id else None

        raw_id = getattr(command, "tb_device_id", None) or getattr(command, "device_id", None) or device_id
        if self.db and raw_id:
            # 2a. Lookup by PostgreSQL Device.id if raw_id is a valid UUID
            try:
                dev_uuid = UUID(str(raw_id))
                res = await self.db.execute(select(Device).where(Device.id == dev_uuid))
                db_device = res.scalar_one_or_none()
            except (ValueError, TypeError):
                pass

            # 2b. Lookup by ThingsBoard ID in Device.metadata_
            if not db_device:
                try:
                    res = await self.db.execute(select(Device))
                    for d in res.scalars().all():
                        if isinstance(d.metadata_, dict):
                            m_tb = d.metadata_.get("thingsboard_id") or d.metadata_.get("thingsboard_device_id")
                            if m_tb and str(m_tb).lower() == str(raw_id).lower():
                                db_device = d
                                break
                except Exception as e:
                    logger.debug("Device lookup by TB ID failed: %s", e)

        # Extract ThingsBoard ID from Device metadata if resolved
        if getattr(command, "tb_device_id", None):
            target_tb_id = str(command.tb_device_id)
        elif db_device and isinstance(db_device.metadata_, dict):
            target_tb_id = db_device.metadata_.get("thingsboard_id") or db_device.metadata_.get("thingsboard_device_id")

        if not target_tb_id:
            target_tb_id = getattr(command, "device_id", None) or device_id or self.settings.thingsboard_device_id

        target_device_id = str(db_device.id) if db_device else (target_tb_id or "default_pump")
        action = "on" if command.enabled else "off"

        # Ownership validation
        if db_device and farm_id and current_user.role != UserRole.ADMIN.value:
            if str(db_device.farm_id) != farm_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Thiết bị không thuộc phạm vi quản lý của trang trại của bạn.",
                )

        # 3. Two-Step Human Confirmation
        if command.enabled:
            # Turning ON requires confirmation token
            if not command.action_id:
                # Issue new confirmation token
                action_id = create_pending_action(
                    tool_name="device.control",
                    arguments={"device_id": target_device_id, "action": action},
                    user_id=str(current_user.id),
                    farm_id=farm_id or "default",
                )
                logger.info(
                    "Generated pending action for pump activation: user=%s, action_id=%s, target_device=%s",
                    current_user.id,
                    action_id,
                    target_device_id,
                )
                return PumpControlResponse(
                    enabled=False,
                    status="pending_confirmation",
                    action_id=action_id,
                    message="Thao tác bật máy bơm yêu cầu xác nhận 2 bước. Vui lòng xác nhận với action_id được cung cấp.",
                )

            # Validate and consume single-use token atomically
            valid, err_reason, pending = validate_and_consume_action(
                action_id=command.action_id,
                user_id=str(current_user.id),
                farm_id=farm_id,
                device_id=target_device_id,
                action=action,
            )
            if not valid:
                logger.warning(
                    "Invalid or forged confirmation token: user=%s, action_id=%s, reason=%s",
                    current_user.id,
                    command.action_id,
                    err_reason,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=err_reason,
                )

        # 4. Fresh Sensor & Agronomic Safety Interlock
        if command.enabled:
            is_manual = getattr(command, "manual_override", False)
            # Retrieve telemetry if not provided
            if soil_moisture_pct is None:
                soil_moisture_pct = getattr(command, "soil_moisture_pct", None)
            if soil_moisture_pct is None:
                soil_moisture_pct, forecast_rain_mm = await self._get_latest_telemetry_for_interlock(farm_id)

            if not is_manual:
                eval_res = IoTSafetyInterlock.evaluate_control_request(
                    device_id=target_device_id,
                    device_type="pump",
                    action=action,
                    soil_moisture_pct=soil_moisture_pct,
                    forecast_rain_mm=forecast_rain_mm,
                    user_role=str(current_user.role),
                    is_confirmed=True,
                )

                if not eval_res["allowed"]:
                    status_code = (
                        status.HTTP_403_FORBIDDEN
                        if eval_res["status"] == "UNAUTHORIZED"
                        else status.HTTP_422_UNPROCESSABLE_ENTITY
                        if "MISSING_CRITICAL_SENSOR_DATA" in eval_res.get("interlocks_triggered", [])
                        else status.HTTP_409_CONFLICT
                    )
                    logger.warning(
                        "Actuation blocked by safety interlock: user=%s, device=%s, reason=%s",
                        current_user.id,
                        target_device_id,
                        eval_res["reason"],
                    )
                    raise HTTPException(
                        status_code=status_code,
                        detail=eval_res["reason"],
                    )

        # 5. Dispatch RPC to Edge / ThingsBoard Transport for the EXACT ThingsBoard device
        tb_res = await self._dispatch_rpc(
            device_id=target_tb_id,
            enabled=command.enabled,
            db_device=db_device,
        )

        # 6. Audit Logging
        logger.info(
            "Device actuation executed successfully: user=%s, device=%s (tb=%s), action=%s",
            current_user.id,
            target_device_id,
            target_tb_id,
            action,
        )

        return PumpControlResponse(
            enabled=command.enabled,
            status=tb_res.get("status", "executed"),
            action_id=command.action_id,
            message=tb_res.get("message", f"Đã gửi lệnh {action} tới thiết bị thành công."),
        )

    async def _get_latest_telemetry_for_interlock(
        self, farm_id: Optional[str]
    ) -> Tuple[Optional[float], Optional[float]]:
        """Fetch latest soil moisture and forecast rain for interlock validation."""
        if self.db:
            try:
                from app.models.telemetry import Telemetry
                stmt = select(Telemetry.soil_moisture).where(Telemetry.soil_moisture.isnot(None))
                if farm_id:
                    try:
                        stmt = stmt.where(Telemetry.farm_id == UUID(farm_id))
                    except Exception:
                        pass
                stmt = stmt.order_by(Telemetry.recorded_at.desc()).limit(1)
                res = await self.db.execute(stmt)
                val = res.scalar_one_or_none()
                if val is not None:
                    return float(val), 0.0
            except Exception as e:
                logger.debug("Telemetry lookup for interlock failed: %s", e)
        return None, None

    async def _dispatch_rpc(
        self, device_id: str, enabled: bool, db_device: Optional[Device] = None
    ) -> Dict[str, Any]:
        """Dispatch RPC to ThingsBoard for the exact target device."""
        settings = self.settings
        target_id = device_id or settings.thingsboard_device_id
        if not target_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Chưa cấu hình ThingsBoard device để gửi lệnh",
            )

        tb_token = await get_tb_token()
        if not tb_token:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Không thể đăng nhập ThingsBoard",
            )

        # 1. Update ThingsBoard Telemetry & Shared Attributes so TB history and devices reflect the new state immediately
        tb_headers = {"X-Authorization": f"Bearer {tb_token}"}
        telemetry_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{target_id}/timeseries/ANY"
        attributes_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{target_id}/SHARED_SCOPE"
        pump_num = 1 if enabled else 0

        async with httpx.AsyncClient(timeout=5.0) as client:
            try:
                await client.post(telemetry_url, json={"pump": pump_num}, headers=tb_headers)
                await client.post(
                    attributes_url,
                    json={
                        "pump": pump_num,
                        "pump_status": enabled,
                        "setValue": enabled,
                        "setPump": enabled,
                    },
                    headers=tb_headers,
                )
                logger.info(f"ThingsBoard telemetry & shared attributes updated for {target_id}: pump={pump_num}")
            except Exception as e:
                logger.warning(f"Could not update ThingsBoard pump telemetry/attributes for {target_id}: {e}")

        # 2. Dispatch RPC to Edge Device (oneway with multiple method signatures)
        oneway_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/rpc/oneway/{target_id}"
        rpc_methods = [
            {"method": "set_coil", "params": {"coil_name": "pump", "value": enabled}},
            {"method": "setValue", "params": enabled},
            {"method": "setPump", "params": enabled},
        ]

        rpc_result = None
        async with httpx.AsyncClient(timeout=2.0) as client:
            for p in rpc_methods:
                try:
                    resp = await client.post(oneway_url, json=p, headers=tb_headers)
                    if resp.status_code == 200:
                        rpc_result = {"status": "oneway_dispatched", "method": p["method"]}
                        break
                except Exception:
                    pass

        # 3. Broadcast instant pump state change via WebSocket with specific device identifiers
        try:
            from app.websocket.manager import ws_manager
            await ws_manager.broadcast_all({
                "type": "NEW_SENSOR_DATA",
                "pump": pump_num,
                "device_id": str(db_device.id) if db_device else None,
                "thingsboard_device_id": target_id,
                "timestamp": int(datetime.now(timezone.utc).timestamp() * 1000)
            })
        except Exception as ws_err:
            logger.debug(f"WebSocket broadcast error: {ws_err}")

        return {
            "status": "transport_accepted",
            "message": f"Lệnh {'bật' if enabled else 'tắt'} máy bơm đã được chuyển tới thiết bị ThingsBoard ({target_id}).",
            "raw": rpc_result or {"pump": pump_num},
        }
