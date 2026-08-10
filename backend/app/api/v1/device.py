"""
Device API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
from app.models.device import Device
from app.schemas.common import ApiResponse
from app.schemas.device import DeviceCreate, DeviceResponse, DeviceUpdate
from app.repositories.device_repository import DeviceRepository

router = APIRouter(prefix="/devices", tags=["Devices"])


def check_farm_access(user: User, farm_id: UUID):
    if user.role != UserRole.ADMIN and user.farm_id != farm_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions for this farm",
        )


@router.post("/", response_model=ApiResponse[DeviceResponse], status_code=status.HTTP_201_CREATED)
async def create_device(
    device_in: DeviceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[DeviceResponse]:
    """Create new device."""
    check_farm_access(current_user, device_in.farm_id)
    repo = DeviceRepository(db)
    
    # Simple check for thingsboard ID uniqueness
    if device_in.thingsboard_id:
        existing = await db.execute(
            select(Device).where(Device.thingsboard_id == device_in.thingsboard_id)
        )
        if existing.scalar_one_or_none():
            raise HTTPException(status_code=400, detail="ThingsBoard ID already exists")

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
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[DeviceResponse]]:
    """List devices by farm."""
    check_farm_access(current_user, farm_id)
    repo = DeviceRepository(db)
    devices = await repo.get_by_farm(farm_id, offset=skip, limit=limit)
    return ApiResponse(data=devices)


@router.get("/{device_id}", response_model=ApiResponse[DeviceResponse])
async def get_device(
    device_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[DeviceResponse]:
    """Get device by ID."""
    repo = DeviceRepository(db)
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
    
    check_farm_access(current_user, device.farm_id)
    return ApiResponse(data=device)


@router.put("/{device_id}", response_model=ApiResponse[DeviceResponse])
async def update_device(
    device_id: UUID,
    device_in: DeviceUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[DeviceResponse]:
    """Update device."""
    repo = DeviceRepository(db)
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
        
    check_farm_access(current_user, device.farm_id)
    
    updated = await repo.update(device, device_in.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(updated)
    return ApiResponse(data=updated)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_device(
    device_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete device."""
    repo = DeviceRepository(db)
    device = await repo.get_by_id(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
        
    check_farm_access(current_user, device.farm_id)
    await repo.delete(device)
    await db.commit()
