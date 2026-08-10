"""
Farm API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
from app.schemas.common import ApiResponse
from app.schemas.farm import FarmCreate, FarmResponse, FarmUpdate
from app.repositories.farm_repository import FarmRepository

router = APIRouter(prefix="/farms", tags=["Farms"])


def check_admin(user: User):
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions",
        )


@router.post("/", response_model=ApiResponse[FarmResponse], status_code=status.HTTP_201_CREATED)
async def create_farm(
    farm_in: FarmCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[FarmResponse]:
    """Create new farm (Admin only)."""
    check_admin(current_user)
    repo = FarmRepository(db)
    farm = await repo.create(Farm(**farm_in.model_dump()))
    await db.commit()
    await db.refresh(farm)
    return ApiResponse(data=farm)


@router.get("/", response_model=ApiResponse[List[FarmResponse]])
async def list_farms(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[FarmResponse]]:
    """List all farms."""
    repo = FarmRepository(db)
    # If not admin, only see assigned farm
    if current_user.role != UserRole.ADMIN:
        if not current_user.farm_id:
            return ApiResponse(data=[])
        farm = await repo.get_by_id(current_user.farm_id)
        return ApiResponse(data=[farm] if farm else [])
        
    farms = await repo.get_all(offset=skip, limit=limit)
    return ApiResponse(data=farms)


@router.get("/{farm_id}", response_model=ApiResponse[FarmResponse])
async def get_farm(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[FarmResponse]:
    """Get farm by ID."""
    if current_user.role != UserRole.ADMIN and current_user.farm_id != farm_id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
        
    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise HTTPException(status_code=404, detail="Farm not found")
    return ApiResponse(data=farm)


@router.put("/{farm_id}", response_model=ApiResponse[FarmResponse])
async def update_farm(
    farm_id: UUID,
    farm_in: FarmUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[FarmResponse]:
    """Update farm."""
    check_admin(current_user)
    repo = FarmRepository(db)
    farm = await repo.get_by_id(farm_id)
    if not farm:
        raise HTTPException(status_code=404, detail="Farm not found")
    farm = await repo.update(farm, farm_in.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(farm)
    return ApiResponse(data=farm)


@router.delete("/{farm_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_farm(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete farm."""
    check_admin(current_user)
    repo = FarmRepository(db)
    deleted = await repo.delete_by_id(farm_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Farm not found")
    await db.commit()
