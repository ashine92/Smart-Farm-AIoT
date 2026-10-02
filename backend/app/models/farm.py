"""
Farm model – represents a physical farm / greenhouse managed by the system.
"""

from sqlalchemy import Float, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Farm(BaseModel):
    """A farm or greenhouse site."""

    __tablename__ = "farms"

    name: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True,
    )
    location: Mapped[str] = mapped_column(
        String(255), nullable=False,
        comment="Human-readable address or GPS coordinates",
    )
    latitude: Mapped[float] = mapped_column(
        Float, nullable=True,
        comment="GPS latitude for weather API lookups",
    )
    longitude: Mapped[float] = mapped_column(
        Float, nullable=True,
        comment="GPS longitude for weather API lookups",
    )
    area_m2: Mapped[float] = mapped_column(
        Float, nullable=True,
        comment="Total cultivated area in square metres",
    )
    crop_type: Mapped[str] = mapped_column(
        String(50), default="pineapple", nullable=False,
    )
    description: Mapped[str] = mapped_column(
        Text, nullable=True,
    )

    # ── Relationships ────────────────────────────────────────────────────
    users = relationship("User", back_populates="farm", foreign_keys="User.farm_id", lazy="selectin")
    manager_assignments = relationship(
        "UserFarmAssignment",
        back_populates="farm",
        cascade="all, delete-orphan",
        lazy="noload",
    )
    devices = relationship("Device", back_populates="farm", lazy="selectin")
    telemetry_records = relationship(
        "Telemetry", back_populates="farm", lazy="noload",
    )
    disease_detections = relationship(
        "DiseaseDetection", back_populates="farm", lazy="noload",
    )
    alarms = relationship("Alarm", back_populates="farm", lazy="noload")
    recommendations = relationship(
        "Recommendation", back_populates="farm", lazy="noload",
    )
    farm_logs = relationship("FarmLog", back_populates="farm", lazy="noload")
    weather_caches = relationship(
        "WeatherCache", back_populates="farm", lazy="noload",
    )
