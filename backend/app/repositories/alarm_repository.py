"""
Alarm repository – threshold violation and system alert queries.
"""

import uuid
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.alarm import Alarm
from app.models.enums import AlarmSeverity, AlarmStatus
from app.repositories.base import BaseRepository


class AlarmRepository(BaseRepository[Alarm]):
    """Repository for Alarm model."""

    model = Alarm

    async def get_active_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        severity: Optional[AlarmSeverity] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[Alarm]:
        """Return unresolved alarms for a farm."""
        stmt = select(Alarm).where(
            Alarm.farm_id == farm_id,
            Alarm.status == AlarmStatus.ACTIVE,
        )
        if severity is not None:
            stmt = stmt.where(Alarm.severity == severity)
        stmt = (
            stmt.order_by(Alarm.triggered_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def count_active(self, farm_id: uuid.UUID) -> int:
        """Count unresolved alarms for a farm."""
        return await self.count(
            filters=[
                Alarm.farm_id == farm_id,
                Alarm.status == AlarmStatus.ACTIVE,
            ],
        )

    async def get_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        status: Optional[AlarmStatus] = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[Alarm]:
        """List alarms for a farm with optional status filter."""
        stmt = select(Alarm).where(Alarm.farm_id == farm_id)
        if status is not None:
            stmt = stmt.where(Alarm.status == status)
        stmt = (
            stmt.order_by(Alarm.triggered_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_recent_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> Sequence[Alarm]:
        """Alias for get_by_farm used by GET /api/v1/alarms/farm/{farm_id}."""
        return await self.get_by_farm(farm_id, offset=offset, limit=limit)
