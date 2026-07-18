"""
Disease detection schemas for request / response validation.
"""

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DiseaseDetectionCreate(BaseModel):
    """Schema for recording a new detection event."""

    farm_id: UUID
    device_id: Optional[UUID] = None
    image_path: str = Field(..., min_length=1, max_length=512)
    disease_class: str = Field(..., min_length=1, max_length=100)
    confidence: float = Field(..., ge=0, le=1)
    bbox: Optional[Dict[str, Any]] = None
    detected_at: Optional[datetime] = None


class DiseaseDetectionResponse(BaseModel):
    """Schema for disease detection response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: UUID
    device_id: Optional[UUID] = None
    image_path: str
    disease_class: str
    confidence: float
    bbox: Optional[Dict[str, Any]] = None
    detected_at: datetime
    created_at: datetime
