"""
Database repositories for Agent Memory system.
Supports PostgreSQL TSVECTOR full-text search combined with fuzzy semantic concept ranking.
"""

import uuid
from typing import List, Optional, Sequence

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.memory.models import AgentMemory, SessionSummary
from app.memory.vector_store import compute_semantic_concept_similarity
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

    def _base_scope_query(
        self,
        user_id: uuid.UUID,
        farm_id: Optional[uuid.UUID],
        memory_types: Optional[list[MemoryType]] = None,
    ):
        stmt = (
            select(AgentMemory)
            .where(AgentMemory.user_id == user_id)
            .where(AgentMemory.status == MemoryStatus.ACTIVE)
            .where(
                or_(
                    AgentMemory.expires_at.is_(None),
                    AgentMemory.expires_at > func.now(),
                )
            )
        )

        if farm_id:
            stmt = stmt.where(
                or_(
                    AgentMemory.farm_id.is_(None),
                    AgentMemory.farm_id == farm_id,
                )
            )
        else:
            stmt = stmt.where(AgentMemory.farm_id.is_(None))

        if memory_types:
            stmt = stmt.where(AgentMemory.memory_type.in_(memory_types))

        return stmt

    async def search(
        self,
        user_id: uuid.UUID,
        farm_id: Optional[uuid.UUID],
        query: str,
        memory_types: Optional[list[MemoryType]] = None,
        limit: int = 5,
    ) -> Sequence[AgentMemory]:
        """
        Hybrid PostgreSQL search:
        1. Exact/lexical TSVECTOR match when available.
        2. Fuzzy semantic concept fallback over scoped active memories so queries like
           "khu dứa xuất khẩu" match "lô B2 trồng giống dứa MD2 xuất khẩu".
        Enforces user and farm isolation invariants.
        """
        matched_memories: List[AgentMemory] = []
        seen_ids: set[uuid.UUID] = set()

        # 1. Try PostgreSQL TSVECTOR full-text search first
        if query and len(query.strip()) > 2:
            try:
                stmt = self._base_scope_query(user_id, farm_id, memory_types)
                ts_query = func.plainto_tsquery("simple", query)
                stmt = stmt.where(AgentMemory.search_vector.op("@@")(ts_query))
                rank = func.ts_rank(AgentMemory.search_vector, ts_query)
                stmt = stmt.order_by(
                    rank.desc(),
                    AgentMemory.confidence.desc(),
                    AgentMemory.updated_at.desc(),
                ).limit(limit)
                res = await self.db.execute(stmt)
                for m in res.scalars().all():
                    matched_memories.append(m)
                    seen_ids.add(m.id)
            except Exception:
                pass

        # 2. Complement with scoped active memories scored by semantic concept similarity
        if len(matched_memories) < limit:
            try:
                fallback_stmt = (
                    self._base_scope_query(user_id, farm_id, memory_types)
                    .order_by(AgentMemory.confidence.desc(), AgentMemory.updated_at.desc())
                    .limit(50)
                )
                res_all = await self.db.execute(fallback_stmt)
                candidates = [m for m in res_all.scalars().all() if m.id not in seen_ids]

                if query and len(query.strip()) > 1:
                    scored = []
                    for m in candidates:
                        sim = compute_semantic_concept_similarity(query, f"{m.subject} {m.content}")
                        if sim >= 0.20:
                            scored.append((sim, m.confidence, m))
                    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
                    for _, _, m in scored:
                        matched_memories.append(m)
                        if len(matched_memories) >= limit:
                            break
                else:
                    for m in candidates:
                        matched_memories.append(m)
                        if len(matched_memories) >= limit:
                            break
            except Exception:
                pass

        return matched_memories[:limit]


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
