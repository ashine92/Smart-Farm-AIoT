"""
Disease Detection API routes.
"""

from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User, UserRole
from app.schemas.common import ApiResponse
from app.schemas.disease import DiseaseDetectionResponse
from app.repositories.disease_repository import DiseaseRepository

router = APIRouter(prefix="/diseases", tags=["Disease Detection"])


def check_farm_access(user: User, farm_id: UUID):
    if user.role != UserRole.ADMIN and user.farm_id != farm_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not enough permissions for this farm",
        )


@router.get("/farm/{farm_id}", response_model=ApiResponse[List[DiseaseDetectionResponse]])
async def get_farm_diseases(
    farm_id: UUID,
    skip: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[List[DiseaseDetectionResponse]]:
    """Get disease detections for a farm."""
    check_farm_access(current_user, farm_id)
    repo = DiseaseRepository(db)
    records = await repo.get_recent_by_farm(farm_id, limit=limit)
    return ApiResponse(data=records)


@router.get("/{detection_id}", response_model=ApiResponse[DiseaseDetectionResponse])
async def get_disease_detection(
    detection_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[DiseaseDetectionResponse]:
    """Get a specific disease detection."""
    repo = DiseaseRepository(db)
    detection = await repo.get_by_id(detection_id)
    if not detection:
        raise HTTPException(status_code=404, detail="Detection not found")
        
    check_farm_access(current_user, detection.farm_id)
    return ApiResponse(data=detection)
