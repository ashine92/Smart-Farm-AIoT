"""
Schemas for Traceability (Batches) & Public Consumer Verification (WS-06).
Complies with TCVN 12850:2019 and Circular 02/2024/TT-BKHCN on traceability standards.
"""

from typing import List, Optional, Dict, Any
from datetime import datetime,date
import uuid
from pydantic import BaseModel, Field, model_validator


# --- Timeline Event Schemas ---

class TimelineEventBase(BaseModel):
    step_name: str = Field(..., max_length=100, examples=["Trồng chồi"])
    description: Optional[str] = Field(None, examples=["Trồng chồi giống dứa MD2 chuẩn GlobalGAP."])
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
    name: str = Field(..., max_length=255, examples=["Dứa MD2 Vụ Mùa"])
    farm_id: uuid.UUID
    status: str = Field("PLANNING", max_length=50)
    seed_date: Optional[datetime] = None
    harvest_date: Optional[datetime] = None


class FarmBatchCreate(FarmBatchBase):
    @model_validator(mode="after")
    def validate_dates(self):
        if self.seed_date and self.harvest_date and self.seed_date > self.harvest_date:
            raise ValueError("Ngày xuống giống (seed_date) phải trước hoặc cùng ngày thu hoạch (harvest_date)")
        return self


class FarmBatchUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    status: Optional[str] = Field(None, max_length=50)
    seed_date: Optional[datetime] = None
    harvest_date: Optional[datetime] = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.seed_date and self.harvest_date and self.seed_date > self.harvest_date:
            raise ValueError("Ngày xuống giống (seed_date) phải trước hoặc cùng ngày thu hoạch (harvest_date)")
        return self


class FarmBatchOut(FarmBatchBase):
    id: uuid.UUID
    created_at: datetime
    updated_at: datetime
    timeline_events: List[TimelineEventOut] = []

    class Config:
        from_attributes = True


# --- Public Consumer Verification Schema ---

class PublicTimelineEvent(BaseModel):
    id:uuid.UUID
    step_name:str
    event_date:date
    is_completed:bool=True
    icon_type:Optional[str]=None

class PublicTraceabilityOut(BaseModel):
    """Explicitly published consumer data; no automatic legal certification."""
    batch_code: str
    product_name: str
    variety: Optional[str] = None
    producer_name: str
    farm_location: str
    cultivation_area_m2: Optional[float] = None
    status: str
    seed_date: Optional[datetime] = None
    harvest_date: Optional[datetime] = None
    certifications: List[str] = []
    packaging_facility: Optional[str] = None
    verification_url: str
    provenance_seal: str
    simulated: bool = False
    published_at: Optional[str] = None
    disclaimer: str = 'Không phải chứng nhận hoặc kết luận tuân thủ pháp lý.'
    timeline: List[PublicTimelineEvent] = []
