"""
User–Farm assignment model for FARM_MANAGER multi-farm access.

This association table enables a many-to-many relationship between
Users (specifically FARM_MANAGERs) and Farms they are authorized to manage.

FARMER users continue to use the simpler ``users.farm_id`` FK.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class UserFarmAssignment(BaseModel):
    """Records which farms a FARM_MANAGER is authorized to manage.

    Schema::

        users ──1:N── user_farm_assignments ──N:1── farms
    """

    __tablename__ = "user_farm_assignments"
    __table_args__ = (
        UniqueConstraint("user_id", "farm_id", name="uq_user_farm"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    assigned_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="The ADMIN who created this assignment",
    )

    # ── Relationships ────────────────────────────────────────────────────
    user = relationship("User", foreign_keys=[user_id], back_populates="farm_assignments")
    farm = relationship("Farm", back_populates="manager_assignments")
    assigned_by_user = relationship("User", foreign_keys=[assigned_by])
