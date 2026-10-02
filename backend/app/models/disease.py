"""
Disease detection model – YOLO inference results from edge cameras.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, func, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class DiseaseDetection(BaseModel):
    """A single disease detection event produced by the YOLO pipeline."""

    __tablename__ = "disease_detections"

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
        comment="Camera device that captured the image",
    )
    image_path: Mapped[str] = mapped_column(
        String(512), nullable=False,
        comment="Relative path to the captured frame on the edge / object storage",
    )
    disease_class: Mapped[str] = mapped_column(
        String(100), nullable=False, index=True,
        comment="Predicted disease label (e.g. downy_mildew, healthy)",
    )
    confidence: Mapped[float] = mapped_column(
        Float, nullable=False,
        comment="Model confidence score [0-1]",
    )
    bbox: Mapped[dict] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"), nullable=True,
        comment="Bounding box {x1, y1, x2, y2}",
    )
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="disease_detections")
    device = relationship("Device", back_populates="disease_detections")
