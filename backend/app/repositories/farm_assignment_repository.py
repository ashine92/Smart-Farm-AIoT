"""
Repository for User–Farm assignment operations.
"""

import uuid
from typing import List, Optional, Sequence

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user_farm_assignment import UserFarmAssignment
from app.repositories.base import BaseRepository


class FarmAssignmentRepository(BaseRepository[UserFarmAssignment]):
    """Repository for managing FARM_MANAGER farm assignments."""

    model = UserFarmAssignment

    async def get_assigned_farm_ids(self, user_id: uuid.UUID) -> List[uuid.UUID]:
        """Return list of farm IDs assigned to a user."""
        result = await self.db.execute(
            select(UserFarmAssignment.farm_id)
            .where(UserFarmAssignment.user_id == user_id)
        )
        return list(result.scalars().all())

    async def get_assignments_for_user(
        self, user_id: uuid.UUID
    ) -> Sequence[UserFarmAssignment]:
        """Return all assignment records for a user."""
        result = await self.db.execute(
            select(UserFarmAssignment)
            .where(UserFarmAssignment.user_id == user_id)
            .order_by(UserFarmAssignment.created_at.desc())
        )
        return result.scalars().all()

    async def set_assignments(
        self,
        user_id: uuid.UUID,
        farm_ids: List[uuid.UUID],
        assigned_by: Optional[uuid.UUID] = None,
    ) -> List[UserFarmAssignment]:
        """Replace all farm assignments for a user with the given set.

        This is an idempotent operation:
        - Removes assignments not in the new set
        - Keeps existing assignments that are in the new set
        - Creates new assignments for farm_ids not yet assigned
        """
        # Get current assignments
        current = await self.get_assigned_farm_ids(user_id)
        current_set = set(current)
        new_set = set(farm_ids)

        # Remove assignments not in new set
        to_remove = current_set - new_set
        if to_remove:
            await self.db.execute(
                delete(UserFarmAssignment)
                .where(UserFarmAssignment.user_id == user_id)
                .where(UserFarmAssignment.farm_id.in_(to_remove))
            )

        # Add new assignments
        to_add = new_set - current_set
        for farm_id in to_add:
            assignment = UserFarmAssignment(
                user_id=user_id,
                farm_id=farm_id,
                assigned_by=assigned_by,
            )
            self.db.add(assignment)

        await self.db.flush()
        return await self.get_assignments_for_user(user_id)

    async def clear_assignments(self, user_id: uuid.UUID) -> None:
        """Remove all farm assignments for a user.

        Called when a FARM_MANAGER's role is changed to another role.
        """
        await self.db.execute(
            delete(UserFarmAssignment)
            .where(UserFarmAssignment.user_id == user_id)
        )
        await self.db.flush()
