"""
Device API routes.
"""

from datetime import datetime, timezone
from typing import Any, List
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User, UserRole
from app.models.enums import DeviceStatus
from app.models.farm import Farm
from app.models.device import Device
from app.schemas.common import ApiResponse
from app.core.config import get_settings
from app.core.tb_auth import get_tb_token
from app.schemas.device import (
    DeviceCreate,
    DeviceResponse,
    PumpControlRequest,
    PumpControlResponse,
    DeviceUpdate,
    ThingsBoardDeviceLookup,
    ThingsBoardDeviceResponse,
)
from app.repositories.device_repository import DeviceRepository

router = APIRouter(prefix="/devices", tags=["Devices"])


@router.post("/pump", response_model=ApiResponse[PumpControlResponse])
async def control_pump(
    command: PumpControlRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[PumpControlResponse]:
    """
    Safely execute pump command through centralized DeviceCommandService.
    Enforces RBAC authorization (device.control), farm scope, 2-step confirmation,
    and agronomic safety interlocks.
    """
    from app.services.device_command_service import DeviceCommandService

    service = DeviceCommandService(db)
    result = await service.execute_pump_command(command, current_user)
    return ApiResponse(data=result, message=result.message or "Lệnh điều khiển máy bơm đã được xử lý.")


@router.post("/thingsboard/lookup", response_model=ApiResponse[ThingsBoardDeviceResponse])
async def lookup_thingsboard_device(
    lookup: ThingsBoardDeviceLookup,
    current_user: User = Depends(get_current_user),
) -> ApiResponse[ThingsBoardDeviceResponse]:
    """Resolve a ThingsBoard name and infer activity from recent telemetry."""
    del current_user
    settings = get_settings()

    resolved_name = lookup.device_id
    online = False
    latest_timestamp = 0

    tb_token = await get_tb_token()
    if tb_token:
        headers = {"X-Authorization": f"Bearer {tb_token}"}
        device_url = f"{settings.thingsboard_url.rstrip('/')}/api/device/{lookup.device_id}"
        telemetry_url = (
            f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
            f"{lookup.device_id}/values/timeseries"
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                # 1. Fetch device metadata from ThingsBoard
                device_response = await client.get(device_url, headers=headers)
                if device_response.status_code == 200:
                    data = device_response.json()
                    resolved_name = data.get("name") or data.get("label") or lookup.device_id

                # 2. Fetch latest telemetry from ThingsBoard to determine online/offline status
                telemetry_response = await client.get(
                    telemetry_url,
                    headers=headers,
                    params={"keys": "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,battery,pump"}
                )
                if telemetry_response.status_code == 200:
                    telemetry: dict[str, Any] = telemetry_response.json()
                    timestamps = [
                        int(point.get("ts", 0))
                        for points in telemetry.values()
                        if isinstance(points, list)
                        for point in points
                        if point.get("ts")
                    ]
                    latest_timestamp = max(timestamps, default=0)
                    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                    # Mark online if telemetry was sent in the last 10 minutes
                    online = latest_timestamp > 0 and (now_ms - latest_timestamp <= 6 * 60 * 1000)
            except Exception:
                pass

    return ApiResponse(data=ThingsBoardDeviceResponse(
        device_id=lookup.device_id,
        name=resolved_name,
        online=online,
        last_seen=datetime.fromtimestamp(latest_timestamp / 1000, tz=timezone.utc) if latest_timestamp else None,
    ))


@router.post("/", response_model=ApiResponse[DeviceResponse], status_code=status.HTTP_201_CREATED)
async def create_device(
    device_in: DeviceCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.manage")),
) -> ApiResponse[DeviceResponse]:
    """Create new device."""
    repo = DeviceRepository(db)
    farm_id = device_in.farm_id or current_user.farm_id
    if not farm_id:
        existing_farm = (await db.execute(select(Farm).order_by(Farm.created_at.asc()).limit(1))).scalars().first()
        if existing_farm:
            farm_id = existing_farm.id
            current_user.farm_id = farm_id
        else:
            farm = Farm(
                name=f"Farm của {current_user.username}",
                location="Chưa cập nhật",
            )
            db.add(farm)
            await db.flush()
            current_user.farm_id = farm.id
            farm_id = farm.id

    await require_farm_access(farm_id, current_user, db)
    payload = device_in.model_dump(exclude={"farm_id"})
    device = await repo.create(Device(farm_id=farm_id, **payload))
    await db.commit()
    await db.refresh(device)
    return ApiResponse(data=device)


@router.get("/", response_model=ApiResponse[List[DeviceResponse]])
async def list_devices(
    farm_id: UUID | None = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.view")),
) -> ApiResponse[List[DeviceResponse]]:
    """List devices by farm."""
    target_farm_id = farm_id or current_user.farm_id
    if not target_farm_id:
        return ApiResponse(data=[])
    await require_farm_access(target_farm_id, current_user, db)
    repo = DeviceRepository(db)
    devices = await repo.get_by_farm(target_farm_id, offset=skip, limit=limit)
    if not devices and current_user.role in [UserRole.ADMIN, UserRole.FARM_MANAGER]:
        devices = await repo.list(offset=skip, limit=limit)
    
    # Đồng bộ trạng thái online/offline theo chuẩn 6 phút (360s) giống Dashboard
    from datetime import timedelta
    from app.models.telemetry import Telemetry
    from sqlalchemy import func
    
    now = datetime.now(timezone.utc)
    six_mins_ago = now - timedelta(minutes=6)
    
    # Lấy bản ghi telemetry mới nhất cho từng thiết bị
    for d in devices:
        stmt = (
            select(func.max(Telemetry.recorded_at))
            .where(Telemetry.device_id == d.id)
        )
        res = await db.execute(stmt)
        latest_rec = res.scalar()
        
        # Nếu có telemetry trong vòng 6 phút gần đây -> ONLINE, ngược lại OFFLINE
        is_online = latest_rec is not None and (latest_rec >= six_mins_ago)
        d.status = DeviceStatus.ONLINE if is_online else DeviceStatus.OFFLINE
        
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
