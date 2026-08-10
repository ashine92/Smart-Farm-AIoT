"""
Farm log schemas for request / response validation.
"""

from datetime import datetime
from typing import Any, Dict, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, AliasChoices

from app.models.enums import FarmActivityType


class FarmLogCreate(BaseModel):
    """Schema for recording a manual farm activity."""

    farm_id: UUID
    activity_type: FarmActivityType
    description: str = Field(..., min_length=1)
    metadata_: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")
    logged_at: Optional[datetime] = None


class FarmLogResponse(BaseModel):
    """Schema for farm log response."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: UUID
    farm_id: UUID
    user_id: Optional[UUID] = None
    activity_type: str
    description: str
    metadata_: Dict[str, Any] = Field(default_factory=dict, validation_alias=AliasChoices("metadata_", "metadata"), serialization_alias="metadata")
    logged_at: datetime
    created_at: datetime
