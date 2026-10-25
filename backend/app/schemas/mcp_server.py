"""
MCP Server Schemas.
"""

from typing import Optional, Dict, Any, List, Union
from uuid import UUID
from pydantic import BaseModel, ConfigDict
from datetime import datetime

class McpServerBase(BaseModel):
    name: str
    description: Optional[str] = None
    transport: str
    endpoint_url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    enabled: bool = True


class McpServerCreate(BaseModel):
    name: str
    description: Optional[str] = None
    transport: str
    endpoint_url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None


class McpServerUpdate(BaseModel):
    description: Optional[str] = None
    transport: Optional[str] = None
    endpoint_url: Optional[str] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    env: Optional[Dict[str, str]] = None
    enabled: Optional[bool] = None


class McpServerResponse(McpServerBase):
    id: Union[UUID, str]
    connection_status: str
    last_connected_at: Optional[datetime] = None
    last_discovered_at: Optional[datetime] = None
    last_error: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    model_config = ConfigDict(from_attributes=True)
