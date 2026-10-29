"""
NotificationRule Database Model.
Configurable deterministic alert rules for IoT telemetry and farm operational events.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import AlarmSeverity


class NotificationRule(BaseModel):
    """Configurable alert rule triggered by telemetry or farm events."""

    __tablename__ = "notification_rules"

    farm_id: Mapped[UUID] = mapped_column(
        ForeignKey("farms.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    
    rule_id: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
        comment="Unique identifier of rule within farm (e.g. soil_moisture_low, temp_high)",
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Event trigger type: sensor_threshold | device_status | irrigation_deficit
    event_type: Mapped[str] = mapped_column(String(100), default="sensor_threshold", nullable=False)
    device_id: Mapped[Optional[UUID]] = mapped_column(ForeignKey("devices.id", ondelete="SET NULL"), nullable=True)

    # Threshold condition
    metric: Mapped[str] = mapped_column(String(100), nullable=False, comment="soil_moisture, temperature, humidity, ph, ec")
    operator: Mapped[str] = mapped_column(String(10), nullable=False, comment="lt, lte, gt, gte, eq")
    threshold: Mapped[float] = mapped_column(Float, nullable=False)

    # Time limits & Flooding protection
    duration_seconds: Mapped[int] = mapped_column(Integer, default=300, nullable=False, comment="Time value must violate threshold before alerting")
    cooldown_seconds: Mapped[int] = mapped_column(Integer, default=1800, nullable=False, comment="Minimum seconds between repeat alerts")
    
    # Severity & Channels
    severity: Mapped[str] = mapped_column(String(20), default="WARNING", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    
    # Target Recipients (specific email list)
    recipient_emails: Mapped[List[str]] = mapped_column(JSON, default=list, nullable=False)

    # State tracking
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    farm = relationship("Farm")
    device = relationship("Device")
