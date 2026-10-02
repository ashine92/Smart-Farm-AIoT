"""
Farm log model – manual activity records by farm operators.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, func, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import FarmActivityType


class FarmLog(BaseModel):
    """A manual log entry for a farming activity."""

    __tablename__ = "farm_logs"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    activity_type: Mapped[FarmActivityType] = mapped_column(
        String(30), nullable=False, index=True,
    )
    description: Mapped[str] = mapped_column(
        Text, nullable=False,
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSON().with_variant(PG_JSONB, "postgresql"), default=dict, nullable=False,
        comment="Extra structured data (quantity, unit, product used, …)",
    )
    logged_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="When the activity actually happened",
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="farm_logs")
    user = relationship("User", back_populates="farm_logs")
