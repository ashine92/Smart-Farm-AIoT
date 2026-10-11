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

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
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
    current_user: User = Depends(get_current_user),
) -> ApiResponse[PumpControlResponse]:
    """Forward a pump command to the edge device through ThingsBoard RPC."""
    del current_user
    settings = get_settings()
    if not settings.thingsboard_device_id:
        raise HTTPException(status_code=503, detail="Chưa cấu hình ThingsBoard device")

    tb_token = await get_tb_token()
    if not tb_token:
        raise HTTPException(status_code=502, detail="Không thể đăng nhập ThingsBoard")

    url = (
        f"{settings.thingsboard_url.rstrip('/')}/api/plugins/rpc/twoway/"
        f"{settings.thingsboard_device_id}"
    )
    payload = {
        "method": "set_coil",
        "params": {"coil_name": "pump", "value": command.enabled},
        "timeout": 10_000,
    }
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                url,
                json=payload,
                headers={"X-Authorization": f"******"},
            )
            response.raise_for_status()
    except (httpx.HTTPError, OSError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Không thể gửi lệnh máy bơm tới ThingsBoard",
        ) from exc

    result = response.json()
    if isinstance(result, dict) and result.get("status") in {"failed", "error"}:
        raise HTTPException(status_code=502, detail="Thiết bị không thực hiện lệnh máy bơm")
    return ApiResponse(data=PumpControlResponse(enabled=command.enabled))


@router.post("/thingsboard/lookup", response_model=ApiResponse[ThingsBoardDeviceResponse])
async def lookup_thingsboard_device(
    lookup: ThingsBoardDeviceLookup,
    current_user: User = Depends(get_current_user),
) -> ApiResponse[ThingsBoardDeviceResponse]:
    """Resolve a ThingsBoard name and infer activity from recent telemetry."""
    del current_user
    settings = get_settings()
    telemetry_url = f"{settings.thingsboard_url.rstrip('/')}/api/v1/{lookup.access_token}/telemetry"
    device_url = f"{settings.thingsboard_url.rstrip('/')}/api/device/{lookup.device_id}"

    async with httpx.AsyncClient(timeout=10.0) as client:
        telemetry_response = await client.get(telemetry_url)
        if telemetry_response.status_code != 200:
            if telemetry_response.status_code in (401, 403):
                raise HTTPException(status_code=400, detail="ThingsBoard Access Token không hợp lệ hoặc đã hết hạn")
            if telemetry_response.status_code == 404:
                raise HTTPException(status_code=400, detail="ThingsBoard Device ID không tồn tại")
            raise HTTPException(status_code=502, detail="Không thể đọc telemetry từ ThingsBoard")

        tb_token = await get_tb_token()
        if not tb_token:
            raise HTTPException(status_code=502, detail="Không thể đăng nhập ThingsBoard để lấy tên device")

        device_response = await client.get(
            device_url,
            headers={"X-Authorization": f"Bearer {tb_token}"},
        )
        if device_response.status_code != 200:
            raise HTTPException(status_code=502, detail="Không thể lấy thông tin device từ ThingsBoard")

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
    online = latest_timestamp > 0 and now_ms - latest_timestamp <= 5 * 60 * 1000

    return ApiResponse(data=ThingsBoardDeviceResponse(
        device_id=lookup.device_id,
        name=device_response.json().get("name", lookup.device_id),
        online=online,
        last_seen=datetime.fromtimestamp(latest_timestamp / 1000, tz=timezone.utc) if latest_timestamp else None,
    ))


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
    current_user: User = Depends(require_permission("device.manage")),
) -> ApiResponse[DeviceResponse]:
    """Create new device."""
    repo = DeviceRepository(db)
    farm_id = current_user.farm_id
    if not farm_id:
        farm = Farm(
            name=f"Farm của {current_user.username}",
            location="Chưa cập nhật",
        )
        db.add(farm)
        await db.flush()
        current_user.farm_id = farm.id
        farm_id = farm.id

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
    farm_id = current_user.farm_id
    if not farm_id:
        return ApiResponse(data=[])
    check_farm_access(current_user, farm_id)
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
