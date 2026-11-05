"""
User Google Connection Database Model.
Stores encrypted OAuth credentials and service status for Gmail API & Google Drive MCP.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class UserGoogleConnection(BaseModel):
    """Encrypted Google OAuth credentials and service association per user."""

    __tablename__ = "user_google_connections"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )

    # Encrypted tokens (AES-Fernet encrypted string, never plaintext)
    encrypted_access_token: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Google Account Identity
    google_email: Mapped[Optional[str]] = mapped_column(String(255), index=True, nullable=True)
    google_user_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    google_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    google_picture: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)

    # Granted Scopes
    granted_scopes: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)
    has_gmail_send: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_drive_access: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Gmail Service Status: CONNECTED | EXPIRED | DISCONNECTED
    gmail_status: Mapped[str] = mapped_column(String(50), default="DISCONNECTED", nullable=False)

    # Google Drive MCP Status: CONNECTED | BLOCKED_PREVIEW | EXPIRED | DISCONNECTED
    drive_status: Mapped[str] = mapped_column(String(50), default="DISCONNECTED", nullable=False)
    drive_endpoint_url: Mapped[str] = mapped_column(String(500), default="https://drivemcp.googleapis.com/mcp/v1", nullable=False)
    transport: Mapped[str] = mapped_column(String(50), default="streamable_http", nullable=False)

    # Observability & Health
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_connected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", backref="google_connection", lazy="joined")

    @property
    def is_connected(self) -> bool:
        return self.drive_status == "CONNECTED" or self.gmail_status == "CONNECTED"

    @property
    def is_drive_connected(self) -> bool:
        return self.drive_status == "CONNECTED" and self.has_drive_access
