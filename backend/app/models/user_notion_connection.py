"""
User Notion Connection Database Model.
Stores encrypted OAuth credentials and workspace metadata per user.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class UserNotionConnection(BaseModel):
    """Encrypted Notion OAuth credentials and workspace association per user."""

    __tablename__ = "user_notion_connections"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    
    # Encrypted tokens (AES-GCM / Fernet encrypted string, never plaintext)
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    # Workspace & User identity metadata from Notion
    workspace_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    workspace_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    workspace_icon: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    notion_user_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    email_domain: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    bot_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    # Connection state & Transport details
    transport: Mapped[str] = mapped_column(String(50), default="streamable_http")  # streamable_http or sse
    endpoint_url: Mapped[str] = mapped_column(String(500), default="https://mcp.notion.com/mcp")
    connection_status: Mapped[str] = mapped_column(String(50), default="CONNECTED")  # CONNECTED, EXPIRED, ERROR, DISCONNECTED
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_connected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", backref="notion_connection", lazy="joined")
