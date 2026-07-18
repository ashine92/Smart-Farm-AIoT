"""
User repository – specialised queries for User entities.
"""

import uuid
from typing import Optional

from sqlalchemy import select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Repository for User model."""

    model = User

    async def get_by_username(self, username: str) -> Optional[User]:
        """Look up a user by their unique username."""
        result = await self.db.execute(
            select(User).where(User.username == username),
        )
        return result.scalars().first()

    async def get_by_email(self, email: str) -> Optional[User]:
        """Look up a user by their unique email address."""
        result = await self.db.execute(
            select(User).where(User.email == email),
        )
        return result.scalars().first()

    async def get_by_farm(
        self, farm_id: uuid.UUID, *, offset: int = 0, limit: int = 100,
    ) -> list[User]:
        """Return all users assigned to a specific farm."""
        result = await self.db.execute(
            select(User)
            .where(User.farm_id == farm_id)
            .offset(offset)
            .limit(limit)
            .order_by(User.created_at.desc()),
        )
        return list(result.scalars().all())
