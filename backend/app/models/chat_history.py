"""
Chat history model – individual messages in AI conversations.

Replaces the old ``conversations`` table that stored all messages as a
single JSONB blob.  Each row is one message, allowing efficient queries,
token counting, and proper FK constraints.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import ChatRole


class ChatSession(BaseModel):
    """A logical conversation session between a user and the AI agent."""

    __tablename__ = "chat_sessions"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        String(255), default="New Conversation", nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        default=True, nullable=False,
    )

    # ── Relationships ────────────────────────────────────────────────────
    user = relationship("User", back_populates="chat_sessions")
    messages = relationship(
        "ChatMessage",
        back_populates="session",
        lazy="selectin",
        order_by="ChatMessage.created_at",
        cascade="all, delete-orphan",
    )


class ChatMessage(BaseModel):
    """A single message within a chat session."""

    __tablename__ = "chat_messages"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("chat_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[ChatRole] = mapped_column(
        String(20), nullable=False,
        comment="user | assistant | system | tool",
    )
    content: Mapped[str] = mapped_column(
        Text, nullable=False,
    )
    tool_calls: Mapped[dict | None] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), nullable=True,
        comment="Structured tool call/result when role='tool'",
    )
    trace_data: Mapped[list | dict | None] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), nullable=True,
        comment="Structured list of executed tools and intermediate observations",
    )
    metrics: Mapped[dict | None] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), nullable=True,
        comment="Execution metrics (latency, TTFT, token counts, provider)",
    )
    token_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False,
        comment="Estimated token count for context-window management",
    )

    # ── Relationships ────────────────────────────────────────────────────
    session = relationship("ChatSession", back_populates="messages")

