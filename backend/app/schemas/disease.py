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


class DiseaseClassificationRequest(BaseModel):
    """Schema for direct disease classification requests."""

    image_url: Optional[str] = Field(None, description="Image URL or Base64 Data URI")
    image_data: Optional[str] = Field(None, description="Base64 encoded image content")
    farm_id: Optional[UUID] = Field(None, description="Optional farm ID for contextualization & logging")
    zone_id: Optional[str] = Field(None, description="Optional block/zone ID")
    crop_type: Optional[str] = Field("Ananas comosus cv. MD2", description="Crop variety")


class DiseaseClassificationResponse(BaseModel):
    """Schema for Edge Impulse pineapple disease classification output."""

    status: str
    crop: str
    farm_id: Optional[str] = None
    zone_id: Optional[str] = None
    filename: str
    predicted_class: str
    predicted_class_vietnamese: str
    confidence: float
    scores: Dict[str, float]
    is_uncertain: bool
    uncertainty_reason: Optional[str] = None
    warnings: list[str] = []
    timing: Dict[str, Any] = {}
    model_info: Dict[str, Any] = {}
    disclaimer: str

