"""
Device API routes.
"""

import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, List, Optional
from uuid import UUID

import asyncio
import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm.attributes import flag_modified

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User, UserRole
from app.models.farm import Farm
from app.models.device import Device
from app.models.telemetry import Telemetry
from app.models.enums import DeviceStatus
from app.schemas.common import ApiResponse
from app.core.config import get_settings
from app.core.tb_auth import get_tb_token
from app.schemas.device import (
    DeviceCreate,
    DeviceResponse,
    DeviceUpdate,
    PumpControlRequest,
    PumpControlResponse,
    PumpDeclineRequest,
    ThingsBoardDeviceLookup,
    ThingsBoardDeviceResponse,
)
from app.repositories.device_repository import DeviceRepository
from app.services.device_command_service import DeviceCommandService

router = APIRouter(prefix="/devices", tags=["Devices"])


@router.post("/pump", response_model=ApiResponse[PumpControlResponse])
async def control_pump(
    command: PumpControlRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[PumpControlResponse]:
    """Control irrigation pump via the zero-trust command pipeline."""
    service = DeviceCommandService(db=db)
    result = await service.execute_pump_command(command, current_user)
    return ApiResponse(data=result)


@router.get("/pump/cycles", response_model=ApiResponse[List[dict]])
async def list_pump_cycles(
    farm_id: UUID,
    device_id: UUID | None = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.view")),
) -> ApiResponse[List[dict]]:
    """Read scheduled pump reversals within the authorized farm/device scope."""
    await require_farm_access(farm_id, current_user, db)
    if device_id is not None:
        device = await DeviceRepository(db).get_by_id(device_id)
        if device is None or device.farm_id != farm_id:
            raise HTTPException(404, "Device not found in this farm")
    from app.services.pump_cycles import pump_cycle_worker
    rows = await asyncio.to_thread(
        lambda: pump_cycle_worker.store.list_scope(farm_id, device_id)
    )
    return ApiResponse(data=rows)


@router.post("/pump/decline", response_model=ApiResponse[dict])
async def decline_pump_command(
    request: PumpDeclineRequest,
    current_user: User = Depends(get_current_user),
) -> ApiResponse[dict]:
    """Cancel a pump proposal without sending an RPC."""
    from app.core.action_confirmation import get_pending_action, decline_pending_action
    pending = get_pending_action(request.action_id)
    if (not pending or pending.tool_name != "device.control"
            or pending.user_id != str(current_user.id)
            or pending.session_id != request.session_id):
        raise HTTPException(403, "Yêu cầu không thuộc người dùng hoặc phiên điều khiển này.")
    declined, message = decline_pending_action(request.action_id, str(current_user.id))
    if not declined:
        raise HTTPException(409, message)
    return ApiResponse(data={"status": "declined", "requested": False,
                             "acknowledged": False, "message": message})


@router.post("/thingsboard/lookup", response_model=ApiResponse[ThingsBoardDeviceResponse])
async def lookup_thingsboard_device(
    lookup: ThingsBoardDeviceLookup,
    current_user: User = Depends(get_current_user),
) -> ApiResponse[ThingsBoardDeviceResponse]:
    """Resolve a ThingsBoard name and infer activity from recent telemetry."""
    del current_user
    settings = get_settings()

    online = False
    last_seen = None
    device_name = None
    name_from_tb = False

    async with httpx.AsyncClient(timeout=10.0) as client:
        # 1. If access token provided, validate via attributes endpoint
        if lookup.access_token:
            attr_url = f"{settings.thingsboard_url.rstrip('/')}/api/v1/{lookup.access_token}/attributes"
            try:
                attr_response = await client.get(attr_url)
                if attr_response.status_code in (401, 403):
                    raise HTTPException(status_code=400, detail="ThingsBoard Access Token không hợp lệ hoặc đã hết hạn")
                if attr_response.status_code == 404:
                    raise HTTPException(status_code=400, detail="Endpoint thiết bị không tồn tại trên ThingsBoard")
            except httpx.HTTPStatusError as e:
                if e.response.status_code in (401, 403):
                    raise HTTPException(status_code=400, detail="ThingsBoard Access Token không hợp lệ hoặc đã hết hạn")
                raise HTTPException(status_code=502, detail=f"Lỗi kiểm tra ThingsBoard: {e}")
            except httpx.RequestError as e:
                raise HTTPException(status_code=502, detail=f"Không thể kết nối đến máy chủ ThingsBoard: {e}")

        # 2. Check Device Metadata & Telemetry via Admin Token
        tb_token = await get_tb_token()
        is_sending_data = False
        if tb_token:
            headers = {"X-Authorization": f"Bearer {tb_token}"}
            # 2a. Fetch device name/label from ThingsBoard
            try:
                device_url = f"{settings.thingsboard_url.rstrip('/')}/api/device/{lookup.device_id}"
                dev_resp = await client.get(device_url, headers=headers)
                if dev_resp.status_code == 200:
                    d_data = dev_resp.json()
                    device_name = d_data.get("name") or d_data.get("label") or lookup.device_id
                    name_from_tb = True
            except Exception:
                pass

            # 2b. Check State and lastActivityTime from ThingsBoard SERVER_SCOPE
            try:
                state_url = (
                    f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                    f"{lookup.device_id}/values/attributes/SERVER_SCOPE"
                )
                state_resp = await client.get(
                    state_url,
                    params={"keys": "active,lastActivityTime"},
                    headers=headers,
                )
                if state_resp.status_code == 200:
                    state_data = state_resp.json()
                    for item in state_data:
                        if item.get("key") == "lastActivityTime":
                            lat = item.get("value")
                            if lat and isinstance(lat, (int, float)) and lat > 0:
                                last_seen = datetime.fromtimestamp(lat / 1000, tz=timezone.utc)
            except Exception:
                pass

            # 2c. Strictly verify whether the device is currently transmitting telemetry data
            try:
                ts_url = (
                    f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                    f"{lookup.device_id}/values/timeseries"
                )
                ts_response = await client.get(
                    ts_url,
                    params={"keys": "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,battery,pump,ec,conductivity,salinity,npk_n,npk_p,npk_k", "limit": 1},
                    headers=headers,
                )
                if ts_response.status_code == 200:
                    ts_data = ts_response.json()
                    latest_ts = 0
                    for points in ts_data.values():
                        if isinstance(points, list) and points:
                            latest_ts = max(latest_ts, int(points[0].get("ts", 0)))
                    if latest_ts > 0:
                        now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                        # Device is actively transmitting if fresh telemetry arrived within 6 minutes
                        is_sending_data = (now_ms - latest_ts) <= 6 * 60 * 1000
                        last_seen = datetime.fromtimestamp(latest_ts / 1000, tz=timezone.utc)
            except Exception:
                pass

        online = bool(is_sending_data)

    return ApiResponse(data=ThingsBoardDeviceResponse(
        device_id=lookup.device_id,
        name=device_name or lookup.device_id,
        name_from_tb=name_from_tb,
        online=online,
        is_sending_data=is_sending_data,
        last_seen=last_seen,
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
    if isinstance(payload.get("metadata_"), dict):
        from app.services.pump_control_mapping import prepare_control_metadata
        try:
            payload["metadata_"] = prepare_control_metadata(payload["metadata_"])
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from None
    is_active = payload.pop("is_active", False)
    device = Device(farm_id=farm_id, **payload)
    device.is_active = is_active
    created = await repo.create(device)
    await db.commit()
    await db.refresh(created)
    return ApiResponse(data=created)


@router.get("/", response_model=ApiResponse[List[DeviceResponse]])
async def list_devices(
    farm_id: UUID | None = None,
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("device.view")),
) -> ApiResponse[List[DeviceResponse]]:
    """List devices by farm (or all devices for ADMIN / FARM_MANAGER)."""
    repo = DeviceRepository(db)
    target_farm_id = farm_id or current_user.farm_id

    if target_farm_id:
        await require_farm_access(target_farm_id, current_user, db)
        devices = await repo.get_by_farm(target_farm_id, offset=skip, limit=limit)
        if not devices and current_user.role in [UserRole.ADMIN, UserRole.FARM_MANAGER]:
            devices = await repo.list(offset=skip, limit=limit)
    elif current_user.role in [UserRole.ADMIN, UserRole.FARM_MANAGER]:
        devices = await repo.list(offset=skip, limit=limit)
    else:
        return ApiResponse(data=[])

    # Dynamic recency status evaluation (6 minutes)
    now = datetime.now(timezone.utc)
    six_mins_ago = now - timedelta(minutes=6)

    response_items: List[DeviceResponse] = []
    for d in devices:
        stmt = (
            select(func.max(Telemetry.recorded_at))
            .where(Telemetry.device_id == d.id)
        )
        res = await db.execute(stmt)
        latest_rec = res.scalar()
        last_seen = latest_rec if latest_rec is not None else d.last_seen
        status_val = d.status
        if latest_rec is not None:
            if latest_rec >= six_mins_ago and d.is_active:
                status_val = DeviceStatus.ONLINE.value if hasattr(DeviceStatus.ONLINE, "value") else "online"
            else:
                status_val = DeviceStatus.OFFLINE.value if hasattr(DeviceStatus.OFFLINE, "value") else "offline"
            d.last_seen = last_seen
            d.status = status_val

        # Construct DeviceResponse explicitly before commit to avoid MissingGreenlet on expired attributes
        dev_type_str = d.device_type.value if hasattr(d.device_type, "value") else str(d.device_type)
        status_str = status_val.value if hasattr(status_val, "value") else str(status_val)
        response_items.append(
            DeviceResponse(
                id=d.id,
                farm_id=d.farm_id,
                name=d.name,
                device_type=dev_type_str,
                modbus_slave_id=d.modbus_slave_id,
                status=status_str,
                is_active=d.is_active,
                last_seen=last_seen,
                metadata_=d.metadata_ or {},
                created_at=d.created_at,
                updated_at=d.updated_at,
            )
        )

    await db.commit()
    return ApiResponse(data=response_items)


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

    update_dict = device_in.model_dump(exclude_unset=True)
    if "farm_id" in update_dict and update_dict["farm_id"] and update_dict["farm_id"] != device.farm_id:
        await require_farm_access(update_dict["farm_id"], current_user, db)

    if "metadata_" in update_dict and update_dict["metadata_"] is not None:
        from app.services.pump_control_mapping import prepare_control_metadata
        merged_meta = {**(device.metadata_ or {}), **update_dict["metadata_"]}
        try:
            update_dict["metadata_"] = prepare_control_metadata(merged_meta)
        except ValueError as err:
            raise HTTPException(status_code=400, detail=str(err)) from None
        if hasattr(device, "_sa_instance_state"):
            flag_modified(device, "metadata_")

    # Handle is_active via property setter (stored inside metadata_ JSONB)
    if "is_active" in update_dict:
        new_active = update_dict.pop("is_active")
        if "metadata_" in update_dict and isinstance(update_dict["metadata_"], dict):
            update_dict["metadata_"]["is_active"] = bool(new_active)
        device.is_active = new_active
        if not new_active:
            update_dict["status"] = DeviceStatus.OFFLINE.value
        if hasattr(device, "_sa_instance_state"):
            flag_modified(device, "metadata_")

    if "status" in update_dict and hasattr(update_dict["status"], "value"):
        update_dict["status"] = update_dict["status"].value

    updated = await repo.update(device, update_dict)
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
