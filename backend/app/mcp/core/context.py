import contextvars
from typing import Set, Optional
from uuid import UUID
from pydantic import BaseModel

class ToolExecutionContext(BaseModel):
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
ToolContext = ToolExecutionContext
