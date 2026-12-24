"""
Traceability (Batches) API endpoints (WS-06).
Provides batch lifecycle management, timeline tracking, dynamic QR code generation,
and public consumer traceability verification complying with TCVN 12850:2019.
"""

import io
import uuid
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from pydantic import BaseModel, Field
import qrcode

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import has_permission
from app.models.user import User
from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.batch import FarmBatch, BatchTimelineEvent
from app.schemas.batch import (
    FarmBatchCreate,
    FarmBatchUpdate,
    FarmBatchOut,
    TimelineEventCreate,
    TimelineEventOut,
    PublicTraceabilityOut,
)
from app.services.traceability_publication import public_url, publish, read_public

router = APIRouter(prefix="/batches", tags=["traceability"])


class BatchPublicationRequest(BaseModel):
    enabled: bool
    c3_record_ids: List[uuid.UUID] = Field(default_factory=list, max_length=100)
    simulated: bool = False


@router.post("/{batch_id}/publication")
async def set_batch_publication(
    batch_id: uuid.UUID,
    body: BatchPublicationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Publish a batch backed by confirmed C.3 records, or revoke its publication."""
    if not has_permission(current_user.role, "farm_log.create"):
        raise HTTPException(403, "Không có quyền công khai hồ sơ.")
    batch = await db.get(FarmBatch, batch_id)
    if not batch:
        raise HTTPException(404, "Không tìm thấy lô.")
    await require_farm_access(batch.farm_id, current_user, db)
    farm = await db.get(Farm, batch.farm_id)
    if not farm:
        raise HTTPException(409, "Thiếu trang trại nguồn.")
    await publish(db, batch, farm, current_user.id, body.c3_record_ids, body.enabled, body.simulated)
    return {
        "status": "PUBLISHED" if body.enabled else "REVOKED",
        "url": public_url(batch.batch_code) if body.enabled else None,
    }


@router.get("/", response_model=List[FarmBatchOut])
async def list_batches(
    farm_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """List batches by farm with tenant authorization."""
    await require_farm_access(farm_id, current_user, db)
    result = await db.execute(
        select(FarmBatch)
        .options(selectinload(FarmBatch.timeline_events))
        .filter(FarmBatch.farm_id == farm_id)
        .order_by(FarmBatch.created_at.desc())
    )
    return result.scalars().all()


@router.post("/", response_model=FarmBatchOut, status_code=status.HTTP_201_CREATED)
async def create_batch(
    *,
    db: AsyncSession = Depends(get_db),
    batch_in: FarmBatchCreate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Create new farm batch with date validation and uniqueness guarantee."""
    if current_user.role == UserRole.AGRICULTURAL_EXPERT:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AGRICULTURAL_EXPERT cannot modify batches",
        )
    await require_farm_access(batch_in.farm_id, current_user, db)

    # Check if batch code already exists
    result = await db.execute(select(FarmBatch).filter(FarmBatch.batch_code == batch_in.batch_code))
    if result.scalars().first():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mã lô '{batch_in.batch_code}' đã tồn tại trong hệ thống. Vui lòng sử dụng mã định danh duy nhất.",
        )

    db_obj = FarmBatch(**batch_in.model_dump())
    db.add(db_obj)
    await db.commit()

    stmt = select(FarmBatch).options(selectinload(FarmBatch.timeline_events)).filter(FarmBatch.id == db_obj.id)
    result = await db.execute(stmt)
    return result.scalars().first()


@router.get("/{batch_code}", response_model=FarmBatchOut)
async def get_batch_by_code(
    batch_code: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Get a batch by code (authenticated or public scan)."""
    result = await db.execute(
        select(FarmBatch)
        .options(selectinload(FarmBatch.timeline_events))
        .filter(FarmBatch.batch_code == batch_code)
    )
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")
    await require_farm_access(batch.farm_id, current_user, db)
    return batch


@router.get("/{batch_code}/qr")
async def generate_batch_qr(
    batch_code: str,
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Generates dynamic PNG QR code encoding the public traceability URL."""
    result = await db.execute(select(FarmBatch).filter(FarmBatch.batch_code == batch_code))
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    await read_public(db, batch)
    verification_url = public_url(batch_code)

    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=3,
    )
    qr.add_data(verification_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#166534", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    png_bytes = buf.getvalue()

    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="qr_{batch_code}.png"',
            "Cache-Control": "public, max-age=86400",
        },
    )


@router.get("/{batch_code}/public", response_model=PublicTraceabilityOut)
async def get_public_traceability(
    batch_code: str,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Public consumer traceability portal verification endpoint.
    Exposes transparent farm provenance, harvest dates, and timeline without sensitive operational data.
    """
    result = await db.execute(
        select(FarmBatch)
        .options(selectinload(FarmBatch.timeline_events))
        .filter(FarmBatch.batch_code == batch_code)
    )
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Không tìm thấy mã lô truy xuất nguồn gốc")

    return await read_public(db, batch)


@router.post("/{batch_id}/timeline", response_model=TimelineEventOut, status_code=status.HTTP_201_CREATED)
async def add_timeline_event(
    *,
    db: AsyncSession = Depends(get_db),
    batch_id: uuid.UUID,
    event_in: TimelineEventCreate,
    current_user: User = Depends(get_current_user),
) -> Any:
    """Add a new timeline event to a batch."""
    if current_user.role == UserRole.AGRICULTURAL_EXPERT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AGRICULTURAL_EXPERT cannot modify batches")

    result = await db.execute(select(FarmBatch).filter(FarmBatch.id == batch_id))
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    await require_farm_access(batch.farm_id, current_user, db)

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
    current_user: User = Depends(get_current_user),
) -> Any:
    """Update batch status or info."""
    if current_user.role == UserRole.AGRICULTURAL_EXPERT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AGRICULTURAL_EXPERT cannot modify batches")

    result = await db.execute(
        select(FarmBatch)
        .options(selectinload(FarmBatch.timeline_events))
        .filter(FarmBatch.id == batch_id)
    )
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    await require_farm_access(batch.farm_id, current_user, db)

    update_data = batch_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(batch, field, value)

    await db.commit()

    stmt = select(FarmBatch).options(selectinload(FarmBatch.timeline_events)).filter(FarmBatch.id == batch.id)
    result = await db.execute(stmt)
    return result.scalars().first()


@router.delete("/{batch_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_batch(
    *,
    db: AsyncSession = Depends(get_db),
    batch_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a batch."""
    if current_user.role == UserRole.AGRICULTURAL_EXPERT:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AGRICULTURAL_EXPERT cannot modify batches")

    result = await db.execute(select(FarmBatch).filter(FarmBatch.id == batch_id))
    batch = result.scalars().first()
    if not batch:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Batch not found")

    await require_farm_access(batch.farm_id, current_user, db)

    await db.delete(batch)
    await db.commit()
