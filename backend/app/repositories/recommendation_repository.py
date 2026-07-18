"""
Recommendation repository.
"""

import uuid
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.enums import RecommendationCategory, RecommendationStatus
from app.models.recommendation import Recommendation
from app.repositories.base import BaseRepository


class RecommendationRepository(BaseRepository[Recommendation]):
    """Repository for Recommendation model."""

    model = Recommendation

    async def get_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        category: Optional[RecommendationCategory] = None,
        status: Optional[RecommendationStatus] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[Recommendation]:
        """List recommendations for a farm with optional filters."""
        stmt = select(Recommendation).where(
            Recommendation.farm_id == farm_id,
        )
        if category is not None:
            stmt = stmt.where(Recommendation.category == category)
        if status is not None:
            stmt = stmt.where(Recommendation.status == status)
        stmt = (
            stmt.order_by(Recommendation.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_pending_by_farm(
        self, farm_id: uuid.UUID,
    ) -> Sequence[Recommendation]:
        """Return only pending recommendations for a farm."""
        return await self.get_by_farm(
            farm_id, status=RecommendationStatus.PENDING,
        )
