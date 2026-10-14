"""
MCP Tool Registry and Execution Database Models.
"""

from typing import Any, Dict
from sqlalchemy import Column, String, Boolean, JSON, Integer, Text, ForeignKey, BigInteger, Float
from sqlalchemy.orm import mapped_column, Mapped

from app.models.base import BaseModel


class McpTool(BaseModel):
    """Registered MCP Tools configuration and status."""

    __tablename__ = "mcp_tools"

    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    
    input_schema: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    output_schema: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=True, default=dict)
    
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    
    # Optional fields for extensibility
    source_type: Mapped[str] = mapped_column(String(50), default="INTERNAL")
    remote_tool_name: Mapped[str] = mapped_column(String(255), nullable=True)
    server_id: Mapped[str] = mapped_column(String(255), nullable=True)
    transport: Mapped[str] = mapped_column(String(50), nullable=True)
    endpoint: Mapped[str] = mapped_column(String(500), nullable=True)
    timeout: Mapped[int] = mapped_column(Integer, nullable=True)
    metadata_config: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=True, default=dict)
    category: Mapped[str] = mapped_column(String(100), nullable=True)


class ToolExecution(BaseModel):
    """Execution logs for MCP Tool calls by the Agent."""

    __tablename__ = "tool_executions"

    execution_id: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    tool_id: Mapped[str] = mapped_column(ForeignKey("mcp_tools.id"), nullable=True)
    tool_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)

    status: Mapped[str] = mapped_column(String(50), index=True, nullable=False) # SUCCESS, FAILED, TIMEOUT, etc.

    started_at: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    completed_at: Mapped[float] = mapped_column(Float, nullable=True)
    duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=True)

    input_data: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=True)
    output_data: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=True)

    error_code: Mapped[str] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str] = mapped_column(Text, nullable=True)

    user_id: Mapped[str] = mapped_column(String(36), index=True, nullable=True)
    farm_id: Mapped[str] = mapped_column(String(36), index=True, nullable=True)
    conversation_id: Mapped[str] = mapped_column(String(255), index=True, nullable=True)
    agent_run_id: Mapped[str] = mapped_column(String(255), nullable=True)
    trace_id: Mapped[str] = mapped_column(String(255), nullable=True)
    correlation_id: Mapped[str] = mapped_column(String(255), nullable=True)

