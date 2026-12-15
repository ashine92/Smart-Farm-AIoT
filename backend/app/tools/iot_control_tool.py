"""
Standardized IoT Control Tool with Mandatory Safety Guardrails.
Guarantees separation of:
- Read-only telemetry
- Actuation safety evaluation (IoTSafetyInterlock)
- Two-step confirmation (Human-in-the-loop)
- Execution and Device Acknowledgement
- Audit Logging
"""

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, Optional
import uuid as uuid_mod

from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
from app.mcp.core.tool_registry import tool_registry
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus

logger = logging.getLogger(__name__)


class IoTControlTool:
    """Standardized actuation tool with hardware and agronomic interlocks."""

    @staticmethod
    async def request_device_control(
        device_id: str,
        action: str,
        device_type: str = "pump",
        current_state: Optional[str] = None,
        soil_moisture_pct: Optional[float] = None,
        forecast_rain_mm: Optional[float] = None,
        is_confirmed: bool = False,
        farm_id: Optional[str] = None,
        fao56_dr_mm: Optional[float] = None,
        fao56_decision_status: Optional[str] = None,
        fao56_balance_status: Optional[str] = None,
        manual_request: bool = True,
    ) -> StandardizedToolResult:
        """
        Evaluate and conditionally execute a hardware actuation command under FAO-56 safety rules.
        """
        try:
            # Step 1: FAO-56 Safety & Interlock Evaluation
            eval_result = IoTSafetyInterlock.evaluate_control_request(
                device_id=device_id,
                device_type=device_type,
                action=action,
                current_state=current_state,
                soil_moisture_pct=soil_moisture_pct,
                forecast_rain_mm=forecast_rain_mm,
                is_confirmed=is_confirmed,
                manual_request=manual_request,
                fao56_dr_mm=fao56_dr_mm,
                fao56_decision_status=fao56_decision_status,
                fao56_balance_status=fao56_balance_status,
            )

            # Step 2: Handle Interlock Lockouts (Safety Violation)
            if eval_result["status"] == "BLOCKED_INTERLOCK":
                return StandardizedToolResult.error_result(
                    status=ToolStatus.UNAUTHORIZED,
                    error_message=eval_result["reason"],
                    source="iot_safety_guardrail",
                    partial_data={
                        "device_id": device_id,
                        "action": action,
                        "status": "BLOCKED_INTERLOCK",
                        "device_acknowledgement": "BLOCKED_INTERLOCK",
                        "interlocks_triggered": eval_result["interlocks_triggered"],
                    },
                    notes="Lệnh bị chặn tự động bởi Tầng Bảo Vệ An Toàn Nông Nghiệp.",
                )

            # Step 3: Handle Pending Confirmation (Human-in-the-loop)
            if eval_result["status"] == "PENDING_CONFIRMATION":
                from app.core.action_confirmation import create_pending_action
                from app.mcp.core.context import current_tool_context

                exec_ctx = current_tool_context.get()
                c_user = str(exec_ctx.user_id) if exec_ctx else "system"
                c_farm = str(exec_ctx.active_farm_id) if (exec_ctx and exec_ctx.active_farm_id) else (farm_id or "default")

                action_payload = {
                    "device_id": device_id,
                    "action": action,
                    "device_type": device_type,
                    "farm_id": c_farm,
                }
                action_id = create_pending_action("device.control", action_payload, c_user, c_farm)
                correlation_id = str(uuid_mod.uuid4())
                now_iso = datetime.now(timezone.utc).isoformat()

                return StandardizedToolResult(
                    status=ToolStatus.PARTIAL_SUCCESS,
                    data={
                        "command_id": f"cmd_{correlation_id[:8]}",
                        "correlation_id": correlation_id,
                        "status": "pending_confirmation",
                        "device_acknowledgement": "PENDING_CONFIRMATION",
                        "simulation_flag": False,
                        "is_simulated": False,
                        "timestamp": now_iso,
                        "action_id": action_id,
                        "device_id": device_id,
                        "action": action,
                        "confirmation_prompt": (
                            f"Bạn có chắc chắn muốn **{action.upper()}** thiết bị **{device_id}** "
                            f"(Loại: {device_type}) hay không?"
                        ),
                        "action_required_tag": f"[ACTION_REQUIRED] {{\"action_id\": \"{action_id}\", \"tool\": \"device.control\", \"device_id\": \"{device_id}\", \"action\": \"{action}\"}} [/ACTION_REQUIRED]"
                    },
                    error=None,
                    metadata={
                        "source": "iot_safety_guardrail",
                        "timestamp": now_iso,
                        "quality": "validated",
                        "notes": "Yêu cầu người dùng xác nhận trước khi phát xung điều khiển.",
                    },
                )

            # Step 4: No-op if already in target state
            if eval_result["status"] == "NOOP":
                return StandardizedToolResult.success(
                    data={
                        "device_id": device_id,
                        "action": action,
                        "status": "NOOP",
                        "device_acknowledgement": "NOOP",
                        "message": eval_result["reason"],
                        "executed": False,
                    },
                    source="iot_safety_guardrail",
                    quality=DataQuality.VALIDATED,
                )

            # Step 5: Execute confirmed actuation via tool_registry
            exec_res = await tool_registry.execute(
                "device.control",
                {"device_id": device_id, "action": action, "farm_id": farm_id},
                context={"is_confirmed": True, "farm_id": farm_id},
            )

            if exec_res.isError:
                err_msg = exec_res.content[0]["text"] if exec_res.content else "Unknown execution error"
                return StandardizedToolResult.error_result(
                    status=ToolStatus.EXECUTION_ERROR,
                    error_message=f"Lỗi phần cứng khi gửi lệnh điều khiển: {err_msg}",
                    source="thingsboard_rpc_actuation",
                    partial_data={
                        "device_id": device_id,
                        "action": action,
                        "status": "DEVICE_REJECTED",
                        "device_acknowledgement": "DEVICE_REJECTED",
                    }
                )

            # Parse execution response payload (AUDIT-010: do not fabricate ACK)
            res_data = {}
            if exec_res.content:
                try:
                    res_data = json.loads(exec_res.content[0]["text"])
                except Exception:
                    res_data = {"raw": exec_res.content[0]["text"]}

            correlation_id = str(uuid_mod.uuid4())
            command_id = f"cmd_{correlation_id[:8]}"
            now_iso = datetime.now(timezone.utc).isoformat()

            rpc_status = str(res_data.get("status", "")).lower()
            if rpc_status == "pending_confirmation":
                ack_status = "PENDING_CONFIRMATION"
                status_enum = ToolStatus.PARTIAL_SUCCESS
            elif res_data.get("hardware_ack") is True or res_data.get("device_ack") is True:
                ack_status = "DEVICE_ACKNOWLEDGED"
                status_enum = ToolStatus.SUCCESS
            elif res_data.get("is_simulated") is True or res_data.get("simulated") is True:
                ack_status = "SIMULATED"
                status_enum = ToolStatus.SUCCESS
            elif rpc_status in ("success", "executed", "dispatched", "transport_accepted"):
                ack_status = "TRANSPORT_ACCEPTED"
                status_enum = ToolStatus.SUCCESS
            else:
                ack_status = "UNKNOWN"
                status_enum = ToolStatus.SUCCESS

            is_simulated = bool(res_data.get("is_simulated") or res_data.get("simulated", False) or ack_status == "SIMULATED")

            return StandardizedToolResult(
                status=status_enum,
                data={
                    "command_id": command_id,
                    "correlation_id": correlation_id,
                    "device_id": device_id,
                    "action": action,
                    "timestamp": now_iso,
                    "status": ack_status,
                    "device_acknowledgement": ack_status,
                    "data_source": "thingsboard_rpc_actuation",
                    "simulation_flag": is_simulated,
                    "is_simulated": is_simulated,
                    "message": res_data.get("message") or f"Lệnh {action} cho thiết bị {device_id} đạt trạng thái: {ack_status}.",
                },
                error=None,
                metadata={
                    "source": "thingsboard_rpc_actuation",
                    "timestamp": now_iso,
                    "quality": DataQuality.VALIDATED if ack_status == "DEVICE_ACKNOWLEDGED" else DataQuality.UNVERIFIED,
                    "notes": f"Trạng thái điều khiển: {ack_status}. Mô phỏng: {is_simulated}.",
                },
            )
        except Exception as e:
            logger.error(f"IoT actuation failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi điều khiển thiết bị: {str(e)}",
                source="thingsboard_rpc_actuation",
            )
