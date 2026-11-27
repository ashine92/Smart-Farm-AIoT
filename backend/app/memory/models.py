"""
SQLAlchemy models for the Agent Memory system.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, TSVECTOR as PG_TSVECTOR, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import MemoryStatus, MemoryType


class AgentMemory(BaseModel):
    """A single memory fact extracted from user conversations."""

    __tablename__ = "agent_memories"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    memory_type: Mapped[MemoryType] = mapped_column(
        String(30), nullable=False, index=True
    )
    subject: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True
    )
    content: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    status: Mapped[MemoryStatus] = mapped_column(
        String(20), default=MemoryStatus.CANDIDATE, nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(
        Float, default=0.7, nullable=False
    )

    # Provenance
    source_session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_excerpt: Mapped[str | None] = mapped_column(
        String(200), nullable=True
    )

    # Supersede chain
    supersedes_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_memories.id", ondelete="SET NULL"),
        nullable=True,
    )
    superseded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("agent_memories.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Multi-value flag
    is_multi_value: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )

    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSON().with_variant(PG_JSONB, "postgresql"), default=dict, nullable=True
    )

    search_vector = mapped_column(Text().with_variant(PG_TSVECTOR, "postgresql"))

    # Relationships
    user = relationship("User")
    farm = relationship("Farm")
    source_session = relationship("ChatSession")
    source_message = relationship("ChatMessage")


class SessionSummary(BaseModel):
    """Summary of a chat session's message range."""

    __tablename__ = "session_summaries"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    summary_text: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    message_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False
    )
    last_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True,
    )

    key_topics: Mapped[list | None] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), default=list, nullable=True
    )
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSON().with_variant(PG_JSONB, "postgresql"), default=dict, nullable=True
    )

    # Relationships
    session = relationship("ChatSession")
    user = relationship("User")
    last_message = relationship("ChatMessage")


class AgentReflection(BaseModel):
    """
    Stage 2: Episodic Reflection & Experience Replay model (`agent_reflections`).
    Stores structured self-critique tuples:
      Experience = <Goal (Mục tiêu), Plan (Kế hoạch), Error Encountered (Lỗi gặp phải), Lesson Learned (Bài học kinh nghiệm)>
    """

    __tablename__ = "agent_reflections"

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    farm_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    skill_name: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True, default="farm-research"
    )
    intent: Mapped[str | None] = mapped_column(
        String(100), nullable=True, index=True
    )

    # Experience = <Mục tiêu, Kế hoạch, Lỗi gặp phải, Bài học kinh nghiệm>
    goal: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    plan: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    error_encountered: Mapped[str] = mapped_column(
        Text, nullable=False
    )
    lesson_learned: Mapped[str] = mapped_column(
        Text, nullable=False
    )

    had_error: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True
    )
    confidence: Mapped[float] = mapped_column(
        Float, default=0.85, nullable=False
    )
    tool_trace: Mapped[list | None] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), default=list, nullable=True
    )
    metadata_: Mapped[dict | None] = mapped_column(
        "metadata", JSON().with_variant(PG_JSONB, "postgresql"), default=dict, nullable=True
    )

