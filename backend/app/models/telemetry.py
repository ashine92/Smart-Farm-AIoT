"""
Telemetry model – time-series sensor readings from edge devices.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Telemetry(BaseModel):
    """A single telemetry reading from a sensor node."""

    __tablename__ = "telemetry"

    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # ── Sensor values ────────────────────────────────────────────────────
    temperature: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Air temperature (°C)",
    )
    humidity: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Air humidity (%)",
    )
    soil_moisture: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Soil moisture (%)",
    )
    soil_temperature: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Soil temperature (°C)",
    )
    ph: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Soil / nutrient solution pH",
    )
    ec: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Electrical conductivity (mS/cm)",
    )
    npk_n: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Nitrogen (mg/kg)",
    )
    npk_p: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Phosphorus (mg/kg)",
    )
    npk_k: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Potassium (mg/kg)",
    )
    light: Mapped[float] = mapped_column(
        Float, nullable=True, comment="Light intensity (lux)",
    )

    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="Timestamp when the reading was captured at the edge",
    )
    is_synced_to_tb: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, index=True,
        comment="Whether this reading has been accepted by ThingsBoard",
    )

    # ── Relationships ────────────────────────────────────────────────────
    device = relationship("Device", back_populates="telemetry_records")
    farm = relationship("Farm", back_populates="telemetry_records")

    # ── Table arguments ──────────────────────────────────────────────────
    __table_args__ = (
        Index("ix_telemetry_farm_recorded", "farm_id", "recorded_at"),
        Index("ix_telemetry_device_recorded", "device_id", "recorded_at"),
    )
