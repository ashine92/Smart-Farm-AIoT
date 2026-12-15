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


def control_error(code, message):
    error = HTTPException(status_code=409, detail=message)
    error.error_code = code
    return error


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
    from app.services.telemetry_service import thingsboard_device_id
    return _clean_id(thingsboard_device_id(device)) if device else None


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

        role = getattr(current_user.role, "value", current_user.role)
        if not has_permission(role, "device.control"):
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
        is_admin = role == UserRole.ADMIN.value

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
            if db_device is None and not raw_id:
                raise control_error('TARGET_SELECTION_REQUIRED', 'Cần chọn thiết bị/trạm và kênh bơm; không tự chọn thiết bị đầu tiên.')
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
        from app.services.pump_control_mapping import control_binding, control_bindings, mapping_issues, CONFIG_HELP
        if db_device is None:
            raise control_error('INVALID_TARGET', 'Chưa xác minh được thiết bị nội bộ và mapping điều khiển. '+CONFIG_HELP)
        if mapping_issues(db_device):
            raise control_error('CONTROL_MAPPING_INVALID', 'Mapping thiếu hoặc sai trường: '+','.join(mapping_issues(db_device)))
        binding = control_binding(db_device, command.channel_id)
        if not binding:
            code = 'INVALID_CHANNEL' if command.channel_id else 'CONTROL_CHANNEL_REQUIRED' if control_bindings(db_device) else 'CONTROL_MAPPING_MISSING'
            raise control_error(code, CONFIG_HELP if code=='CONTROL_MAPPING_MISSING' else 'Cần chọn một kênh điều khiển hợp lệ thuộc đúng thiết bị này.')
        if not binding.get('tb_device_id'):
            raise control_error('DEVICE_TRANSPORT_UNCONFIGURED', 'Thiếu ThingsBoard ID của thiết bị.')
        farm_id = str(db_device.farm_id)
        target_tb_id = binding['tb_device_id']

        target_device_id = str(db_device.id) if db_device else (target_tb_id or "default_pump")
        action = "on" if command.enabled else "off"
        bound_args = {'device_id':target_device_id,'action':action,'tb_device_id':target_tb_id,
                      'channel_id':binding['channel_id'],'control_binding_hash':binding['fingerprint'],
                      'duration_minutes':command.duration_minutes,'manual_override':bool(command.manual_override)}

        # 3. Two-Step Human Confirmation
        if command.enabled or command.duration_minutes is not None:
            # Turning ON requires confirmation token
            if not command.action_id:
                self._safety_device_id = target_device_id
                safety_snapshot, forecast = await self._get_latest_telemetry_for_interlock(farm_id)
                fao_ctx = safety_snapshot if isinstance(safety_snapshot, dict) else {}
                if forecast is None and isinstance(fao_ctx, dict):
                    forecast = fao_ctx.get("forecast_rain_48h_mm")
                preflight = IoTSafetyInterlock.evaluate_control_request(
                    target_device_id,
                    "pump",
                    action,
                    forecast_rain_mm=forecast,
                    user_role=role,
                    is_confirmed=False,
                    manual_request=True,
                    fao56_dr_mm=fao_ctx.get("dr_mm"),
                    fao56_raw_mm=fao_ctx.get("raw_mm"),
                    fao56_taw_mm=fao_ctx.get("taw_mm"),
                    fao56_decision_status=fao_ctx.get("decision_status"),
                    fao56_balance_status=fao_ctx.get("balance_status"),
                    fao56_cumulative_balance_mm=fao_ctx.get("cumulative_balance_mm"),
                )
                if preflight["status"] != "PENDING_CONFIRMATION":
                    raise control_error(
                        next(iter(preflight.get("interlocks_triggered", [])), "SAFETY_BLOCKED"),
                        preflight["reason"],
                    )
                # Issue new confirmation token
                action_id = create_pending_action(
                    tool_name="device.control",
                    arguments=bound_args,
                    user_id=str(current_user.id),
                    farm_id=farm_id or "default",
                    session_id=command.session_id or str(__import__("uuid").uuid4()),
                )
                from app.core.action_confirmation import get_pending_action
                pending = get_pending_action(action_id)
                logger.info(
                    "Generated pending action for pump activation: user=%s, target=%s",
                    current_user.id,
                    target_tb_id,
                )
                return PumpControlResponse(
                    enabled=False,
                    session_id=pending.session_id,
                    confirmation_details={
                        "farm_id": farm_id,
                        "device_id": target_device_id,
                        "device_name": db_device.name,
                        "channel_id": binding["channel_id"],
                        "duration_minutes": command.duration_minutes,
                        "initial_action": action,
                        "reversal_action": ("off" if command.enabled else "on") if command.duration_minutes is not None else None,
                        "backend_timed_control": True,
                        "warnings": preflight.get("warnings", []),
                        "control_mode": "manual",
                        "safety_model": "FAO-56",
                        "fao56_dr_mm": fao_ctx.get("dr_mm"),
                        "fao56_raw_mm": fao_ctx.get("raw_mm"),
                        "fao56_taw_mm": fao_ctx.get("taw_mm"),
                        "fao56_decision_status": fao_ctx.get("decision_status"),
                        "fao56_balance_status": fao_ctx.get("balance_status"),
                        "fao56_cumulative_balance_mm": fao_ctx.get("cumulative_balance_mm"),
                        "forecast_rain_mm": forecast,
                        "forecast_window": "hôm nay + ngày mai, Asia/Ho_Chi_Minh",
                        "checked_at": datetime.now(timezone.utc).isoformat(),
                        "rechecked_on_resume": True,
                    },
                    status="pending_confirmation",
                    execution_state="pending_confirmation",
                    requested=True,
                    acknowledged=False,
                    observed=None,
                    action_id=action_id,
                    device_id=target_device_id,
                    tb_device_id=target_tb_id,
                    message="Thao tác máy bơm yêu cầu xác nhận 2 bước. " + " ".join(preflight.get("warnings", [])),
                )

            # Validate and consume single-use token atomically
            valid, err_reason, pending = validate_and_consume_action(
                action_id=command.action_id,
                user_id=str(current_user.id),
                farm_id=farm_id,
                device_id=target_device_id,
                action=action,
                arguments=bound_args,
                session_id=command.session_id,
            )
            if not valid:
                logger.warning(
                    "Invalid or forged confirmation token: user=%s, reason=%s",
                    current_user.id,
                    err_reason,
                )
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=err_reason,
                )

        # 4. Fresh FAO-56 Water Balance & Weather Safety Interlock
        if command.enabled:
            del soil_moisture_pct
            self._safety_device_id = target_device_id
            safety_snapshot, forecast_rain_mm = await self._get_latest_telemetry_for_interlock(farm_id)
            fao_ctx = safety_snapshot if isinstance(safety_snapshot, dict) else {}
            if forecast_rain_mm is None and isinstance(fao_ctx, dict):
                forecast_rain_mm = fao_ctx.get("forecast_rain_48h_mm")

            eval_res = IoTSafetyInterlock.evaluate_control_request(
                device_id=target_device_id,
                device_type="pump",
                action=action,
                forecast_rain_mm=forecast_rain_mm,
                user_role=role,
                is_confirmed=True,
                manual_request=True,
                fao56_dr_mm=fao_ctx.get("dr_mm"),
                fao56_raw_mm=fao_ctx.get("raw_mm"),
                fao56_taw_mm=fao_ctx.get("taw_mm"),
                fao56_decision_status=fao_ctx.get("decision_status"),
                fao56_balance_status=fao_ctx.get("balance_status"),
                fao56_cumulative_balance_mm=fao_ctx.get("cumulative_balance_mm"),
            )

            if not eval_res["allowed"]:
                status_code = (
                    status.HTTP_403_FORBIDDEN
                    if eval_res["status"] == "UNAUTHORIZED"
                    else status.HTTP_422_UNPROCESSABLE_ENTITY
                    if any(
                        code in eval_res.get("interlocks_triggered", [])
                        for code in ("MISSING_FAO56_DATA", "MISSING_CRITICAL_SENSOR_DATA")
                    )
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
        try:
            tb_res = await self._dispatch_control(
                device_id=target_tb_id or target_device_id,
                enabled=command.enabled,
                db_device=db_device,
                channel_id=binding['channel_id'],
                duration_minutes=command.duration_minutes,
                user_id=str(current_user.id),approval_id=command.action_id,session_id=command.session_id,
            )
        except ValueError as error:
            raise HTTPException(status_code=409, detail=str(error)) from None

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
            cycle=tb_res.get('cycle'),
            action_id=command.action_id,
            device_id=target_device_id,
            tb_device_id=target_tb_id,
            command_seq=tb_res.get('command_seq'),
            acknowledged_at=tb_res.get('acknowledged_at'),
            message=(tb_res.get("message") or f"Lệnh {action} máy bơm đã được chuyển tới ThingsBoard.") + (' ' + ' '.join(eval_res.get('warnings',[])) if command.enabled else ''),
        )

    async def _get_latest_telemetry_for_interlock(
        self, farm_id: Optional[str]
    ) -> Tuple[Any, Optional[float]]:
        """Fetch latest FAO-56 root-zone water balance safety snapshot and forecast rain concurrently."""
        import asyncio

        async def _read_fao56() -> Dict[str, Any]:
            try:
                from app.mcp.core.operational_policy import current_fao56_safety
                return await current_fao56_safety(UUID(str(farm_id)))
            except Exception:
                return {}

        async def _read_rain() -> Optional[float]:
            try:
                from app.mcp.core.operational_policy import current_rain
                return await current_rain(UUID(str(farm_id)))
            except Exception:
                return None

        fao56_info, rain = await asyncio.gather(_read_fao56(), _read_rain())
        if rain is None and isinstance(fao56_info, dict):
            rain = fao56_info.get("forecast_rain_48h_mm")
        return (fao56_info, rain)

    async def _dispatch_control(self,device_id,enabled,db_device,channel_id=None,duration_minutes=None,user_id=None,approval_id=None,session_id=None):
        from app.services.pump_cycles import pump_cycle_worker
        from app.services.pump_control_mapping import control_binding
        binding=control_binding(db_device,channel_id)
        if not binding:raise ValueError('CONTROL_MAPPING_MISSING')
        return await pump_cycle_worker.dispatch(
            lambda:self._dispatch_rpc(device_id,enabled,db_device=db_device,channel_id=channel_id,duration_minutes=None),
            device=db_device,binding=binding,enabled=enabled,duration_minutes=duration_minutes,
            user_id=user_id,approval_id=approval_id,session_id=session_id)

    async def _dispatch_rpc(
        self,
        device_id: str,
        enabled: bool,
        db_device: Optional[Device] = None,
        duration_minutes: Optional[float] = None,
        channel_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Dispatch RPC to ThingsBoard and update attributes/telemetry."""
        from app.services.pump_control_mapping import control_binding
        binding = control_binding(db_device, channel_id) if db_device else None
        if not binding:
            raise ValueError('Thiết bị chưa có mapping RPC điều khiển bơm hợp lệ.')
        if binding and binding['source'] == 'explicit_mapping' and channel_id is None:
            raise ValueError('Cần chọn và xác nhận đúng kênh điều khiển trong chat trước khi thực thi mapping RPC.')
        if enabled and duration_minutes is not None and not (binding and binding['supports_timed_control']):
            raise ValueError('Thiết bị chưa hỗ trợ tự tắt theo thời lượng; không gửi lệnh bật không giới hạn.')
        settings = self.settings
        if not binding.get('tb_device_id'):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Chưa cấu hình ThingsBoard device",
            )

        target_id = binding['tb_device_id']
        if _clean_id(device_id) != target_id:
            raise ValueError('Đích RPC không khớp mapping của thiết bị.')
        if binding and binding.get('tb_device_id') and target_id != binding['tb_device_id']:
            raise ValueError('Đích RPC không khớp mapping của thiết bị.')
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

        # Synchronize ThingsBoard SHARED_SCOPE desired state alongside oneway RPC.
        # STM32 firmware (Poll_TB_Pump_State every 10s) actively queries SHARED_SCOPE
        # `pump` and overrides the physical relay if SHARED_SCOPE is stale; syncing
        # SHARED_SCOPE prevents the pump from bouncing back after OFF and guarantees
        # convergence if a single UART/4G RPC packet is missed.
        # Device telemetry still exclusively owns the observed `pump` timeseries value.
        last_tb_error: Optional[str] = None
        shared_attr_updated = False
        base_tb_url = settings.thingsboard_url.rstrip("/")
        attributes_url = f"{base_tb_url}/api/plugins/telemetry/DEVICE/{target_id}/SHARED_SCOPE"
        oneway_url = f"{base_tb_url}/api/plugins/rpc/oneway/{target_id}"

        attr_key = binding.get("coil_name") if binding["rpc_method"] == "set_coil" and binding.get("coil_name") else binding["channel_id"]
        attr_payload: Dict[str, Any] = {attr_key: pump_num}
        if attr_key != "pump" and binding["channel_id"] == "pump":
            attr_payload["pump"] = pump_num

        params: Any = {"coil_name": binding["coil_name"], "value": enabled} if binding["rpc_method"] == "set_coil" else enabled
        if enabled and duration_minutes is not None:
            params["duration_seconds"] = int(duration_minutes * 60)
        rpc_payload = {"method": binding["rpc_method"], "params": params}

        rpc_result = None
        async with httpx.AsyncClient(timeout=settings.thingsboard_request_timeout_seconds) as client:
            # 1. Update SHARED_SCOPE desired state first so active firmware polling never reverts the relay
            if not (enabled and duration_minutes is not None):
                try:
                    attr_resp = await client.post(attributes_url, json=attr_payload, headers=tb_headers)
                    if attr_resp.status_code == 401:
                        refreshed = await get_tb_token(force_refresh=True)
                        if refreshed:
                            tb_headers = {"X-Authorization": f"Bearer {refreshed}"}
                            attr_resp = await client.post(attributes_url, json=attr_payload, headers=tb_headers)
                    shared_attr_updated = attr_resp.status_code in (200, 201, 202, 204)
                    if not shared_attr_updated:
                        logger.warning(
                            "ThingsBoard SHARED_SCOPE sync returned HTTP %s for device=%s",
                            attr_resp.status_code,
                            target_id,
                        )
                except httpx.HTTPError as attr_err:
                    logger.warning(
                        "ThingsBoard SHARED_SCOPE sync error for device=%s: %s",
                        target_id,
                        type(attr_err).__name__,
                    )

            # 2. Dispatch immediate oneway RPC to Edge Device
            try:
                resp = await client.post(oneway_url, json=rpc_payload, headers=tb_headers)
                if resp.status_code == 401:
                    refreshed = await get_tb_token(force_refresh=True)
                    if refreshed:
                        tb_headers = {"X-Authorization": f"Bearer {refreshed}"}
                        resp = await client.post(oneway_url, json=rpc_payload, headers=tb_headers)
                if resp.status_code in (200, 202, 204):
                    rpc_result = {"status": "oneway_dispatched", "method": rpc_payload["method"]}
                else:
                    last_tb_error = f"rpc HTTP {resp.status_code}"
            except httpx.TimeoutException:
                last_tb_error = "Hết thời gian chờ ThingsBoard; chưa xác minh lệnh đã được tiếp nhận. Kiểm tra telemetry trước khi gửi lệnh mới."
                logger.warning("ThingsBoard pump RPC timed out: device=%s", target_id)
            except httpx.RequestError as e:
                last_tb_error = f"{type(e).__name__}: không thể kết nối ThingsBoard"
                logger.warning("ThingsBoard pump RPC transport failed: device=%s, error=%s", target_id, type(e).__name__)

        if rpc_result is None:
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
                "shared_attributes_updated": shared_attr_updated,
                "telemetry_updated": False,
            },
        }
