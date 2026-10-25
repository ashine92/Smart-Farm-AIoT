"""
Device model – IoT devices (sensor nodes, actuators, cameras) on a farm.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import DeviceStatus, DeviceType


class Device(BaseModel):
    """An IoT device registered in the platform."""

    __tablename__ = "devices"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(100), nullable=False,
    )
    device_type: Mapped[DeviceType] = mapped_column(
        String(20), nullable=False, index=True,
    )
    modbus_slave_id: Mapped[int] = mapped_column(
        Integer, nullable=True,
        comment="Modbus RTU slave address (1-247)",
    )
    status: Mapped[DeviceStatus] = mapped_column(
        String(20), default=DeviceStatus.OFFLINE, nullable=False,
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSON().with_variant(PG_JSONB, "postgresql"), default=dict, nullable=False,
        comment="Arbitrary key-value metadata (firmware version, hw revision, …)",
    )

    @property
    def is_active(self) -> bool:
        """User-controlled execution state (Start/Stop)."""
        if self.metadata_ and isinstance(self.metadata_, dict):
            return bool(self.metadata_.get("is_active", False))
        return False

    @is_active.setter
    def is_active(self, val: bool) -> None:
        meta = dict(self.metadata_ or {})
        meta["is_active"] = bool(val)
        self.metadata_ = meta

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="devices")
    telemetry_records = relationship(
        "Telemetry", back_populates="device", lazy="noload",
    )
    disease_detections = relationship(
        "DiseaseDetection", back_populates="device", lazy="noload",
    )
    alarms = relationship("Alarm", back_populates="device", lazy="noload")
