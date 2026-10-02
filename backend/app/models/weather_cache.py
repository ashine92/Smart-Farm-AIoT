"""
Weather cache model – cached responses from OpenWeatherMap API.
"""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String, func, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class WeatherCache(BaseModel):
    """Cached weather data fetched from OpenWeatherMap."""

    __tablename__ = "weather_cache"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    data: Mapped[dict] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), nullable=False,
        comment="Full JSON response from the weather API",
    )
    forecast_date: Mapped[date] = mapped_column(
        Date, nullable=False,
        comment="The date this forecast applies to",
    )
    source: Mapped[str] = mapped_column(
        String(50), default="openweathermap", nullable=False,
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="weather_caches")
