"""
Farm log repository – farming activity records.
"""

import uuid
from datetime import datetime
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.enums import FarmActivityType
from app.models.farm_log import FarmLog
from app.repositories.base import BaseRepository


class FarmLogRepository(BaseRepository[FarmLog]):
    """Repository for FarmLog model."""

    model = FarmLog

    async def get_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        activity_type: Optional[FarmActivityType] = None,
        since: Optional[datetime] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[FarmLog]:
        """List farm logs with optional filters."""
        stmt = select(FarmLog).where(FarmLog.farm_id == farm_id)
        if activity_type is not None:
            stmt = stmt.where(FarmLog.activity_type == activity_type)
        if since is not None:
            stmt = stmt.where(FarmLog.logged_at >= since)
        stmt = (
            stmt.order_by(FarmLog.logged_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_by_user(
        self,
        user_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[FarmLog]:
        """List logs created by a specific user across all farms."""
        result = await self.db.execute(
            select(FarmLog)
            .where(FarmLog.user_id == user_id)
            .order_by(FarmLog.logged_at.desc())
            .offset(offset)
            .limit(limit),
        )
        return result.scalars().all()
