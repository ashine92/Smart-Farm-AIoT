"""
Action confirmation module for two-step human-in-the-loop actuation.
Enforces session binding, user binding, farm binding, device binding,
expiration, single-use atomic consumption, parameter hashing, and anti-replay protection.
Supports 4 risk levels: LOW, MEDIUM, HIGH, CRITICAL with detailed explanations.
"""

from datetime import datetime, timedelta, timezone
from enum import Enum
import contextvars
import copy
import hashlib
import json
import logging
import threading
from typing import Any, Dict, Optional, Tuple
import uuid

logger = logging.getLogger(__name__)


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ActionStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    DECLINED = "DECLINED"
    EXPIRED = "EXPIRED"
    CANCELLED = "CANCELLED"
    CONSUMED = "CONSUMED"
    EXECUTING = "EXECUTING"
    EXECUTED = "EXECUTED"
    FAILED = "FAILED"


def classify_risk_level(tool_name: str, arguments: Optional[dict] = None) -> str:
    """Classify tool execution risk into LOW, MEDIUM, HIGH, or CRITICAL."""
    name = (tool_name or "").lower()
    args = arguments or {}

    # Critical risk: irreversible destructive operations
    if any(k in name for k in ("bulk_delete", "factory_reset", "drop_db", "hard_delete", "purge")):
        return RiskLevel.CRITICAL.value

    # High risk: device actuation, external storage mutation, access control
    high_risk_tools = (
        "device.control",
        "iot.pump_start",
        "iot.pump_stop",
        "iot.valve_open",
        "iot.valve_close",
        "notion-create-pages",
        "notion-update-page",
        "notion-create-comment",
        "create_file",
        "update_file",
        "copy_file",
    )
    if any(hrt in name for hrt in high_risk_tools):
        return RiskLevel.HIGH.value

    if any(k in name for k in ("control", "pump", "valve", "actuat", "write", "upload", "create_user")):
        return RiskLevel.HIGH.value

    # Medium risk: external web search, sensitive drafts, external exports
    if any(k in name for k in ("web.search", "google_search", "draft", "export", "report_generate")):
        return RiskLevel.MEDIUM.value

    # Low risk: read-only telemetry, local search, weather
    return RiskLevel.LOW.value


def generate_action_explanation(
    tool_name: str,
    arguments: dict,
    risk_level: str,
    target: Optional[str] = None,
) -> Dict[str, Any]:
    """Generate 8-point structured explanation for Human-in-the-Loop decision modal."""
    name = (tool_name or "").lower()
    tgt = target or arguments.get("device_id") or "Thiết bị / Tài nguyên hệ thống"
    action = str(arguments.get("action", "")).upper()

    if "device.control" in name or "pump" in name:
        return {
            "why": f"Hệ thống phát hiện nhu cầu vận hành trạm bơm/thiết bị để duy trì quy chuẩn canh tác hoặc đáp ứng yêu cầu người dùng.",
            "what": f"Phát tín hiệu điều khiển RPC '{action or 'KÍCH HOẠT'}' qua ThingsBoard Gateway tới {tgt}.",
            "params": arguments,
            "state_changes": f"Thiết bị {tgt} sẽ chuyển sang trạng thái '{action or 'ON'}' và bắt đầu chu kỳ tiêu thụ điện / cấp nước.",
            "risk_if_approved": "Nếu điều kiện đất đã no nước hoặc đường ống gặp sự cố, việc kích hoạt có thể gây ngập úng hoặc quá tải áp lực.",
            "consequences_if_declined": f"Lệnh bị hủy bỏ hoàn toàn. Thiết bị {tgt} giữ nguyên trạng thái hiện tại, không có RPC nào được phát.",
            "reversibility": f"Có thể hoàn tác ngay lập tức bằng lệnh tắt thiết bị ('{'OFF' if action == 'ON' else 'ON'}').",
            "alternatives": "Kiểm tra thủ công độ ẩm đất tại trạm quan trắc hoặc vận hành trực tiếp tại tủ điều khiển vật lý.",
        }

    if "notion" in name:
        return {
            "why": "Ghi nhận nhật ký canh tác hoặc đồng bộ hồ sơ VietGAP lên không gian số Notion.",
            "what": f"Gọi Notion MCP Server để tạo/cập nhật trang dữ liệu với các thuộc tính cung cấp.",
            "params": arguments,
            "state_changes": "Cơ sở dữ liệu Notion từ xa sẽ xuất hiện trang mới hoặc thay đổi thuộc tính hiện có.",
            "risk_if_approved": "Có thể ghi đè hoặc bổ sung dữ liệu thừa vào cơ sở tri thức doanh nghiệp.",
            "consequences_if_declined": "Dữ liệu chỉ lưu tạm ở bộ nhớ đệm nội bộ, không đồng bộ lên đám mây Notion.",
            "reversibility": "Có thể khôi phục từ Lịch sử phiên bản (Version History) hoặc Thùng rác của Notion.",
            "alternatives": "Tải bản ghi dạng file CSV/Excel nội bộ để người dùng nhập thủ công.",
        }

    if "drive" in name or "create_file" in name or "update_file" in name:
        return {
            "why": "Lưu trữ tài liệu canh tác hoặc xuất báo cáo mùa vụ lên kho lưu trữ Google Drive doanh nghiệp.",
            "what": f"Gửi yêu cầu REST/MCP tới Google Drive API để tạo hoặc cập nhật tệp tin.",
            "params": arguments,
            "state_changes": "Tệp tin mới được lưu trữ trong thư mục Google Drive của tài khoản liên kết.",
            "risk_if_approved": "Chiếm dụng dung lượng Google Drive hoặc ghi đè file có cùng tên.",
            "consequences_if_declined": "Không có tệp nào được đưa lên đám mây Google Drive.",
            "reversibility": "Có thể quản lý qua Lịch sử phiên bản Drive hoặc Thùng rác (Trash) trong 30 ngày.",
            "alternatives": "Lưu trữ tài liệu trong Kho tri thức nội bộ hệ thống Smart Farm.",
        }

    return {
        "why": f"Đại lý AI đề xuất thực thi công cụ '{tool_name}' theo chuỗi kế hoạch giải quyết nhiệm vụ.",
        "what": f"Thực hiện hàm '{tool_name}' với các tham số tương ứng.",
        "params": arguments,
        "state_changes": "Có thể thay đổi trạng thái hoặc phát sinh bản ghi mới trên hệ thống.",
        "risk_if_approved": f"Mức độ rủi ro được đánh giá là {risk_level}.",
        "consequences_if_declined": "Thao tác bị hủy bỏ an toàn, hệ thống giữ nguyên hiện trạng.",
        "reversibility": "Khả năng hoàn tác phụ thuộc vào đặc tính kỹ thuật của công cụ.",
        "alternatives": "Thực hiện thủ công hoặc điều chỉnh lại yêu cầu hội thoại.",
    }


class PendingAction:
    def __init__(
        self,
        action_id: str,
        tool_name: str,
        arguments: dict,
        user_id: str,
        farm_id: Optional[str],
        session_id: Optional[str] = None,
        ttl_minutes: int = 5,
        risk_level: Optional[str] = None,
        target: Optional[str] = None,
        reason: Optional[str] = None,
        impact: Optional[str] = None,
        explanation: Optional[dict] = None,
        workflow_id: Optional[str] = None,
    ):
        self.action_id = action_id
        self.tool_name = tool_name
        self.arguments = copy.deepcopy(arguments)
        self.user_id = str(user_id) if user_id else ""
        self.farm_id = str(farm_id) if farm_id else None
        self.session_id = str(session_id) if session_id else None
        self.workflow_id = str(workflow_id) if workflow_id else str(uuid.uuid4())

        self.device_id = str(arguments.get("device_id")) if "device_id" in arguments else None
        self.action = str(arguments.get("action")) if "action" in arguments else None

        # Canonical parameter hash for tamper prevention
        args_str = json.dumps(arguments, sort_keys=True, default=str)
        self.param_hash = hashlib.sha256(args_str.encode("utf-8")).hexdigest()

        # Risk and contextual metadata
        self.risk_level = risk_level or classify_risk_level(tool_name, arguments)
        self.target = target or self.device_id or "Thiết bị / Tài nguyên hệ thống"
        self.reason = reason or f"Yêu cầu thực thi công cụ {tool_name} có ảnh hưởng hệ thống."
        self.impact = impact or f"Thay đổi trạng thái hoặc đồng bộ dữ liệu liên quan đến {self.target}."
        self.explanation = explanation or generate_action_explanation(
            tool_name=tool_name,
            arguments=arguments,
            risk_level=self.risk_level,
            target=self.target,
        )

        self.status = ActionStatus.PENDING.value
        self.created_at = datetime.now(timezone.utc)
        self.expires_at = self.created_at + timedelta(minutes=ttl_minutes)

        self.consumed_at: Optional[datetime] = None
        self.consumed_by: Optional[str] = None
        self.declined_at: Optional[datetime] = None
        self.declined_by: Optional[str] = None
        self.decline_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert pending action to structured API representation."""
        return {
            "action_id": self.action_id,
            "workflow_id": self.workflow_id,
            "tool": self.tool_name,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "arguments_hash": self.param_hash,
            "user_id": self.user_id,
            "farm_id": self.farm_id,
            "device_id": self.device_id,
            "action": self.action,
            "risk_level": self.risk_level,
            "target": self.target,
            "reason": self.reason,
            "impact": self.impact,
            "explanation": self.explanation,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "declined_at": self.declined_at.isoformat() if self.declined_at else None,
            "decline_reason": self.decline_reason,
        }


_lock = threading.Lock()
_pending_actions: Dict[str, PendingAction] = {}


def list_user_interactions(user_id, session_id):
    with _lock:
        ids = [key for key, item in _pending_actions.items() if item.user_id == str(user_id) and item.session_id == str(session_id) and getattr(item, 'interaction', None)]
    return [public_interaction(get_pending_action(key)) for key in ids]


def turn_owner(session_id, request_id):
    if not session_id or not request_id:
        return {}
    return {"session_id": str(session_id), "request_id": str(request_id), "turn_id": str(request_id),
            "assistant_message_id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"smartfarm-chat:{session_id}:{request_id}"))}


def public_interaction(pending):
    """Ownership is server metadata, never inferred from LLM text."""
    payload = copy.deepcopy(getattr(pending, "interaction", {}) or {})
    payload.update(turn_owner(pending.session_id, getattr(pending, "request_key", None)))
    if getattr(pending, "assistant_message_id", None):
        payload["assistant_message_id"] = pending.assistant_message_id
    payload.update(action_id=pending.action_id, status=pending.status, session_id=pending.session_id)
    if getattr(pending, "tool_call_id", None):
        payload["tool_call_id"] = pending.tool_call_id
    return payload


def create_pending_action(
    tool_name: str,
    arguments: dict,
    user_id: str,
    farm_id: Optional[str] = None,
    session_id: Optional[str] = None,
    ttl_minutes: int = 5,
    risk_level: Optional[str] = None,
    target: Optional[str] = None,
    reason: Optional[str] = None,
    impact: Optional[str] = None,
    explanation: Optional[dict] = None,
    workflow_id: Optional[str] = None,
) -> str:
    """Create a pending action token bound to user, farm, device, payload, and risk level."""
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    request_key = getattr(ctx, 'request_id', None)
    digest = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode()).hexdigest()
    action_id = str(uuid.uuid4())
    with _lock:
        if request_key:
            for prior in _pending_actions.values():
                if getattr(prior, 'request_key', None) == request_key and prior.session_id == (str(session_id) if session_id else None) and prior.user_id == str(user_id) and prior.tool_name == tool_name and prior.param_hash == digest and prior.expires_at > datetime.now(timezone.utc):
                    return prior.action_id
        _pending_actions[action_id] = PendingAction(
            action_id=action_id,
            tool_name=tool_name,
            arguments=arguments,
            user_id=user_id,
            farm_id=farm_id,
            session_id=session_id,
            ttl_minutes=ttl_minutes,
            risk_level=risk_level,
            target=target,
            reason=reason,
            impact=impact,
            explanation=explanation,
            workflow_id=workflow_id,
        )
        _pending_actions[action_id].request_key = request_key
        _pending_actions[action_id].evaluation_case_key = getattr(ctx,'_evaluation_case_key',None)
        _pending_actions[action_id].assistant_message_id = turn_owner(session_id, request_key).get("assistant_message_id")
        _pending_actions[action_id].origin_farm_id = str(ctx.active_farm_id) if ctx and ctx.active_farm_id else None
    logger.info(
        f"[ActionConfirmation] Created pending action for tool={tool_name}, "
        f"risk={_pending_actions[action_id].risk_level}, target={_pending_actions[action_id].target}"
    )
    from app.citations.provenance import record_source
    record_source('pending_action','Đề xuất chờ người dùng xác nhận',state='pending_approval',
        scope={k:arguments[k] for k in ('farm_id','device_id','channel_id','duration_minutes','action','latitude','longitude') if k in arguments},
        limitations=['Đề xuất chưa phải thực thi; approval không thay thế interlock.'])
    return action_id


def get_pending_action(action_id: str) -> Optional[PendingAction]:
    """Retrieve pending action and check expiration."""
    with _lock:
        action = _pending_actions.get(action_id)
        if not action:
            return None
        now = datetime.now(timezone.utc)
        expires_at = action.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if action.status == ActionStatus.PENDING.value and expires_at and now > expires_at:
            action.status = ActionStatus.EXPIRED.value
        return action


def decline_pending_action(
    action_id: str,
    user_id: str,
    reason: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Atomically reject/decline a pending confirmation action.
    Transitions state to DECLINED and records audit trail.
    Declined actions can NEVER be executed under any circumstances.
    """
    with _lock:
        action = _pending_actions.get(action_id)
        if not action:
            return False, "Mã xác nhận (action_id) không tồn tại hoặc không hợp lệ."

        now = datetime.now(timezone.utc)
        expires_at = action.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if action.status == ActionStatus.PENDING.value and expires_at and now > expires_at:
            action.status = ActionStatus.EXPIRED.value
            return False, "Mã xác nhận đã hết hạn (quá 5 phút). Thao tác đã bị hủy tự động."

        if action.status != ActionStatus.PENDING.value:
            return False, f"Không thể từ chối hành động ở trạng thái '{action.status}'."

        if action.user_id != str(user_id):
            return False, 'Yêu cầu không thuộc người dùng này.'
        # Atomic transition to DECLINED
        action.status = ActionStatus.DECLINED.value
        action.declined_at = now
        action.declined_by = str(user_id)
        action.decline_reason = reason or "Người dùng từ chối thao tác."

        logger.info(
            f"[ActionConfirmation] Action DECLINED by initiating user. "
            "No command was executed."
        )
        return True, "Đã từ chối hành động thành công. Lệnh bị vô hiệu hóa an toàn và không thể thực thi."


def update_action_status(action_id: str, new_status: str) -> bool:
    """Update action status following strict state machine transitions."""
    with _lock:
        action = _pending_actions.get(action_id)
        if not action:
            return False

        now = datetime.now(timezone.utc)
        expires_at = action.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if action.status == ActionStatus.PENDING.value and expires_at and now > expires_at:
            action.status = ActionStatus.EXPIRED.value
            return False

        valid_transitions = {
            ActionStatus.PENDING.value: [
                ActionStatus.EXECUTING.value,
                ActionStatus.CONSUMED.value,
                ActionStatus.CANCELLED.value,
                ActionStatus.DECLINED.value,
                ActionStatus.EXPIRED.value,
            ],
            ActionStatus.EXECUTING.value: [
                ActionStatus.EXECUTED.value,
                ActionStatus.FAILED.value,
            ],
            ActionStatus.CONSUMED.value: [
                ActionStatus.EXECUTED.value,
                ActionStatus.FAILED.value,
            ],
        }

        if new_status not in valid_transitions.get(action.status, []):
            return False

        action.status = new_status
        return True


def validate_and_consume_action(
    action_id: str,
    user_id: str,
    farm_id: Optional[str] = None,
    device_id: Optional[str] = None,
    action: Optional[str] = None,
    session_id: Optional[str] = None,
    arguments: Optional[dict] = None,
) -> Tuple[bool, Optional[str], Optional[PendingAction]]:
    """
    Atomically validate and consume a pending confirmation token.
    Prevents replay, ensures user/farm/device binding, parameter integrity,
    and strictly enforces refusal of DECLINED, EXPIRED, or already CONSUMED actions.
    """
    with _lock:
        pending = _pending_actions.get(action_id)
        if not pending:
            return False, "Mã xác nhận (action_id) không tồn tại hoặc không hợp lệ.", None

        now = datetime.now(timezone.utc)
        expires_at = pending.expires_at
        if expires_at and expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if pending.status == ActionStatus.EXPIRED.value or (pending.status == ActionStatus.PENDING.value and expires_at and now > expires_at):
            pending.status = ActionStatus.EXPIRED.value
            return False, "Mã xác nhận đã hết hạn (quá 5 phút). Vui lòng yêu cầu lại thao tác.", None

        # Rejection invariant: DECLINED actions must NEVER be executed
        if pending.status == ActionStatus.DECLINED.value:
            return (
                False,
                f"Thao tác đã bị TỪ CHỐI bởi người dùng (Lý do: {pending.decline_reason or 'Không có lý do'}). "
                "Lệnh đã bị khóa an toàn và tuyệt đối không thể thực thi.",
                None,
            )

        if pending.status != ActionStatus.PENDING.value:
            return (
                False,
                f"Mã xác nhận đã được sử dụng hoặc bị vô hiệu hóa (trạng thái: {pending.status}). "
                "Ngăn chặn tấn công Replay.",
                None,
            )

        # User identity binding
        if str(pending.user_id) != str(user_id):
            return False, "Mã xác nhận không thuộc về người dùng đang thực hiện.", None

        # Farm scope binding
        if farm_id and pending.farm_id and str(pending.farm_id) != str(farm_id):
            return False, "Mã xác nhận không thuộc về trang trại được chỉ định.", None

        # Device binding
        target_device = pending.device_id or pending.arguments.get("device_id")
        if device_id and target_device and str(target_device) != str(device_id):
            return False, f"Mã xác nhận dành cho thiết bị '{target_device}', không thể điều khiển thiết bị '{device_id}'.", None

        # Action/command payload binding
        target_action = pending.action or pending.arguments.get("action")
        if action and target_action and str(target_action).lower() != str(action).lower():
            return False, f"Mã xác nhận dành cho thao tác '{target_action}', không thể thực hiện thao tác '{action}'.", None

        # Session binding (if present)
        if pending.session_id and pending.session_id != str(session_id):
            return False, "Mã xác nhận không khớp với phiên hội thoại hiện tại.", None

        # Parameter tamper verification
        if arguments is not None:
            supplied_hash = hashlib.sha256(json.dumps(arguments, sort_keys=True, default=str).encode('utf-8')).hexdigest()
            if supplied_hash != pending.param_hash:
                return False, 'Tham số hoặc mapping đã thay đổi. Cần tạo xác nhận mới.', None
        current_args_str = json.dumps(pending.arguments, sort_keys=True, default=str)
        current_hash = hashlib.sha256(current_args_str.encode("utf-8")).hexdigest()
        if hasattr(pending, "param_hash") and pending.param_hash and current_hash != pending.param_hash:
            return False, "Phát hiện giả mạo tham số (Parameter Tampering Detected). Mã xác nhận bị hủy.", None

        # Atomic single-use consumption
        pending.status = ActionStatus.CONSUMED.value
        pending.consumed_at = now
        pending.consumed_by = str(user_id)
        return True, None, pending


# Private execution capability: a frontend is_confirmed flag cannot mint this grant.
approved_execution = contextvars.ContextVar("approved_execution", default=None)


def has_execution_grant(tool_name, arguments):
    pending = approved_execution.get()
    if not pending or pending.tool_name != tool_name or pending.status != 'EXECUTING':
        return False
    ctx_user = __import__('app.mcp.core.context', fromlist=['current_tool_context']).current_tool_context.get()
    if not ctx_user or str(ctx_user.user_id) != pending.user_id:
        return False
    if pending.session_id and pending.session_id!=str(ctx_user.conversation_id):return False
    digest = hashlib.sha256(json.dumps(pending.arguments, sort_keys=True, default=str).encode('utf-8')).hexdigest()
    return digest == pending.param_hash and all(arguments.get(k) == v for k, v in pending.arguments.items())
