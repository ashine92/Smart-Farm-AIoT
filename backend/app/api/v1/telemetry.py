"""
Telemetry API routes.
"""

from datetime import datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.telemetry import TelemetryResponse, TelemetryCreate
from app.repositories.telemetry_repository import TelemetryRepository
from app.models.telemetry import Telemetry
from app.models.enums import UserRole
from app.services.telemetry_service import get_hardware_history

router = APIRouter(prefix="/telemetry", tags=["Telemetry"])
hardware_router = APIRouter(prefix="/hardware", tags=["Hardware Telemetry"])


@router.post("/", response_model=ApiResponse[TelemetryResponse], status_code=status.HTTP_201_CREATED)
async def create_telemetry(
    telemetry_in: TelemetryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("telemetry.create")),
) -> ApiResponse[TelemetryResponse]:
    """Ingest new telemetry reading from an edge device."""
    await require_farm_access(telemetry_in.farm_id, current_user, db)
    repo = TelemetryRepository(db)
    telemetry_data = telemetry_in.model_dump()
    if not telemetry_data.get("recorded_at"):
        telemetry_data["recorded_at"] = datetime.now(timezone.utc)
        
    telemetry = await repo.create(Telemetry(**telemetry_data))
    await db.commit()
    await db.refresh(telemetry)
    return ApiResponse(data=telemetry)


@router.get("/farm/{farm_id}/latest", response_model=ApiResponse[List[TelemetryResponse]])
async def get_latest_telemetry(
    farm_id: UUID,
    limit: int = 10,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("telemetry.view")),
) -> ApiResponse[List[TelemetryResponse]]:
    """Get the latest telemetry records for a farm."""
    await require_farm_access(farm_id, current_user, db)
    repo = TelemetryRepository(db)
    records = await repo.get_by_farm(farm_id, limit=limit)
    return ApiResponse(data=records)


@router.get("/device/{device_id}", response_model=ApiResponse[List[TelemetryResponse]])
async def get_device_telemetry(
    device_id: UUID,
    hours: int = 24,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("telemetry.view")),
) -> ApiResponse[List[TelemetryResponse]]:
    """Get recent telemetry records for a specific device."""
    from app.repositories.device_repository import DeviceRepository
    
    device_repo = DeviceRepository(db)
    device = await device_repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
        
    await require_farm_access(device.farm_id, current_user, db)
    
    repo = TelemetryRepository(db)
    from datetime import timedelta
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    records = await repo.get_by_device(device_id, since=since)
    return ApiResponse(data=records)


@hardware_router.get("/history")
async def get_hardware_history_api(
    from_: Optional[datetime] = Query(None, alias="from"),
    to_: Optional[datetime] = Query(None, alias="to"),
    limit: int = Query(100, ge=1, le=10000),
    farm_id: Optional[UUID] = Query(None),
    device_id: Optional[UUID] = Query(None),
    tb_device_id: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    from datetime import timedelta
    if to_ is None:
        to_ = datetime.now(timezone.utc)
    elif to_.tzinfo is None:
        to_ = to_.replace(tzinfo=timezone.utc)

    if from_ is None:
        from_ = to_ - timedelta(hours=24)
    elif from_.tzinfo is None:
        from_ = from_.replace(tzinfo=timezone.utc)

    if from_ >= to_:
        from_ = to_ - timedelta(hours=24)
    target_farm_id = farm_id or current_user.farm_id
    if target_farm_id and current_user.role != UserRole.ADMIN:
        await require_farm_access(target_farm_id, current_user, db)

    resolved_tb_id = tb_device_id
    if device_id and not resolved_tb_id:
        from app.repositories.device_repository import DeviceRepository
        repo = DeviceRepository(db)
        dev = await repo.get_by_id(device_id)
        if dev:
            if dev.farm_id and current_user.role != UserRole.ADMIN:
                await require_farm_access(dev.farm_id, current_user, db)
            if isinstance(dev.metadata_, dict):
                resolved_tb_id = dev.metadata_.get("thingsboard_id") or dev.metadata_.get("tb_device_id")

    return ApiResponse(data=await get_hardware_history(
        db, from_, to_, limit, target_farm_id, tb_device_id=resolved_tb_id
    ))
