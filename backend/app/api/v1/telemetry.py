"""
Telemetry API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status, WebSocket, WebSocketDisconnect
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
from app.schemas.common import ApiResponse
from app.schemas.telemetry import TelemetryResponse, TelemetryCreate
from app.repositories.telemetry_repository import TelemetryRepository
from app.models.telemetry import Telemetry
from app.repositories.farm_repository import FarmRepository

router = APIRouter(prefix="/telemetry", tags=["Telemetry"])


def check_farm_access(user: User, farm_id: UUID):
    if user.role != UserRole.ADMIN and user.farm_id != farm_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions for this farm",
        )


@router.post("/", response_model=ApiResponse[TelemetryResponse], status_code=status.HTTP_201_CREATED)
async def create_telemetry(
    telemetry_in: TelemetryCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[TelemetryResponse]:
    """Ingest new telemetry reading from an edge device."""
    check_farm_access(current_user, telemetry_in.farm_id)
    repo = TelemetryRepository(db)
    telemetry_data = telemetry_in.model_dump()
    if not telemetry_data.get("recorded_at"):
        from datetime import datetime, timezone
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
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[TelemetryResponse]]:
    """Get the latest telemetry records for a farm."""
    check_farm_access(current_user, farm_id)
    repo = TelemetryRepository(db)
    records = await repo.get_by_farm(farm_id, limit=limit)
    return ApiResponse(data=records)


@router.get("/device/{device_id}", response_model=ApiResponse[List[TelemetryResponse]])
async def get_device_telemetry(
    device_id: UUID,
    hours: int = 24,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[TelemetryResponse]]:
    """Get recent telemetry records for a specific device."""
    from app.repositories.device_repository import DeviceRepository
    
    device_repo = DeviceRepository(db)
    device = await device_repo.get(device_id)
    if not device:
        raise HTTPException(status_code=404, detail="Device not found")
        
    check_farm_access(current_user, device.farm_id)
    
    repo = TelemetryRepository(db)
    from datetime import datetime, timedelta, timezone
    since = datetime.now(timezone.utc) - timedelta(hours=hours)
    records = await repo.get_by_device(device_id, since=since)
    return ApiResponse(data=records)

@router.websocket("/ws/farm/{farm_id}")
async def telemetry_websocket(websocket: WebSocket, farm_id: str):
    await websocket.accept()
    try:
        # In a real app this would subscribe to an MQTT/Redis topic
        # For now we simulate live data 
        import random
        while True:
            # Send mock data stream
            data = {
                "temperature": round(random.uniform(20.0, 30.0), 1),
                "humidity": round(random.uniform(50.0, 80.0), 1),
                "soil_moisture": round(random.uniform(30.0, 60.0), 1),
                "light_level": round(random.uniform(500.0, 1000.0), 0)
            }
            await websocket.send_json(data)
            await asyncio.sleep(2)
    except WebSocketDisconnect:
        pass
