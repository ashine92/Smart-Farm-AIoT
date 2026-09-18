"""
Chat history schemas for request / response validation.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ChatRole


class ChatMessageRequest(BaseModel):
    """Schema for sending a new message to the AI."""

    session_id: Optional[UUID] = None
    content: Optional[str] = None
    message: Optional[str] = None
    farm_id: Optional[UUID] = None
    selected_doc_ids: Optional[List[str]] = Field(default_factory=list)
    selected_tools: Optional[List[str]] = None
    image_data: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)


class ChatMessageResponse(BaseModel):
    """Schema for a single message in the response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    role: str
    content: str
    tool_calls: Optional[Dict[str, Any]] = None
    trace_data: Optional[Any] = None
    metrics: Optional[Dict[str, Any]] = None
    created_at: datetime


class ChatSessionCreate(BaseModel):
    """Schema for creating a new session."""

    title: Optional[str] = "New Conversation"


class ChatSessionResponse(BaseModel):
    """Schema for a chat session summary."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    title: str = "New Conversation"
    is_active: bool = True
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None
    message_count: Optional[int] = None


class ChatSessionDetailResponse(ChatSessionResponse):
    """Schema for a chat session including messages."""

    messages: List[ChatMessageResponse] = Field(default_factory=list)
