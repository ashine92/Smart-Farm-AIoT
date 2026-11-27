"""
Stage 3: Hybrid Semantic Fact Memory Retrieval logic.
Combines Qdrant `farm_memories` (BGE-M3 Dense + Sparse Hybrid Search)
with PostgreSQL `agent_memories` (TSVECTOR + Fuzzy Concept Search) via Reciprocal Rank Fusion.
"""

import logging
from typing import Any, Dict, List, Optional
import uuid

from app.core.config import Settings
from app.memory.repository import MemoryRepository
from app.memory.vector_store import FarmMemoryVectorStore

logger = logging.getLogger(__name__)


class MemoryRetriever:
    """Retrieves and formats context from agent memories using Hybrid Vector + Relational Search."""

    def __init__(self, repository: MemoryRepository, settings: Settings):
        self.repository = repository
        self.settings = settings
        self.vector_store = FarmMemoryVectorStore.get_instance()

    async def retrieve_hybrid_items(
        self,
        user_id: str,
        farm_id: Optional[str],
        query: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        Executes parallel Hybrid Search across Qdrant `farm_memories` (BGE-M3) and
        PostgreSQL `agent_memories` and fuses rankings via Reciprocal Rank Fusion (RRF).
        """
        try:
            user_uuid = uuid.UUID(user_id)
            farm_uuid = (
                uuid.UUID(farm_id)
                if farm_id and farm_id != "00000000-0000-0000-0000-000000000000"
                else None
            )
        except ValueError:
            logger.error("Invalid UUID provided to memory retrieval")
            return []

        top_k = limit or getattr(self.settings, "memory_retrieval_limit", 5)
        fused: Dict[str, Dict[str, Any]] = {}
        rrf_k = 60

        # 1. Qdrant BGE-M3 Hybrid Search on `farm_memories`
        try:
            vector_hits = await self.vector_store.hybrid_search(
                user_id=str(user_uuid),
                farm_id=str(farm_uuid) if farm_uuid else None,
                query=query,
                limit=top_k,
            )
            for rank_idx, hit in enumerate(vector_hits):
                m_id = str(hit["memory_id"])
                rrf_score = 1.0 / (rrf_k + rank_idx + 1) + 0.3 * float(hit.get("score", 0.0))
                fused[m_id] = {
                    "id": m_id,
                    "memory_type": str(hit.get("memory_type", "fact")).upper(),
                    "subject": hit.get("subject", ""),
                    "content": hit.get("content", ""),
                    "confidence": float(hit.get("confidence", 0.8)),
                    "rrf_score": rrf_score,
                    "source": hit.get("source", "qdrant_hybrid"),
                }
        except Exception as vec_err:
            logger.debug("Qdrant farm_memories retrieval skipped: %s", vec_err)

        # 2. PostgreSQL Relational + TSVECTOR + Concept Search on `agent_memories`
        try:
            pg_memories = await self.repository.search(
                user_id=user_uuid,
                farm_id=farm_uuid,
                query=query,
                limit=top_k,
            )
            for rank_idx, m in enumerate(pg_memories):
                m_id = str(m.id)
                m_type = m.memory_type.value if hasattr(m.memory_type, "value") else str(m.memory_type)
                rrf_add = 1.0 / (rrf_k + rank_idx + 1)

                # Backfill into Qdrant vector store if not already indexed
                if m_id not in fused:
                    try:
                        await self.vector_store.upsert_memory(
                            memory_id=m_id,
                            user_id=str(m.user_id),
                            farm_id=str(m.farm_id) if m.farm_id else None,
                            memory_type=m_type,
                            subject=m.subject,
                            content=m.content,
                            confidence=m.confidence,
                            status="active",
                        )
                    except Exception:
                        pass

                    fused[m_id] = {
                        "id": m_id,
                        "memory_type": m_type.upper(),
                        "subject": m.subject,
                        "content": m.content,
                        "confidence": float(m.confidence),
                        "rrf_score": rrf_add,
                        "source": "postgres_hybrid",
                    }
                else:
                    fused[m_id]["rrf_score"] += rrf_add
                    fused[m_id]["source"] = "hybrid_qdrant_pg_rrf"
        except Exception as pg_err:
            logger.error("PostgreSQL memory retrieval error: %s", pg_err)

        ranked = sorted(
            fused.values(),
            key=lambda x: (x["rrf_score"], x["confidence"]),
            reverse=True,
        )
        return ranked[:top_k]

    async def retrieve_formatted(
        self,
        user_id: str,
        farm_id: Optional[str],
        query: str,
    ) -> str:
        """
        Retrieves relevant memories via Hybrid Vector + PostgreSQL Search and formats
        them into a context string for LLM prompt injection.
        """
        items = await self.retrieve_hybrid_items(
            user_id=user_id,
            farm_id=farm_id,
            query=query,
        )
        if not items:
            return ""

        lines = ["## 🧠 Bộ nhớ ngữ cảnh (Hybrid Semantic Fact Memory - BGE-M3 + PostgreSQL)"]
        for item in items:
            lines.append(
                f"- [{item['memory_type']}] {item['subject']}: {item['content']} "
                f"(Độ tin cậy: {item['confidence']:.2f})"
            )
        return "\n".join(lines)
