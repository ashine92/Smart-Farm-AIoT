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


class FarmLocationUpdate(BaseModel):
    """Schema for updating farm geographic coordinates and location."""

    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in decimal degrees [-90, 90]")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in decimal degrees [-180, 180]")
    location_name: Optional[str] = Field(None, max_length=255, description="Human readable location name or address")
    entity_type: Optional[str] = Field("farm", description="Entity type: 'farm'")
    entity_id: Optional[UUID] = Field(None, description="Entity UUID if updating specific entity")


class FarmLocationResponse(BaseModel):
    """Schema for farm location info."""

    farm_id: UUID
    name: str
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location: str
    is_configured: bool = False
    updated_at: Optional[datetime] = None
