"""Long-lived hourly and daily telemetry aggregates."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, Index, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class TelemetryAggregate(Base):
    __tablename__ = "telemetry_agg"
    __table_args__ = (
        UniqueConstraint("device_id", "granularity", "period_start", name="uq_telemetry_agg_period"),
        Index("ix_telemetry_agg_farm_period", "farm_id", "period_start"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    farm_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    granularity: Mapped[str] = mapped_column(String(10), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    temperature_avg: Mapped[float | None] = mapped_column(Float)
    temperature_min: Mapped[float | None] = mapped_column(Float)
    temperature_max: Mapped[float | None] = mapped_column(Float)
    humidity_avg: Mapped[float | None] = mapped_column(Float)
    humidity_min: Mapped[float | None] = mapped_column(Float)
    humidity_max: Mapped[float | None] = mapped_column(Float)
    soil_moisture_avg: Mapped[float | None] = mapped_column(Float)
    soil_moisture_min: Mapped[float | None] = mapped_column(Float)
    soil_moisture_max: Mapped[float | None] = mapped_column(Float)
    ph_avg: Mapped[float | None] = mapped_column(Float)
    ph_min: Mapped[float | None] = mapped_column(Float)
    ph_max: Mapped[float | None] = mapped_column(Float)
    ec_avg: Mapped[float | None] = mapped_column(Float)
    ec_min: Mapped[float | None] = mapped_column(Float)
    ec_max: Mapped[float | None] = mapped_column(Float)
    npk_n_avg: Mapped[float | None] = mapped_column(Float)
    npk_n_min: Mapped[float | None] = mapped_column(Float)
    npk_n_max: Mapped[float | None] = mapped_column(Float)
    npk_p_avg: Mapped[float | None] = mapped_column(Float)
    npk_p_min: Mapped[float | None] = mapped_column(Float)
    npk_p_max: Mapped[float | None] = mapped_column(Float)
    npk_k_avg: Mapped[float | None] = mapped_column(Float)
    npk_k_min: Mapped[float | None] = mapped_column(Float)
    npk_k_max: Mapped[float | None] = mapped_column(Float)
    light_avg: Mapped[float | None] = mapped_column(Float)
    light_min: Mapped[float | None] = mapped_column(Float)
    light_max: Mapped[float | None] = mapped_column(Float)