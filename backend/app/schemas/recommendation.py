"""
Recommendation schemas for request / response validation.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    RecommendationCategory,
    RecommendationPriority,
    RecommendationSource,
    RecommendationStatus,
)


class RecommendationCreate(BaseModel):
    """Schema for creating a new recommendation."""

    farm_id: UUID
    category: RecommendationCategory
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    source: RecommendationSource = RecommendationSource.AI_AGENT
    priority: RecommendationPriority = RecommendationPriority.MEDIUM


class RecommendationUpdate(BaseModel):
    """Schema for updating recommendation status."""

    status: RecommendationStatus


class RecommendationResponse(BaseModel):
    """Schema for recommendation response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: UUID
    category: str
    title: str
    content: str
    source: str
    priority: str
    status: str
    created_at: datetime
    updated_at: datetime
