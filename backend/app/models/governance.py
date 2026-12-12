"""Append-only governance events, separate from public farming data."""
from sqlalchemy import String,JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped,mapped_column
from app.models.base import BaseModel

class GovernanceEvent(BaseModel):
    __tablename__='governance_events'
    entity_type:Mapped[str]=mapped_column(String(40),index=True)
    entity_id:Mapped[str]=mapped_column(String(100),index=True)
    action:Mapped[str]=mapped_column(String(40))
    actor_id:Mapped[str]=mapped_column(String(100))
    farm_id:Mapped[str|None]=mapped_column(String(100),nullable=True,index=True)
    payload:Mapped[dict]=mapped_column(JSON().with_variant(JSONB,'postgresql'),default=dict)
