"""
Farm repository – queries for Farm entities.
"""

from typing import Optional

from sqlalchemy import select

from app.models.farm import Farm
from app.repositories.base import BaseRepository


class FarmRepository(BaseRepository[Farm]):
    """Repository for Farm model."""

    model = Farm

    async def get_by_name(self, name: str) -> Optional[Farm]:
        """Look up a farm by its name."""
        result = await self.db.execute(
            select(Farm).where(Farm.name == name),
        )
        return result.scalars().first()
