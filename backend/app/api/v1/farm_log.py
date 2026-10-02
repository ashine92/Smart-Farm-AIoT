"""
Farm Log API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.farm_log import FarmLogCreate, FarmLogResponse
from app.repositories.farm_log_repository import FarmLogRepository
from app.models.farm_log import FarmLog

router = APIRouter(prefix="/logs", tags=["Farm Logs"])




@router.post("/", response_model=ApiResponse[FarmLogResponse], status_code=status.HTTP_201_CREATED)
async def create_log(
    log_in: FarmLogCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm_log.create")),
) -> ApiResponse[FarmLogResponse]:
    """Create a new manual farm activity log."""
    await require_farm_access(log_in.farm_id, current_user, db)
    repo = FarmLogRepository(db)
    
    data = log_in.model_dump()
    data["user_id"] = current_user.id  # Assign to current user
    
    log = await repo.create(FarmLog(**data))
    await db.commit()
    await db.refresh(log)
    return ApiResponse(data=log)


@router.get("/farm/{farm_id}", response_model=ApiResponse[List[FarmLogResponse]])
async def get_farm_logs(
    farm_id: UUID,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm_log.view")),
) -> ApiResponse[List[FarmLogResponse]]:
    """Get manual logs for a farm."""
    await require_farm_access(farm_id, current_user, db)
    repo = FarmLogRepository(db)
    records = await repo.get_by_farm(farm_id, offset=skip, limit=limit)
    return ApiResponse(data=records)
