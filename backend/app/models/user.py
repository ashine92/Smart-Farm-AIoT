"""
User model for authentication and authorization.
"""

import uuid
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import UserRole


class User(BaseModel):
    """User account model."""

    __tablename__ = "users"

    username: Mapped[str] = mapped_column(
        String(50), unique=True, index=True, nullable=False,
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False,
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255), nullable=False,
    )
    full_name: Mapped[str] = mapped_column(
        String(100), nullable=False,
    )
    role: Mapped[UserRole] = mapped_column(
        String(30), default=UserRole.FARMER, nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False,
    )
    farm_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Primary farm the user belongs to",
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="users", foreign_keys=[farm_id])
    farm_assignments = relationship(
        "UserFarmAssignment",
        back_populates="user",
        foreign_keys="UserFarmAssignment.user_id",
        cascade="all, delete-orphan",
        lazy="noload",
    )
    chat_sessions = relationship(
        "ChatSession", back_populates="user", lazy="noload",
    )
    farm_logs = relationship(
        "FarmLog", back_populates="user", lazy="noload",
    )
