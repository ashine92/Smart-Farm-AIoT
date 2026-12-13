import contextvars
from typing import Any, Dict, List, Set, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, PrivateAttr

class ToolExecutionContext(BaseModel):
    model_config = ConfigDict(extra="allow")

    user_id: UUID
    user_role: str
    permissions: Set[str]
    active_farm_id: Optional[UUID] = None
    selected_device_id: Optional[str] = None
    allowed_farm_ids: Optional[Set[UUID]] = None
    conversation_id: Optional[str] = None
    request_id: Optional[str] = None
    is_confirmed: bool = False
    soil_moisture_pct: Optional[float] = None
    sandbox_fixture_id: Optional[str] = None
    device_online: bool = True

    _turn_provenance: Dict[str, Any] = PrivateAttr(default_factory=dict)
    _report_source_execution_ids: List[str] = PrivateAttr(default_factory=list)
    _target_request: Dict[str, Any] = PrivateAttr(default_factory=dict)

    def get(self, key: str, default=None):
        return getattr(self, key, default)

# Context variables for tool execution
current_tool_context = contextvars.ContextVar("current_tool_context", default=None)
current_tool_call_id = contextvars.ContextVar("current_tool_call_id", default=None)
ToolContext = ToolExecutionContext
