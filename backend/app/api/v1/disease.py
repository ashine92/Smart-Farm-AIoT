"""
Disease Detection API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db, require_farm_access
from app.core.permissions import require_permission
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.disease import DiseaseDetectionResponse
from app.repositories.disease_repository import DiseaseRepository

router = APIRouter(prefix="/diseases", tags=["Disease Detection"])




@router.get("/farm/{farm_id}", response_model=ApiResponse[List[DiseaseDetectionResponse]])
async def get_farm_diseases(
    farm_id: UUID,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[List[DiseaseDetectionResponse]]:
    """Get disease detections for a farm."""
    await require_farm_access(farm_id, current_user, db)
    repo = DiseaseRepository(db)
    records = await repo.get_recent_by_farm(farm_id, limit=limit)
    return ApiResponse(data=records)


@router.get("/{detection_id}", response_model=ApiResponse[DiseaseDetectionResponse])
async def get_disease_detection(
    detection_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("farm.view")),
) -> ApiResponse[DiseaseDetectionResponse]:
    """Get a specific disease detection."""
    repo = DiseaseRepository(db)
    detection = await repo.get_by_id(detection_id)
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
        
    await require_farm_access(detection.farm_id, current_user, db)
    return ApiResponse(data=detection)
