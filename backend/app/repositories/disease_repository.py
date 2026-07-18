"""
Disease detection repository.
"""

import uuid
from datetime import datetime
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.disease import DiseaseDetection
from app.repositories.base import BaseRepository


class DiseaseRepository(BaseRepository[DiseaseDetection]):
    """Repository for DiseaseDetection model."""

    model = DiseaseDetection

    async def get_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        disease_class: Optional[str] = None,
        since: Optional[datetime] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[DiseaseDetection]:
        """List detections for a farm, optionally filtered by class or time."""
        stmt = select(DiseaseDetection).where(
            DiseaseDetection.farm_id == farm_id,
        )
        if disease_class is not None:
            stmt = stmt.where(DiseaseDetection.disease_class == disease_class)
        if since is not None:
            stmt = stmt.where(DiseaseDetection.detected_at >= since)
        stmt = (
            stmt.order_by(DiseaseDetection.detected_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_latest(
        self, farm_id: uuid.UUID,
    ) -> Optional[DiseaseDetection]:
        """Return the most recent detection for a farm."""
        result = await self.db.execute(
            select(DiseaseDetection)
            .where(DiseaseDetection.farm_id == farm_id)
            .order_by(DiseaseDetection.detected_at.desc())
            .limit(1),
        )
        return result.scalars().first()
