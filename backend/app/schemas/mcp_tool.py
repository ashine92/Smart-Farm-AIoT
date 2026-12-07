"""
MCP Tool Management Schemas.
"""

from typing import Any, Dict, List, Optional, Union
from uuid import UUID
from pydantic import BaseModel, ConfigDict


class McpToolBase(BaseModel):
    name: str
    display_name: Optional[str] = None
    description: str
    input_schema: Dict[str, Any]
    output_schema: Optional[Dict[str, Any]] = None
    enabled: bool = True
    version: int = 1
    server_id: Optional[str] = None
    transport: Optional[str] = None
    endpoint: Optional[str] = None
    timeout: Optional[int] = None
    metadata_config: Optional[Dict[str, Any]] = None
    category: Optional[str] = None
    source_type: str = "INTERNAL"
    remote_tool_name: Optional[str] = None


class McpToolCreate(McpToolBase):
    pass


class McpToolUpdate(BaseModel):
    display_name: Optional[str] = None
    description: Optional[str] = None
    input_schema: Optional[Dict[str, Any]] = None
    output_schema: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None
    version: Optional[int] = None
    server_id: Optional[str] = None
    transport: Optional[str] = None
    endpoint: Optional[str] = None
    timeout: Optional[int] = None
    metadata_config: Optional[Dict[str, Any]] = None
    category: Optional[str] = None


class McpToolResponse(McpToolBase):
    id: Union[UUID, str]
    agent_available: bool = False
    availability_status: Optional[str] = None
    availability_reason: Optional[str] = None
    
    model_config = ConfigDict(from_attributes=True)


class ToolExecutionBase(BaseModel):
    execution_id: str
    tool_id: Optional[Union[UUID, str]] = None
    tool_name: str
    status: str
    started_at: float
    completed_at: Optional[float] = None
    duration_ms: Optional[int] = None
    input_data: Optional[Dict[str, Any]] = None
    output_data: Optional[Dict[str, Any]] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    user_id: Optional[Union[UUID, str]] = None
    farm_id: Optional[Union[UUID, str]] = None
    conversation_id: Optional[str] = None
    agent_run_id: Optional[str] = None
    trace_id: Optional[str] = None
    correlation_id: Optional[str] = None


class ToolExecutionResponse(ToolExecutionBase):
    id: Union[UUID, str]

    model_config = ConfigDict(from_attributes=True)
