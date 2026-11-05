"""
Telemetry schemas for request / response validation.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TelemetryCreate(BaseModel):
    """Schema for ingesting a telemetry reading."""

    device_id: UUID
    farm_id: UUID
    temperature: Optional[float] = Field(None, ge=-40, le=80)
    humidity: Optional[float] = Field(None, ge=0, le=100)
    soil_moisture: Optional[float] = Field(None, ge=0, le=100)
    soil_temperature: Optional[float] = Field(None, ge=-20, le=70)
    ph: Optional[float] = Field(None, ge=0, le=14)
    ec: Optional[float] = Field(None, ge=0, le=20)
    npk_n: Optional[float] = Field(None, ge=0)
    npk_p: Optional[float] = Field(None, ge=0)
    npk_k: Optional[float] = Field(None, ge=0)
    light: Optional[float] = Field(None, ge=0)
    recorded_at: Optional[datetime] = None


class TelemetryResponse(BaseModel):
    """Schema for telemetry response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    device_id: UUID
    farm_id: UUID
    temperature: Optional[float] = None
    humidity: Optional[float] = None
    soil_moisture: Optional[float] = None
    soil_temperature: Optional[float] = None
    ph: Optional[float] = None
    ec: Optional[float] = None
    npk_n: Optional[float] = None
    npk_p: Optional[float] = None
    npk_k: Optional[float] = None
    light: Optional[float] = None
    recorded_at: datetime
    is_synced_to_tb: bool
    created_at: datetime
