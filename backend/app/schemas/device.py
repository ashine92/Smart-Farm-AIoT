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
    modbus_slave_id: Optional[int] = Field(None, ge=1, le=247)
    metadata_: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")


class DeviceCreate(DeviceBase):
    """Schema for registering a new device."""

    farm_id: Optional[UUID] = None
    status: DeviceStatus = DeviceStatus.OFFLINE
    is_active: bool = False


class ThingsBoardDeviceLookup(BaseModel):
    """Credentials used to resolve a ThingsBoard device."""

    device_id: str = Field(..., min_length=1, max_length=255)
    access_token: Optional[str] = Field(default=None)


class ThingsBoardDeviceResponse(BaseModel):
    """ThingsBoard device identity and activity state."""

    device_id: str
    name: Optional[str] = None
    name_from_tb: bool = False
    online: bool = False
    is_sending_data: bool = False
    last_seen: Optional[datetime] = None


class PumpControlRequest(BaseModel):
    """Requested pump state sent to the edge device through ThingsBoard RPC."""

    enabled: bool
    device_id: Optional[str] = None
    tb_device_id: Optional[str] = None
    action_id: Optional[str] = None
    session_id: Optional[str] = Field(None,max_length=100)
    soil_moisture_pct: Optional[float] = None
    manual_override: Optional[bool] = False
    channel_id: Optional[str] = None
    duration_minutes: Optional[float] = Field(None, ge=1/60, le=60)


class PumpControlResponse(BaseModel):
    """
    Lifecycle response for a pump command.
    Differentiates between requested (command issued), acknowledged (ThingsBoard/gateway accepted),
    and observed (telemetry confirmed hardware state change).
    """

    enabled: bool
    cycle: Optional[Dict[str, Any]] = None
    session_id: Optional[str] = None
    confirmation_details: Optional[dict] = None
    status: str = "executed"  # "pending_confirmation" | "acknowledged" | "executed" | "observed"
    execution_state: str = "acknowledged"  # "requested" | "acknowledged" | "observed" | "pending_confirmation"
    requested: bool = True
    acknowledged: bool = True
    observed: Optional[bool] = None
    action_id: Optional[str] = None
    device_id: Optional[str] = None
    tb_device_id: Optional[str] = None
    soil_moisture_pct: Optional[float] = None
    manual_override: Optional[bool] = False
    command_seq: Optional[int] = None
    acknowledged_at: Optional[str] = None
    message: Optional[str] = None


class PumpDeclineRequest(BaseModel):
    """Decline the current user's session-bound pump confirmation."""

    model_config = ConfigDict(extra="forbid")
    action_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1, max_length=100)


class DeviceUpdate(BaseModel):
    """Schema for partial device updates."""

    name: Optional[str] = Field(None, min_length=1, max_length=100)
    device_type: Optional[DeviceType] = None
    modbus_slave_id: Optional[int] = Field(None, ge=1, le=247)
    status: Optional[DeviceStatus] = None
    is_active: Optional[bool] = None
    farm_id: Optional[UUID] = None
    metadata_: Optional[Dict[str, Any]] = Field(None, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")


class DeviceResponse(BaseModel):
    """Schema for device response."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    farm_id: UUID
    name: str
    device_type: str
    modbus_slave_id: Optional[int] = None
    status: str
    is_active: bool = False
    last_seen: Optional[datetime] = None
    metadata_: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")
    created_at: datetime
    updated_at: datetime
