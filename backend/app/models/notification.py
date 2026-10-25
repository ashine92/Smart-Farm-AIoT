"""
Notification and NotificationDelivery models.
Supports in-app inbox, real-time WebSocket distribution, and transactional email dispatch.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

from sqlalchemy import String, Text, DateTime, Integer, ForeignKey, JSON
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import AlarmSeverity, NotificationChannel, NotificationDeliveryStatus


class Notification(BaseModel):
    """A persistent multi-channel notification for farm managers and operators."""

    __tablename__ = "notifications"

    event_id: Mapped[str] = mapped_column(
        String(150),
        index=True,
        nullable=False,
        comment="Unique idempotency key or source event correlation ID",
    )
    event_type: Mapped[str] = mapped_column(
        String(100),
        index=True,
        nullable=False,
        comment="e.g. TELEMETRY_ANOMALY, SENSOR_OFFLINE, PUMP_ABNORMAL, FAO56_DEFICIT",
    )
    severity: Mapped[AlarmSeverity] = mapped_column(
        String(20),
        default=AlarmSeverity.INFO,
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    zone_id: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        comment="Optional field or sub-plot zone identifier",
    )
    recipient_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="Specific user recipient. If null, targets all farm members",
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    message: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    metadata_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(
        JSON,
        nullable=True,
        comment="Diagnostic payload: metric values, bounds, ThingsBoard timestamps",
    )
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm")
    recipient = relationship("User")
    deliveries: Mapped[List["NotificationDelivery"]] = relationship(
        "NotificationDelivery",
        back_populates="notification",
        cascade="all, delete-orphan",
        order_by="NotificationDelivery.created_at",
        lazy="selectin",
    )


class NotificationDelivery(BaseModel):
    """Delivery attempt tracker per transport channel."""

    __tablename__ = "notification_deliveries"

    notification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("notifications.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    channel: Mapped[NotificationChannel] = mapped_column(
        String(20),
        nullable=False,
        index=True,
    )
    status: Mapped[NotificationDeliveryStatus] = mapped_column(
        String(20),
        default=NotificationDeliveryStatus.PENDING,
        nullable=False,
        index=True,
    )
    recipient_email: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    provider_message_id: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    attempt_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    last_attempt_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    error_code: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
    )
    error_detail: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # ── Relationships ────────────────────────────────────────────────────
    notification: Mapped["Notification"] = relationship(
        "Notification",
        back_populates="deliveries",
    )
