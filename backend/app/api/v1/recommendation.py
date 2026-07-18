"""
Recommendation API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
from app.schemas.common import ApiResponse
from app.schemas.recommendation import RecommendationResponse, RecommendationUpdate
from app.repositories.recommendation_repository import RecommendationRepository

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


def check_farm_access(user: User, farm_id: UUID):
    if user.role != UserRole.ADMIN and user.farm_id != farm_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions for this farm",
        )


@router.get("/farm/{farm_id}", response_model=ApiResponse[List[RecommendationResponse]])
async def get_farm_recommendations(
    farm_id: UUID,
    status: str = None,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[RecommendationResponse]]:
    """Get recommendations for a farm."""
    check_farm_access(current_user, farm_id)
    repo = RecommendationRepository(db)
    records = await repo.get_by_farm(farm_id, status=status, limit=limit)
    return ApiResponse(data=records)


@router.put("/{recommendation_id}", response_model=ApiResponse[RecommendationResponse])
async def update_recommendation(
    recommendation_id: UUID,
    recommendation_in: RecommendationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[RecommendationResponse]:
    """Update a recommendation status."""
    repo = RecommendationRepository(db)
    rec = await repo.get(recommendation_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")
        
    check_farm_access(current_user, rec.farm_id)
    
    updated = await repo.update(recommendation_id, recommendation_in.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(updated)
    return ApiResponse(data=updated)
