"""
MCP protocol types and data structures.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator


class ToolInputSchema(BaseModel):
    """JSON Schema for tool input parameters."""

    type: str = "object"
    properties: Dict[str, Any] = Field(default_factory=dict)
    required: List[str] = Field(default_factory=list)


class RiskLevel(str, Enum):
    L0 = "L0"  # Read-only, auto execution
    L1 = "L1"  # Conditional approval / low risk side effect
    L2 = "L2"  # Mandatory human approval (e.g. pump actuation)
    L3 = "L3"  # Enhanced approval / destructive


class MCPTool(BaseModel):
    """MCP Tool definition with Risk & HITL governance."""

    name: str
    description: str
    inputSchema: ToolInputSchema = Field(default_factory=ToolInputSchema)
    required_permission: Optional[str] = None
    side_effect: bool = False
    requires_confirmation: bool = False
    risk_level: RiskLevel = Field(default=RiskLevel.L0)
    category: str = Field(default="general")
    canonical_name: Optional[str] = None
    aliases: List[str] = Field(default_factory=list)
    additional_search_text: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    pin: bool = False
    version: str = "1.0.0"
    source_type: str = "INTERNAL"
    server_id: Optional[str] = None
    remote_tool_name: Optional[str] = None
    availability_status: str = "READY"
    operation_kind: Optional[str] = None


class MCPToolResult(BaseModel):
    """Result from a tool execution."""

    content: List[Dict[str, Any]] = Field(default_factory=list)
    isError: bool = False
    provenance: Optional[Dict[str, Any]] = None

    @model_validator(mode='after')
    def public_content(self):
        from app.core.public_data import redact
        self.content = redact(self.content)
        self.provenance = redact(self.provenance)
        return self

    @classmethod
    def text(cls, text: str) -> "MCPToolResult":
        return cls(content=[{"type": "text", "text": text}])

    @classmethod
    def json_result(cls, data: Any) -> "MCPToolResult":
        import json
        return cls(content=[{"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}])

    @classmethod
    def error(cls, message: str) -> "MCPToolResult":
        return cls(content=[{"type": "text", "text": message}], isError=True)


class MCPResource(BaseModel):
    """MCP Resource definition."""

    uri: str
    name: str
    description: Optional[str] = None
    mimeType: Optional[str] = None


class MCPPrompt(BaseModel):
    """MCP Prompt definition."""

    name: str
    description: Optional[str] = None
    arguments: List[Dict[str, Any]] = Field(default_factory=list)
