"""
Pydantic schemas for Agent Memory.
"""

import re
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import MemoryStatus, MemoryType


class MemoryCandidate(BaseModel):
    """Memory extracted by LLM, pending validation."""

    memory_type: MemoryType = Field(
        description="The category of the extracted memory fact."
    )
    subject: str = Field(
        description="A stable key for the fact, e.g., 'farm.greenhouse.2.crop'."
    )
    content: str = Field(
        description="The actual fact content."
    )
    confidence: float = Field(
        description="Confidence score (0.0 to 1.0).", ge=0.0, le=1.0
    )
    source_excerpt: str = Field(
        default="", description="Relevant excerpt from the message."
    )

    @field_validator("subject")
    @classmethod
    def validate_subject(cls, v: str) -> str:
        """Enforce naming convention for subjects."""
        if not re.match(r'^[a-z][a-z0-9_.]*$', v):
            raise ValueError(f"Invalid subject format: {v}")
        return v


class MemoryResponse(BaseModel):
    """Schema for a saved memory."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID
    farm_id: Optional[UUID] = None
    memory_type: MemoryType
    subject: str
    content: str
    status: MemoryStatus
    confidence: float
    source_session_id: Optional[UUID] = None
    source_message_id: Optional[UUID] = None
    source_excerpt: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SessionSummaryResponse(BaseModel):
    """Schema for a session summary."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    session_id: UUID
    user_id: UUID
    summary_text: str
    message_count: int
    last_message_id: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
