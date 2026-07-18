"""
Alarm schemas for request / response validation.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import AlarmSeverity, AlarmStatus


class AlarmCreate(BaseModel):
    """Schema for creating a new alarm."""

    farm_id: UUID
    device_id: Optional[UUID] = None
    alarm_type: str = Field(..., min_length=1, max_length=100)
    severity: AlarmSeverity = AlarmSeverity.WARNING
    message: str = Field(..., min_length=1)
    triggered_at: Optional[datetime] = None


class AlarmUpdate(BaseModel):
    """Schema for acknowledging or resolving an alarm."""

    status: Optional[AlarmStatus] = None
    acknowledged_by: Optional[UUID] = None


class AlarmResponse(BaseModel):
    """Schema for alarm response."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    farm_id: UUID
    device_id: Optional[UUID] = None
    alarm_type: str
    severity: str
    status: str
    message: str
    triggered_at: datetime
    acknowledged_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    acknowledged_by: Optional[UUID] = None
    created_at: datetime
    updated_at: datetime
