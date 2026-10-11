"""
Telemetry repository – time-series sensor data queries.
"""

import uuid
from datetime import datetime
from typing import Optional, Sequence

from sqlalchemy import select

from app.models.telemetry import Telemetry
from app.repositories.base import BaseRepository


class TelemetryRepository(BaseRepository[Telemetry]):
    """Repository for Telemetry model."""

    model = Telemetry

    async def get_unsynced(self, limit: int = 100) -> Sequence[Telemetry]:
        result = await self.db.execute(
            select(Telemetry)
            .where(Telemetry.is_synced_to_tb.is_(False))
            .order_by(Telemetry.recorded_at.asc())
            .limit(limit)
        )
        return result.scalars().all()

    async def get_by_farm(
        self,
        farm_id: uuid.UUID,
        *,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Telemetry]:
        """Retrieve telemetry records for a farm in a time window."""
        stmt = select(Telemetry).where(Telemetry.farm_id == farm_id)
        if since is not None:
            stmt = stmt.where(Telemetry.recorded_at >= since)
        if until is not None:
            stmt = stmt.where(Telemetry.recorded_at <= until)
        stmt = (
            stmt.order_by(Telemetry.recorded_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_by_device(
        self,
        device_id: uuid.UUID,
        *,
        since: Optional[datetime] = None,
        until: Optional[datetime] = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Sequence[Telemetry]:
        """Retrieve telemetry records for a specific device."""
        stmt = select(Telemetry).where(Telemetry.device_id == device_id)
        if since is not None:
            stmt = stmt.where(Telemetry.recorded_at >= since)
        if until is not None:
            stmt = stmt.where(Telemetry.recorded_at <= until)
        stmt = (
            stmt.order_by(Telemetry.recorded_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_latest(
        self, farm_id: uuid.UUID,
    ) -> Optional[Telemetry]:
        """Return the most recent telemetry reading for a farm."""
        result = await self.db.execute(
            select(Telemetry)
            .where(Telemetry.farm_id == farm_id)
            .order_by(Telemetry.recorded_at.desc())
            .limit(1),
        )
        return result.scalars().first()

    async def get_latest_by_device(
        self, device_id: uuid.UUID,
    ) -> Optional[Telemetry]:
        """Return the most recent telemetry reading for a device."""
        result = await self.db.execute(
            select(Telemetry)
            .where(Telemetry.device_id == device_id)
            .order_by(Telemetry.recorded_at.desc())
            .limit(1),
        )
        return result.scalars().first()
