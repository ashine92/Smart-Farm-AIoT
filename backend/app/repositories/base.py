"""
Generic asynchronous CRUD repository.

Provides reusable ``create``, ``get_by_id``, ``list``, ``update``, and
``delete`` operations so that entity-specific repositories only need to
add specialised query methods.
"""

import uuid
from typing import Any, Generic, List, Optional, Sequence, Type, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import BaseModel

ModelType = TypeVar("ModelType", bound=BaseModel)


class BaseRepository(Generic[ModelType]):
    """Base async repository with full CRUD support.

    Subclass and set ``model`` to the concrete SQLAlchemy model.

    Example::

        class FarmRepository(BaseRepository[Farm]):
            model = Farm
    """

    model: Type[ModelType]

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # ── Create ───────────────────────────────────────────────────────────

    async def create(self, entity: ModelType) -> ModelType:
        """Persist a new entity and return it refreshed."""
        self.db.add(entity)
        await self.db.flush()
        await self.db.refresh(entity)
        return entity

    async def create_many(self, entities: List[ModelType]) -> List[ModelType]:
        """Persist multiple entities in a single flush."""
        self.db.add_all(entities)
        await self.db.flush()
        for entity in entities:
            await self.db.refresh(entity)
        return entities

    # ── Read ─────────────────────────────────────────────────────────────

    async def get_by_id(
        self, entity_id: uuid.UUID | str,
    ) -> Optional[ModelType]:
        """Return a single entity by primary key, or ``None``."""
        if isinstance(entity_id, str):
            entity_id = uuid.UUID(entity_id)
        result = await self.db.execute(
            select(self.model).where(self.model.id == entity_id),
        )
        return result.scalars().first()

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        order_by: Any = None,
        filters: Optional[List[Any]] = None,
    ) -> Sequence[ModelType]:
        """Return a page of entities, optionally filtered and ordered."""
        stmt: Select = select(self.model)
        if filters:
            for f in filters:
                stmt = stmt.where(f)
        if order_by is not None:
            stmt = stmt.order_by(order_by)
        else:
            stmt = stmt.order_by(self.model.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def count(
        self, *, filters: Optional[List[Any]] = None,
    ) -> int:
        """Return the total count of entities matching the filters."""
        stmt = select(func.count()).select_from(self.model)
        if filters:
            for f in filters:
                stmt = stmt.where(f)
        result = await self.db.execute(stmt)
        return result.scalar_one()

    # ── Update ───────────────────────────────────────────────────────────

    async def update(
        self,
        entity: ModelType,
        update_data: dict[str, Any],
    ) -> ModelType:
        """Apply partial updates to an existing entity."""
        for field, value in update_data.items():
            if hasattr(entity, field):
                setattr(entity, field, value)
        await self.db.flush()
        await self.db.refresh(entity)
        return entity

    # ── Delete ───────────────────────────────────────────────────────────

    async def delete(self, entity: ModelType) -> None:
        """Remove an entity from the database."""
        await self.db.delete(entity)
        await self.db.flush()

    async def delete_by_id(self, entity_id: uuid.UUID | str) -> bool:
        """Delete by primary key.  Returns ``True`` if the row existed."""
        entity = await self.get_by_id(entity_id)
        if entity is None:
            return False
        await self.delete(entity)
        return True
