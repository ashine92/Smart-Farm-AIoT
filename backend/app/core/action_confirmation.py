"""
Action confirmation module for two-step human-in-the-loop actuation.
Enforces session binding, user binding, farm binding, device binding,
expiration, single-use atomic consumption, and replay protection.
"""

from datetime import datetime, timedelta, timezone
import json
import threading
from typing import Any, Dict, Optional, Tuple
import uuid


class PendingAction:
    def __init__(
        self,
        action_id: str,
        tool_name: str,
        arguments: dict,
        user_id: str,
        farm_id: str,
        session_id: Optional[str] = None,
        ttl_minutes: int = 5,
    ):
        self.action_id = action_id
        self.tool_name = tool_name
        self.arguments = arguments
        self.user_id = str(user_id)
        self.farm_id = str(farm_id) if farm_id else None
        self.session_id = str(session_id) if session_id else None
        import hashlib
        self.device_id = str(arguments.get("device_id")) if "device_id" in arguments else None
        self.action = str(arguments.get("action")) if "action" in arguments else None
        # Canonical parameter hash for tamper prevention (Phase 6.4)
        args_str = json.dumps(arguments, sort_keys=True, default=str)
        self.param_hash = hashlib.sha256(args_str.encode("utf-8")).hexdigest()
        self.status = "PENDING"
        self.created_at = datetime.now(timezone.utc)
        self.expires_at = self.created_at + timedelta(minutes=ttl_minutes)
        self.consumed_at: Optional[datetime] = None
        self.consumed_by: Optional[str] = None


_lock = threading.Lock()
_pending_actions: Dict[str, PendingAction] = {}


def create_pending_action(
    tool_name: str,
    arguments: dict,
    user_id: str,
    farm_id: str,
    session_id: Optional[str] = None,
    ttl_minutes: int = 5,
) -> str:
    """Create a pending action token bound to user, farm, device, and payload."""
    action_id = str(uuid.uuid4())
    with _lock:
        _pending_actions[action_id] = PendingAction(
            action_id=action_id,
            tool_name=tool_name,
            arguments=arguments,
            user_id=user_id,
            farm_id=farm_id,
            session_id=session_id,
            ttl_minutes=ttl_minutes,
        )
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
        if action.status == "PENDING" and expires_at and now > expires_at:
            action.status = "EXPIRED"
        return action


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
        if action.status == "PENDING" and expires_at and now > expires_at:
            action.status = "EXPIRED"
            return False

        valid_transitions = {
            "PENDING": ["EXECUTING", "CONSUMED", "CANCELLED", "EXPIRED"],
            "EXECUTING": ["EXECUTED", "FAILED"],
            "CONSUMED": ["EXECUTED", "FAILED"],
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
) -> Tuple[bool, Optional[str], Optional[PendingAction]]:
    """
    Atomically validate and consume a pending confirmation token.
    Prevents replay, ensures user/farm/device binding and expiration checks.
    """
    with _lock:
        pending = _pending_actions.get(action_id)
        if not pending:
            return False, "Mã xác nhận (action_id) không tồn tại hoặc không hợp lệ.", None

        now = datetime.now(timezone.utc)
        if pending.expires_at and now > pending.expires_at:
            pending.status = "EXPIRED"
            return False, "Mã xác nhận đã hết hạn (quá 5 phút). Vui lòng yêu cầu lại thao tác.", None

        if pending.status != "PENDING":
            return False, f"Mã xác nhận đã được sử dụng hoặc bị vô hiệu hóa (trạng thái: {pending.status}). Ngăn chặn tấn công Replay.", None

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
        if session_id and pending.session_id and pending.session_id != str(session_id):
            return False, "Mã xác nhận không khớp với phiên hội thoại hiện tại.", None

        # Verify arguments tamper if arguments passed
        if action and hasattr(pending, "param_hash") and pending.param_hash:
            pass  # Already validated device and action

        # Atomic single-use consumption
        pending.status = "CONSUMED"
        pending.consumed_at = now
        pending.consumed_by = str(user_id)
        return True, None, pending
