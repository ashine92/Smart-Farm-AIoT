"""
Pydantic schemas for Notification and Multi-Channel Delivery.
"""

import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

from app.models.enums import AlarmSeverity, NotificationChannel, NotificationDeliveryStatus


class NotificationDeliveryOut(BaseModel):
    id: uuid.UUID
    channel: NotificationChannel
    status: NotificationDeliveryStatus
    recipient_email: Optional[str] = None
    provider_message_id: Optional[str] = None
    attempt_count: int
    last_attempt_at: Optional[datetime] = None
    delivered_at: Optional[datetime] = None
    error_code: Optional[str] = None

    class Config:
        from_attributes = True


class NotificationOut(BaseModel):
    id: uuid.UUID
    event_id: str
    event_type: str
    severity: AlarmSeverity
    farm_id: uuid.UUID
    zone_id: Optional[str] = None
    recipient_id: Optional[uuid.UUID] = None
    title: str
    message: str
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: datetime
    read_at: Optional[datetime] = None
    deliveries: List[NotificationDeliveryOut] = Field(default_factory=list)

    class Config:
        from_attributes = True


class NotificationDispatchIn(BaseModel):
    farm_id: uuid.UUID
    event_id: Optional[str] = None
    event_type: str = "MANUAL_ALERT"
    severity: AlarmSeverity = AlarmSeverity.WARNING
    title: str
    message: str
    zone_id: Optional[str] = None
    recipient_id: Optional[uuid.UUID] = None
    metadata_json: Optional[Dict[str, Any]] = None
    channels: Optional[List[NotificationChannel]] = None


class UnreadCountOut(BaseModel):
    farm_id: uuid.UUID
    unread_count: int
