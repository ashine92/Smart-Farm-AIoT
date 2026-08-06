"""
Farm schemas for request / response validation.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class FarmBase(BaseModel):
    """Shared farm fields."""

    name: str = Field(..., min_length=1, max_length=100)
    location: str = Field(..., min_length=1, max_length=255)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    area_m2: Optional[float] = Field(None, gt=0)
    crop_type: str = Field(default="pineapple", max_length=50)
    description: Optional[str] = None


class FarmCreate(FarmBase):
    """Schema for creating a new farm."""

    pass


class FarmUpdate(BaseModel):
    """Schema for partial farm updates."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    location: Optional[str] = Field(None, min_length=1, max_length=255)
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    area_m2: Optional[float] = Field(None, gt=0)
    crop_type: Optional[str] = Field(None, max_length=50)
    description: Optional[str] = None


class FarmResponse(FarmBase):
    """Schema for farm response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
