"""
Chat history schemas for request / response validation.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.models.enums import ChatRole


class ChatMessageRequest(BaseModel):
    """Schema for sending a new message to the AI."""

    session_id: Optional[UUID] = None
    request_id: Optional[UUID] = None
    content: Optional[str] = None
    message: Optional[str] = None
    farm_id: Optional[UUID] = None
    selected_device_id: Optional[str] = None
    selected_doc_ids: Optional[List[str]] = Field(default_factory=list)
    selected_tools: Optional[List[str]] = None
    image_data: Optional[str] = None
    input_modality: Optional[str] = None
    voice_transcript: Optional[str] = None
    stt_provider: Optional[str] = None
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
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    created_at: datetime

    @model_validator(mode="after")
    def _populate_verified_citations(self) -> "ChatMessageResponse":
        if not self.citations and isinstance(self.metrics, dict):
            stored_citations = self.metrics.get("citations")
            if isinstance(stored_citations, list):
                self.citations = stored_citations
        return self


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
