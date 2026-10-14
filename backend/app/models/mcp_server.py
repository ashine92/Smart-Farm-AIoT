"""
MCP Server Database Models.
"""

from sqlalchemy import String, Boolean, JSON, Text, DateTime
from sqlalchemy.orm import mapped_column, Mapped
from datetime import datetime

from app.models.base import BaseModel


class McpServer(BaseModel):
    """External MCP Servers configuration."""

    __tablename__ = "mcp_servers"

    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    transport: Mapped[str] = mapped_column(String(50), nullable=False)
    
    endpoint_url: Mapped[str] = mapped_column(String(1000), nullable=True)
    command: Mapped[str] = mapped_column(String(1000), nullable=True)
    args: Mapped[list] = mapped_column(JSON, nullable=True)
    env: Mapped[dict] = mapped_column(JSON, nullable=True)
    
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    connection_status: Mapped[str] = mapped_column(String(50), default="DISCONNECTED")
    
    last_connected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    last_discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, nullable=True)
