"""
Alarm model – threshold violations and system alerts.
"""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import AlarmSeverity, AlarmStatus


class Alarm(BaseModel):
    """An alarm raised by the ThingsBoard Rule Engine or system checks."""

    __tablename__ = "alarms"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    alarm_type: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True,
        comment="e.g. high_temperature, low_soil_moisture, device_offline",
    )
    severity: Mapped[AlarmSeverity] = mapped_column(
        String(20), default=AlarmSeverity.WARNING, nullable=False,
    )
    status: Mapped[AlarmStatus] = mapped_column(
        String(20), default=AlarmStatus.ACTIVE, nullable=False,
    )
    message: Mapped[str] = mapped_column(
        Text, nullable=False,
    )
    triggered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
    )
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    acknowledged_by: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        comment="User who acknowledged the alarm",
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="alarms")
    device = relationship("Device", back_populates="alarms")
    acknowledger = relationship("User", foreign_keys=[acknowledged_by])
