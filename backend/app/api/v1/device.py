"""
Device API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.models.device import Device
from app.schemas.common import ApiResponse
from app.schemas.device import DeviceCreate, DeviceResponse, DeviceUpdate
from app.repositories.device_repository import DeviceRepository

router = APIRouter(prefix="/devices", tags=["Devices"])





@router.post("/", response_model=ApiResponse[DeviceResponse], status_code=status.HTTP_201_CREATED)
async def create_device(
    device_in: DeviceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.manage")),
) -> ApiResponse[DeviceResponse]:
    """Create new device."""
    await require_farm_access(device_in.farm_id, current_user, db)
    repo = DeviceRepository(db)

    device = await repo.create(Device(**device_in.model_dump()))
    await db.commit()
    await db.refresh(device)
    return ApiResponse(data=device)


@router.get("/", response_model=ApiResponse[List[DeviceResponse]])
async def list_devices(
    farm_id: UUID,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.view")),
) -> ApiResponse[List[DeviceResponse]]:
    """List devices by farm."""
    await require_farm_access(farm_id, current_user, db)
    repo = DeviceRepository(db)
    devices = await repo.get_by_farm(farm_id, offset=skip, limit=limit)
    return ApiResponse(data=devices)


@router.get("/{device_id}", response_model=ApiResponse[DeviceResponse])
async def get_device(
    device_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.view")),
) -> ApiResponse[DeviceResponse]:
    """Get device by ID."""
    repo = DeviceRepository(db)
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    await require_farm_access(device.farm_id, current_user, db)
    return ApiResponse(data=device)


@router.put("/{device_id}", response_model=ApiResponse[DeviceResponse])
async def update_device(
    device_id: UUID,
    device_in: DeviceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.manage")),
) -> ApiResponse[DeviceResponse]:
    """Update device."""
    repo = DeviceRepository(db)
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
        
    await require_farm_access(device.farm_id, current_user, db)
    
    updated = await repo.update(device, device_in.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(updated)
    return ApiResponse(data=updated)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.manage")),
) -> None:
    """Delete device."""
    repo = DeviceRepository(db)
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
        
    await require_farm_access(device.farm_id, current_user, db)
    await repo.delete(device)
    await db.commit()
