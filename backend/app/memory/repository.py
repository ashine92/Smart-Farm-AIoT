"""
Database repositories for Agent Memory system.
"""

import uuid
from typing import Optional, Sequence

from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.memory.models import AgentMemory, SessionSummary
from app.models.enums import MemoryStatus, MemoryType
from app.repositories.base import BaseRepository


class MemoryRepository(BaseRepository[AgentMemory]):
    """Repository for AgentMemory model."""
    
    model = AgentMemory

    async def get_active_by_subject(
        self,
        user_id: uuid.UUID,
        farm_id: Optional[uuid.UUID],
        subject: str,
    ) -> Sequence[AgentMemory]:
        """Find active memories for a specific subject (for deduplication/supersede)."""
        stmt = (
            select(AgentMemory)
            .where(AgentMemory.user_id == user_id)
            .where(AgentMemory.status == MemoryStatus.ACTIVE)
            .where(AgentMemory.subject == subject)
        )
        
        if farm_id:
            stmt = stmt.where(AgentMemory.farm_id == farm_id)
        else:
            stmt = stmt.where(AgentMemory.farm_id.is_(None))
            
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def search(
        self,
        user_id: uuid.UUID,
        farm_id: Optional[uuid.UUID],
        query: str,
        memory_types: Optional[list[MemoryType]] = None,
        limit: int = 5,
    ) -> Sequence[AgentMemory]:
        """
        Full-text search retrieval.
        Enforces user and farm isolation invariants.
        """
        # Base filter: user_id + ACTIVE + not expired
        stmt = (
            select(AgentMemory)
            .where(AgentMemory.user_id == user_id)
            .where(AgentMemory.status == MemoryStatus.ACTIVE)
            .where(
                or_(
                    AgentMemory.expires_at.is_(None),
                    AgentMemory.expires_at > func.now()
                )
            )
        )
        
        # Farm isolation invariant
        if farm_id:
            # Include user-global OR farm-specific
            stmt = stmt.where(
                or_(
                    AgentMemory.farm_id.is_(None),
                    AgentMemory.farm_id == farm_id
                )
            )
        else:
            # ONLY user-global
            stmt = stmt.where(AgentMemory.farm_id.is_(None))
            
        if memory_types:
            stmt = stmt.where(AgentMemory.memory_type.in_(memory_types))

        # Full-text search via tsvector if query is substantial
        if query and len(query.strip()) > 2:
            # PostgreSQL plainto_tsquery for simple config
            ts_query = func.plainto_tsquery('simple', query)
            # Filter by match
            stmt = stmt.where(AgentMemory.search_vector.op('@@')(ts_query))
            # Order by rank, then confidence, then updated
            rank = func.ts_rank(AgentMemory.search_vector, ts_query)
            stmt = stmt.order_by(rank.desc(), AgentMemory.confidence.desc(), AgentMemory.updated_at.desc())
        else:
            # Fallback ordering
            stmt = stmt.order_by(AgentMemory.confidence.desc(), AgentMemory.updated_at.desc())
            
        stmt = stmt.limit(limit)
        
        result = await self.db.execute(stmt)
        return result.scalars().all()


class SessionSummaryRepository(BaseRepository[SessionSummary]):
    """Repository for SessionSummary model."""
    
    model = SessionSummary

    async def get_by_session(self, session_id: uuid.UUID) -> Optional[SessionSummary]:
        """Get the latest summary for a session."""
        stmt = (
            select(SessionSummary)
            .where(SessionSummary.session_id == session_id)
            .order_by(SessionSummary.created_at.desc())
            .limit(1)
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()
