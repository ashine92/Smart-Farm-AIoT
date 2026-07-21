"""
Traceability (Batches) API endpoints.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.models.batch import FarmBatch, BatchTimelineEvent
from app.schemas.batch import FarmBatchCreate, FarmBatchUpdate, FarmBatchOut, TimelineEventCreate, TimelineEventOut

router = APIRouter(prefix="/batches", tags=["traceability"])


@router.post("/", response_model=FarmBatchOut, status_code=status.HTTP_201_CREATED)
async def create_batch(
    *,
    db: AsyncSession = Depends(get_db),
    batch_in: FarmBatchCreate,
    current_user: User = Depends(get_current_user)
) -> Any:
    """Create new farm batch."""
    # Check if batch code already exists
    result = await db.execute(select(FarmBatch).filter(FarmBatch.batch_code == batch_in.batch_code))
    if result.scalars().first():
        raise HTTPException(
            status_code=400,
            detail="The batch code already exists in the system.",
        )

    db_obj = FarmBatch(**batch_in.model_dump())
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


@router.get("/{batch_code}", response_model=FarmBatchOut)
async def get_batch_by_code(
    batch_code: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Get a batch by code. This can be public for QR code scans."""
    result = await db.execute(
        select(FarmBatch)
        .options(selectinload(FarmBatch.timeline_events))
        .filter(FarmBatch.batch_code == batch_code)
    )
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")
    return batch


@router.post("/{batch_id}/timeline", response_model=TimelineEventOut, status_code=status.HTTP_201_CREATED)
async def add_timeline_event(
    *,
    db: AsyncSession = Depends(get_db),
    batch_id: uuid.UUID,
    event_in: TimelineEventCreate,
    current_user: User = Depends(get_current_user)
) -> Any:
    """Add a new timeline event to a batch."""
    result = await db.execute(select(FarmBatch).filter(FarmBatch.id == batch_id))
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    db_obj = BatchTimelineEvent(**event_in.model_dump(), batch_id=batch_id)
    db.add(db_obj)
    await db.commit()
    await db.refresh(db_obj)
    return db_obj


@router.put("/{batch_id}", response_model=FarmBatchOut)
async def update_batch(
    *,
    db: AsyncSession = Depends(get_db),
    batch_id: uuid.UUID,
    batch_in: FarmBatchUpdate,
    current_user: User = Depends(get_current_user)
) -> Any:
    """Update batch status or info."""
    result = await db.execute(
        select(FarmBatch)
        .options(selectinload(FarmBatch.timeline_events))
        .filter(FarmBatch.id == batch_id)
    )
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    update_data = batch_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(batch, field, value)

    await db.commit()
    await db.refresh(batch)
    return batch
