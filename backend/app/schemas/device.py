"""
Device schemas for request / response validation.
"""

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, AliasChoices

from app.models.enums import DeviceStatus, DeviceType


class DeviceBase(BaseModel):
    """Shared device fields."""

    name: str = Field(..., min_length=1, max_length=100)
    device_type: DeviceType
    thingsboard_id: Optional[str] = None
    modbus_slave_id: Optional[int] = Field(None, ge=1, le=247)
    metadata_: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")


class DeviceCreate(DeviceBase):
    """Schema for registering a new device."""

    farm_id: UUID


class DeviceUpdate(BaseModel):
    """Schema for partial device updates."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    device_type: Optional[DeviceType] = None
    thingsboard_id: Optional[str] = None
    modbus_slave_id: Optional[int] = Field(None, ge=1, le=247)
    status: Optional[DeviceStatus] = None
    metadata_: Optional[Dict[str, Any]] = Field(None, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")


class DeviceResponse(BaseModel):
    """Schema for device response."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    farm_id: UUID
    name: str
    device_type: str
    thingsboard_id: Optional[str] = None
    modbus_slave_id: Optional[int] = None
    status: str
    last_seen: Optional[datetime] = None
    metadata_: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime
