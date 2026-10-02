"""
Alarm API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.alarm import AlarmResponse, AlarmUpdate
from app.repositories.alarm_repository import AlarmRepository

router = APIRouter(prefix="/alarms", tags=["Alarms"])





@router.get("/farm/{farm_id}", response_model=ApiResponse[List[AlarmResponse]])
async def get_farm_alarms(
    farm_id: UUID,
    active_only: bool = False,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("alarm.view")),
) -> ApiResponse[List[AlarmResponse]]:
    """Get alarms for a farm."""
    await require_farm_access(farm_id, current_user, db)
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
    current_user: User = Depends(require_permission("alarm.manage")),
) -> ApiResponse[AlarmResponse]:
    """Mark an alarm as resolved."""
    repo = AlarmRepository(db)
    alarm = await repo.get_by_id(alarm_id)
    if not alarm:
        raise HTTPException(status_code=404, detail="Alarm not found")
        
    await require_farm_access(alarm.farm_id, current_user, db)
    
    from datetime import datetime, timezone
    updated = await repo.update(alarm, {
        "resolved_at": datetime.now(timezone.utc),
        "acknowledged_by": current_user.id
    })
    await db.commit()
    await db.refresh(updated)
    return ApiResponse(data=updated)
