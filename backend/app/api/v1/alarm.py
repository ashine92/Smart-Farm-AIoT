"""
Alarm API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
from app.schemas.common import ApiResponse
from app.schemas.alarm import AlarmResponse, AlarmUpdate
from app.repositories.alarm_repository import AlarmRepository

router = APIRouter(prefix="/alarms", tags=["Alarms"])


def check_farm_access(user: User, farm_id: UUID):
    if user.role != UserRole.ADMIN and user.farm_id != farm_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions for this farm",
        )


@router.get("/farm/{farm_id}", response_model=ApiResponse[List[AlarmResponse]])
async def get_farm_alarms(
    farm_id: UUID,
    active_only: bool = False,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[AlarmResponse]]:
    """Get alarms for a farm."""
    check_farm_access(current_user, farm_id)
    repo = AlarmRepository(db)
    if active_only:
        records = await repo.get_active_by_farm(farm_id, limit=limit)
    else:
        records = await repo.get_recent_by_farm(farm_id, limit=limit)
    return ApiResponse(data=records)


@router.put("/{alarm_id}/resolve", response_model=ApiResponse[AlarmResponse])
async def resolve_alarm(
    alarm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[AlarmResponse]:
    """Mark an alarm as resolved."""
    repo = AlarmRepository(db)
    alarm = await repo.get_by_id(alarm_id)
    if not alarm:
        raise HTTPException(status_code=404, detail="Alarm not found")
        
    check_farm_access(current_user, alarm.farm_id)
    
    from datetime import datetime, timezone
    updated = await repo.update(alarm, {
        "resolved_at": datetime.now(timezone.utc),
        "acknowledged_by": current_user.id
    })
    await db.commit()
    await db.refresh(updated)
    return ApiResponse(data=updated)
