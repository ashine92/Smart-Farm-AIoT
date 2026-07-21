"""
Batch and Traceability models.
"""

from typing import List, Optional
from datetime import datetime
import uuid

from sqlalchemy import String, Text, DateTime, Boolean, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class FarmBatch(BaseModel):
    """A farming batch for traceability (e.g., L01)."""

    __tablename__ = "farm_batches"

    batch_code: Mapped[str] = mapped_column(String(50), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    farm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("farms.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="PLANNING", nullable=False)
    seed_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    harvest_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    timeline_events: Mapped[List["BatchTimelineEvent"]] = relationship(
        "BatchTimelineEvent",
        back_populates="batch",
        cascade="all, delete-orphan",
        order_by="BatchTimelineEvent.event_date"
    )


class BatchTimelineEvent(BaseModel):
    """Timeline event for a farm batch."""

    __tablename__ = "batch_timeline_events"

    batch_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("farm_batches.id", ondelete="CASCADE"), index=True, nullable=False)
    step_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    event_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    icon_type: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Relationships
    batch: Mapped["FarmBatch"] = relationship("FarmBatch", back_populates="timeline_events")
