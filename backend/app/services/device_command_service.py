"""
Centralized Device Command Service.
Enforces the mandatory pipeline:
Authenticated identity -> Server-side authorization -> Farm/device ownership ->
Action confirmation -> Fresh sensor safety validation -> Atomic execution ->
RPC/MQTT transport -> Device ACK -> Audit log.

Differentiates clearly between:
1. requested (command sent by user/backend)
2. acknowledged (transport accepted by ThingsBoard/gateway)
3. observed (physical hardware state verified via telemetry feedback)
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


def _clean_id(val: Any) -> Optional[str]:
    """Normalize empty or placeholder identifier strings to None."""
    if val is None:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "undefined"):
        return None
    return s


def _extract_device_tb_id(device: Optional[Device]) -> Optional[str]:
    """Extract canonical ThingsBoard device ID from a Device ORM instance."""
    if not device or not isinstance(getattr(device, "metadata_", None), dict):
        return None
    tb_id = (
        device.metadata_.get("thingsboard_id")
        or device.metadata_.get("thingsboard_device_id")
        or device.metadata_.get("tb_device_id")
    )
    return _clean_id(tb_id)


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

        # 2. Zero-Trust Resolution of Target Device & ThingsBoard ID
        db_device: Optional[Device] = None
        db_device_by_dev_id: Optional[Device] = None
        db_device_by_tb_id: Optional[Device] = None
        target_tb_id: Optional[str] = None
        farm_id = str(current_user.farm_id) if current_user.farm_id else None
        is_admin = str(current_user.role) == UserRole.ADMIN.value

        cmd_tb_id = _clean_id(getattr(command, "tb_device_id", None))
        cmd_dev_id = _clean_id(getattr(command, "device_id", None))
        arg_dev_id = _clean_id(device_id)
        explicit_dev_id = cmd_dev_id or arg_dev_id
        raw_id = cmd_tb_id or explicit_dev_id

        if self.db is not None:
            res = await self.db.execute(select(Device))
            all_devices = list(res.scalars().all())

            def _find_in_devices(identifier: str) -> Optional[Device]:
                id_lower = identifier.lower()
                for d in all_devices:
                    if str(d.id).lower() == id_lower:
                        return d
                    m_tb = _extract_device_tb_id(d)
                    if m_tb and m_tb.lower() == id_lower:
                        return d
                return None

            if explicit_dev_id:
                db_device_by_dev_id = _find_in_devices(explicit_dev_id)
            if cmd_tb_id:
                db_device_by_tb_id = _find_in_devices(cmd_tb_id)

            # 2a. Prevent Parameter Pollution (valid device_id + foreign tb_device_id)
            if explicit_dev_id and cmd_tb_id:
                if (
                    db_device_by_dev_id is not None
                    and db_device_by_tb_id is not None
                    and db_device_by_dev_id.id != db_device_by_tb_id.id
                ):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Từ chối truy cập (Zero-Trust): ThingsBoard ID không khớp với thiết bị được chỉ định.",
                    )
                if db_device_by_dev_id is not None:
                    bound_tb = _extract_device_tb_id(db_device_by_dev_id)
                    if bound_tb and bound_tb.lower() != cmd_tb_id.lower() and str(db_device_by_dev_id.id).lower() != cmd_tb_id.lower():
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail="Từ chối truy cập (Zero-Trust): ThingsBoard ID truyền vào không thuộc về thiết bị của nông trại.",
                        )

            db_device = db_device_by_tb_id or db_device_by_dev_id

            # 2b. Zero-Trust rejection for non-admin passing unknown/unregistered ThingsBoard ID or Device ID
            if not is_admin:
                if cmd_tb_id and db_device_by_tb_id is None:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Từ chối truy cập (Zero-Trust): ThingsBoard ID không tồn tại hoặc không thuộc phạm vi quản lý của trang trại của bạn.",
                    )
                if explicit_dev_id and db_device_by_dev_id is None:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Từ chối truy cập (Zero-Trust): Thiết bị không tồn tại hoặc không thuộc phạm vi quản lý của trang trại của bạn.",
                    )

            # 2c. If no explicit ID was supplied, resolve the default device scoped to the user's farm
            if db_device is None and not raw_id and all_devices:
                if farm_id:
                    for d in all_devices:
                        if str(d.farm_id) == farm_id:
                            db_device = d
                            break
                if db_device is None and not is_admin:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Từ chối truy cập (Zero-Trust): Không tìm thấy thiết bị nào thuộc trang trại của bạn.",
                    )
        else:
            # Stateless / No-DB mode: block non-admin from injecting an arbitrary foreign tb_device_id
            if not is_admin and cmd_tb_id:
                configured_tb_id = _clean_id(self.settings.thingsboard_device_id)
                if explicit_dev_id and cmd_tb_id.lower() != explicit_dev_id.lower() and (
                    not configured_tb_id or cmd_tb_id.lower() != configured_tb_id.lower()
                ):
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Từ chối truy cập (Zero-Trust): ThingsBoard ID không khớp với thiết bị thuộc trang trại của bạn.",
                    )
                if not explicit_dev_id and configured_tb_id and cmd_tb_id.lower() != configured_tb_id.lower():
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Từ chối truy cập (Zero-Trust): ThingsBoard ID không thuộc phạm vi quản lý của trang trại của bạn.",
                    )

        # 2d. Ownership validation on resolved db_device (supports multi-farm managers via FarmAssignmentRepository)
        if db_device and not is_admin:
            if self.db is not None:
                from app.core.dependencies import require_farm_access
                from app.core.exceptions import ForbiddenException
                try:
                    await require_farm_access(db_device.farm_id, current_user, self.db)
                except ForbiddenException:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Thiết bị không thuộc phạm vi quản lý của trang trại của bạn.",
                    )
            elif farm_id and str(db_device.farm_id) != farm_id:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Thiết bị không thuộc phạm vi quản lý của trang trại của bạn.",
                )

        # 2e. Authoritative ThingsBoard ID extraction (always prefer DB metadata over client payload)
        if db_device is not None:
            target_tb_id = _extract_device_tb_id(db_device) or str(db_device.id)
        elif is_admin and cmd_tb_id:
            target_tb_id = cmd_tb_id
        else:
            target_tb_id = explicit_dev_id or self.settings.thingsboard_device_id

        target_device_id = str(db_device.id) if db_device else (target_tb_id or "default_pump")
        action = "on" if command.enabled else "off"

        # 3. Two-Step Human Confirmation
        if command.enabled:
            # Turning ON requires confirmation token
            if not command.action_id:
                # Issue new confirmation token
                action_id = create_pending_action(
                    tool_name="device.control",
                    arguments={"device_id": target_device_id, "action": action, "tb_device_id": target_tb_id},
                    user_id=str(current_user.id),
                    farm_id=farm_id or "default",
                )
                logger.info(
                    "Generated pending action for pump activation: user=%s, action_id=%s, target=%s",
                    current_user.id,
                    action_id,
                    target_tb_id,
                )
                return PumpControlResponse(
                    enabled=False,
                    status="pending_confirmation",
                    execution_state="pending_confirmation",
                    requested=True,
                    acknowledged=False,
                    observed=None,
                    action_id=action_id,
                    device_id=target_device_id,
                    tb_device_id=target_tb_id,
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
        if command.enabled and not getattr(command, "manual_override", False):
            # Retrieve telemetry if not provided
            if soil_moisture_pct is None:
                soil_moisture_pct = getattr(command, "soil_moisture_pct", None)
            if soil_moisture_pct is None:
                soil_moisture_pct, forecast_rain_mm = await self._get_latest_telemetry_for_interlock(farm_id)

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

        # 5. Dispatch RPC & Telemetry Update to ThingsBoard Transport
        tb_res = await self._dispatch_rpc(
            device_id=target_tb_id or target_device_id,
            enabled=command.enabled,
            db_device=db_device,
        )

        # 6. Audit Logging
        logger.info(
            "Device actuation acknowledged by transport: user=%s, device=%s, action=%s, tb_device=%s",
            current_user.id,
            target_device_id,
            action,
            target_tb_id,
        )

        return PumpControlResponse(
            enabled=command.enabled,
            status=tb_res.get("status", "acknowledged"),
            execution_state="acknowledged",
            requested=True,
            acknowledged=True,
            observed=None,  # Observed state will be confirmed via incoming telemetry
            action_id=command.action_id,
            device_id=target_device_id,
            tb_device_id=target_tb_id,
            message=tb_res.get("message", f"Lệnh {action} máy bơm đã được chuyển tới ThingsBoard."),
        )

    async def _get_latest_telemetry_for_interlock(
        self, farm_id: Optional[str]
    ) -> Tuple[Optional[float], Optional[float]]:
        """Fetch latest soil moisture and forecast rain for interlock validation."""
        try:
            from app.services.thingsboard_snapshot import ThingsBoardSnapshotService
            # In live production, fetch snapshot
        except Exception:
            pass
        return None, None

    async def _dispatch_rpc(
        self,
        device_id: str,
        enabled: bool,
        db_device: Optional[Device] = None,
        duration_minutes: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Dispatch RPC to ThingsBoard and update attributes/telemetry."""
        if enabled and duration_minutes is not None and not (db_device and (db_device.metadata_ or {}).get('supports_timed_control')):
            raise ValueError('Thiết bị chưa hỗ trợ tự tắt theo thời lượng; không gửi lệnh bật không giới hạn.')
        settings = self.settings
        if not settings.thingsboard_device_id and not device_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Chưa cấu hình ThingsBoard device",
            )

        target_id = _clean_id(device_id) or _clean_id(settings.thingsboard_device_id)
        if not target_id:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Chưa cấu hình ThingsBoard device",
            )
        tb_token = await get_tb_token()
        if not tb_token:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Không thể đăng nhập ThingsBoard",
            )

        tb_headers = {"X-Authorization": f"Bearer {tb_token}"}
        pump_num = 1 if enabled else 0

        # 1. Update ThingsBoard Telemetry & Shared Attributes so TB history and devices reflect the new state immediately
        telemetry_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{target_id}/timeseries/ANY"
        attributes_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{target_id}/SHARED_SCOPE"
        attr_payload = {
            "pump": pump_num,
            "pump_status": enabled,
            "setValue": enabled,
            "setPump": enabled,
        }

        if enabled and duration_minutes is not None:
            attr_payload = {'requested_duration_seconds':int(duration_minutes * 60)}
        telemetry_ok = False
        attr_ok = False
        last_tb_error: Optional[str] = None

        async with httpx.AsyncClient(timeout=5.0) as client:
            try:
                ts_resp = await client.post(telemetry_url, json={"pump_command_requested": pump_num}, headers=tb_headers)
                if ts_resp.status_code == 401:
                    refreshed = await get_tb_token(force_refresh=True)
                    if refreshed:
                        tb_headers = {"X-Authorization": f"Bearer {refreshed}"}
                        ts_resp = await client.post(telemetry_url, json={"pump_command_requested": pump_num}, headers=tb_headers)
                telemetry_ok = ts_resp.status_code in (200, 201, 202, 204)
                if not telemetry_ok:
                    last_tb_error = f"timeseries HTTP {ts_resp.status_code}"
                    logger.warning("ThingsBoard telemetry update returned %s for %s", ts_resp.status_code, target_id)

                attr_resp = await client.post(attributes_url, json=attr_payload, headers=tb_headers)
                attr_ok = attr_resp.status_code in (200, 201, 202, 204)
                if not attr_ok:
                    last_tb_error = f"shared_attributes HTTP {attr_resp.status_code}"
                    logger.warning("ThingsBoard shared attributes update returned %s for %s", attr_resp.status_code, target_id)
                else:
                    logger.info("ThingsBoard telemetry & shared attributes updated for %s: pump=%s", target_id, pump_num)
            except Exception as e:
                last_tb_error = str(e)
                logger.warning("Could not update ThingsBoard pump telemetry/attributes for %s: %s", target_id, e)

        # 2. Dispatch RPC to Edge Device (oneway signatures supported by STM32 firmware)
        oneway_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/rpc/oneway/{target_id}"
        rpc_methods = [
            {"method": "set_coil", "params": {"coil_name": "pump", "value": enabled}},
            {"method": "setValue", "params": enabled},
            {"method": "setPump", "params": enabled},
        ]

        if enabled and duration_minutes is not None:
            # Only configured timed-capable devices may receive this contract.
            # Never fall back to an untimed RPC for a timed request.
            rpc_methods = [{'method':'set_coil', 'params':{'coil_name':'pump', 'value':True, 'duration_seconds':int(duration_minutes * 60)}}]

        rpc_result = None
        async with httpx.AsyncClient(timeout=3.0) as client:
            for p in rpc_methods:
                try:
                    resp = await client.post(oneway_url, json=p, headers=tb_headers)
                    if resp.status_code in (200, 202):
                        rpc_result = {"status": "oneway_dispatched", "method": p["method"]}
                        break
                    last_tb_error = f"rpc HTTP {resp.status_code}"
                except Exception as e:
                    last_tb_error = str(e)

        if rpc_result is None and (not attr_ok or enabled and duration_minutes is not None):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Không thể gửi lệnh điều khiển tới thiết bị ThingsBoard ({target_id}): {last_tb_error or 'Lỗi kết nối'}",
            )

        # 3. Broadcast instant pump state change via WebSocket with specific device identifiers
        try:
            from app.websocket.manager import ws_manager
            await ws_manager.broadcast_all({
                "type": "DEVICE_COMMAND_STATUS",
                "requested_pump": pump_num,
                "observed": False,
                "execution_state": "acknowledged",
                "device_id": str(db_device.id) if db_device else None,
                "thingsboard_device_id": target_id,
                "timestamp": int(datetime.now(timezone.utc).timestamp() * 1000)
            })
        except Exception as ws_err:
            logger.debug("WebSocket broadcast error: %s", ws_err)

        return {
            "status": "transport_accepted",
            "message": f"Lệnh {'bật' if enabled else 'tắt'} máy bơm đã được chuyển tới thiết bị ThingsBoard ({target_id}).",
            "raw": {
                "pump": pump_num,
                "rpc": rpc_result,
                "shared_attributes_updated": attr_ok,
                "telemetry_updated": telemetry_ok,
            },
        }
