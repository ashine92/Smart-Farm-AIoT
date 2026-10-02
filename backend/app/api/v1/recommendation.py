"""
Recommendation API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.recommendation import RecommendationResponse, RecommendationUpdate
from app.repositories.recommendation_repository import RecommendationRepository

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])




@router.get("/farm/{farm_id}", response_model=ApiResponse[List[RecommendationResponse]])
async def get_farm_recommendations(
    farm_id: UUID,
    status: str = None,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("recommendation.view")),
) -> ApiResponse[List[RecommendationResponse]]:
    """Get recommendations for a farm."""
    await require_farm_access(farm_id, current_user, db)
    repo = RecommendationRepository(db)
    records = await repo.get_by_farm(farm_id, status=status, limit=limit)
    return ApiResponse(data=records)


@router.put("/{recommendation_id}", response_model=ApiResponse[RecommendationResponse])
async def update_recommendation(
    recommendation_id: UUID,
    recommendation_in: RecommendationUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.manage")),
) -> ApiResponse[RecommendationResponse]:
    """Update a recommendation status."""
    repo = RecommendationRepository(db)
    rec = await repo.get_by_id(recommendation_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Recommendation not found")
        
    await require_farm_access(rec.farm_id, current_user, db)
    
    updated = await repo.update(rec, recommendation_in.model_dump(exclude_unset=True))
    await db.commit()
    await db.refresh(updated)
    return ApiResponse(data=updated)
