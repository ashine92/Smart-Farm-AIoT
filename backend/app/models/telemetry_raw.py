"""Partitioned raw telemetry captured from physical devices."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TelemetryRaw(Base):
    __tablename__ = "telemetry_raw"
    __table_args__ = (
        Index("ix_telemetry_raw_device_recorded", "device_id", "recorded_at"),
        Index("ix_telemetry_raw_farm_recorded", "farm_id", "recorded_at"),
        {"postgresql_partition_by": "RANGE (recorded_at)"},
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE"), nullable=False,
    )
    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("farms.id", ondelete="CASCADE"), nullable=False,
    )
    temperature: Mapped[float | None] = mapped_column(Float)
    humidity: Mapped[float | None] = mapped_column(Float)
    soil_moisture: Mapped[float | None] = mapped_column(Float)
    ph: Mapped[float | None] = mapped_column(Float)
    ec: Mapped[float | None] = mapped_column(Float)
    npk_n: Mapped[float | None] = mapped_column(Float)
    npk_p: Mapped[float | None] = mapped_column(Float)
    npk_k: Mapped[float | None] = mapped_column(Float)
    light: Mapped[float | None] = mapped_column(Float)
    is_synced_to_tb: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "device_id": str(self.device_id),
            "farm_id": str(self.farm_id),
            "recorded_at": self.recorded_at.isoformat(),
            "temperature": self.temperature,
            "humidity": self.humidity,
            "soil_moisture": self.soil_moisture,
            "ph": self.ph,
            "ec": self.ec,
            "npk_n": self.npk_n,
            "npk_p": self.npk_p,
            "npk_k": self.npk_k,
            "light": self.light,
            "is_synced_to_tb": self.is_synced_to_tb,
        }