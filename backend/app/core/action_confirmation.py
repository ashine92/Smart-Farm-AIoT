import json
import uuid
from typing import Any, Dict, Optional
from datetime import datetime, timedelta

class PendingAction:
    def __init__(self, action_id: str, tool_name: str, arguments: dict, user_id: str, farm_id: str):
        self.action_id = action_id
        self.tool_name = tool_name
        self.arguments = arguments
        self.user_id = user_id
        self.farm_id = farm_id
        self.status = "PENDING"
        self.expires_at = datetime.utcnow() + timedelta(minutes=5)

_pending_actions = {}

def create_pending_action(tool_name: str, arguments: dict, user_id: str, farm_id: str) -> str:
    action_id = str(uuid.uuid4())
    _pending_actions[action_id] = PendingAction(action_id, tool_name, arguments, user_id, farm_id)
    return action_id

def get_pending_action(action_id: str) -> Optional[PendingAction]:
    action = _pending_actions.get(action_id)
    if action and action.status == "PENDING" and datetime.utcnow() > action.expires_at:
        action.status = "EXPIRED"
    return action

def update_action_status(action_id: str, new_status: str) -> bool:
    action = get_pending_action(action_id)
    if not action:
        return False
        
    valid_transitions = {
        "PENDING": ["EXECUTING", "CANCELLED", "EXPIRED"],
        "EXECUTING": ["EXECUTED", "FAILED"],
    }
    
    if new_status not in valid_transitions.get(action.status, []):
        # get_pending_action might return an EXPIRED action directly, which is no longer PENDING.
        # So we can't transition it further.
        return False
        
    action.status = new_status
    return True
