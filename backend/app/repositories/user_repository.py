"""
User repository – specialised queries for User entities.
"""

import uuid
from typing import Any, List, Optional, Sequence

from sqlalchemy import or_, select, func

from app.models.enums import UserRole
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

    # ── Filtered listing for user management ─────────────────────────────

    async def list_filtered(
        self,
        *,
        offset: int = 0,
        limit: int = 20,
        search: Optional[str] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
    ) -> Sequence[User]:
        """Return a page of users with optional search/filter."""
        stmt = select(User)
        filters = self._build_filters(search=search, role=role, is_active=is_active)
        for f in filters:
            stmt = stmt.where(f)
        stmt = stmt.order_by(User.created_at.desc()).offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def count_filtered(
        self,
        *,
        search: Optional[str] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
    ) -> int:
        """Count users matching the filters."""
        stmt = select(func.count()).select_from(User)
        filters = self._build_filters(search=search, role=role, is_active=is_active)
        for f in filters:
            stmt = stmt.where(f)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    @staticmethod
    def _build_filters(
        *,
        search: Optional[str] = None,
        role: Optional[UserRole] = None,
        is_active: Optional[bool] = None,
    ) -> List[Any]:
        """Build SQLAlchemy filter clauses."""
        filters: List[Any] = []
        if search:
            like_pattern = f"%{search}%"
            filters.append(
                or_(
                    User.username.ilike(like_pattern),
                    User.email.ilike(like_pattern),
                    User.full_name.ilike(like_pattern),
                )
            )
        if role is not None:
            filters.append(User.role == role)
        if is_active is not None:
            filters.append(User.is_active == is_active)
        return filters
