"""
Schemas for Traceability (Batches)
"""

from typing import List, Optional
from datetime import datetime
import uuid
from pydantic import BaseModel, Field


# --- Timeline Event Schemas ---

class TimelineEventBase(BaseModel):
    step_name: str = Field(..., max_length=100, examples=["Gieo hạt"])
    description: Optional[str] = Field(None, examples=["Gieo hạt giống xà lách chịu nhiệt Lolo Bionda."])
    event_date: datetime
    is_completed: bool = True
    icon_type: Optional[str] = Field(None, max_length=50, examples=["Sprout"])


class TimelineEventCreate(TimelineEventBase):
    pass


class TimelineEventUpdate(BaseModel):
    step_name: Optional[str] = Field(None, max_length=100)
    description: Optional[str] = None
    event_date: Optional[datetime] = None
    is_completed: Optional[bool] = None
    icon_type: Optional[str] = Field(None, max_length=50)


class TimelineEventOut(TimelineEventBase):
    id: uuid.UUID
    batch_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# --- Batch Schemas ---

class FarmBatchBase(BaseModel):
    batch_code: str = Field(..., max_length=50, examples=["L01"])
    name: str = Field(..., max_length=255, examples=["Xà Lách Thủy Canh"])
    farm_id: uuid.UUID
    status: str = Field("PLANNING", max_length=50)
    seed_date: Optional[datetime] = None
    harvest_date: Optional[datetime] = None


class FarmBatchCreate(FarmBatchBase):
    pass


class FarmBatchUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    status: Optional[str] = Field(None, max_length=50)
    seed_date: Optional[datetime] = None
    harvest_date: Optional[datetime] = None


class FarmBatchOut(FarmBatchBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    timeline_events: List[TimelineEventOut] = []

    class Config:
        from_attributes = True
