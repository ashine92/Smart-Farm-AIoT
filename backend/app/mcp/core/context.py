import contextvars
from typing import Set, Optional
from uuid import UUID
from pydantic import BaseModel, PrivateAttr

class ToolExecutionContext(BaseModel):
    _pump_source_cache: dict = PrivateAttr(default_factory=dict)
    _previous_target: dict = PrivateAttr(default_factory=dict)
    _target_request: dict = PrivateAttr(default_factory=dict)
    _original_request: str = PrivateAttr(default='')
    _turn_provenance: dict = PrivateAttr(default_factory=dict)
    _report_source_execution_ids: list = PrivateAttr(default_factory=list)
    # Set only by trusted evaluation runners, never by normal chat input.
    # Paid API accounting stays enforced independently by BudgetTransport.
    _evaluation_case_key: Optional[str] = PrivateAttr(default=None)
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

    def get(self, key: str, default=None):
        return getattr(self, key, default)

# Context variable for tool execution
current_tool_context = contextvars.ContextVar("current_tool_context", default=None)
current_tool_call_id = contextvars.ContextVar("current_tool_call_id", default=None)
ToolContext = ToolExecutionContext
