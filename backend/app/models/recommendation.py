"""
Recommendation model – AI-generated or rule-based action suggestions.
"""

import uuid

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel
from app.models.enums import (
    RecommendationCategory,
    RecommendationPriority,
    RecommendationSource,
    RecommendationStatus,
)


class Recommendation(BaseModel):
    """An actionable recommendation for farm operators."""

    __tablename__ = "recommendations"

    farm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("farms.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category: Mapped[RecommendationCategory] = mapped_column(
        String(30), nullable=False, index=True,
    )
    title: Mapped[str] = mapped_column(
        String(255), nullable=False,
    )
    content: Mapped[str] = mapped_column(
        Text, nullable=False,
        comment="Full recommendation text, may include Markdown",
    )
    source: Mapped[RecommendationSource] = mapped_column(
        String(20), default=RecommendationSource.AI_AGENT, nullable=False,
    )
    priority: Mapped[RecommendationPriority] = mapped_column(
        String(10), default=RecommendationPriority.MEDIUM, nullable=False,
    )
    status: Mapped[RecommendationStatus] = mapped_column(
        String(20), default=RecommendationStatus.PENDING, nullable=False,
    )

    # ── Relationships ────────────────────────────────────────────────────
    farm = relationship("Farm", back_populates="recommendations")
