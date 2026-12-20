"""
Reranker Interface and Implementations for Smart Farm AIoT RAG.
Provides modular cross-encoder reranking (BAAI/bge-reranker-v2-m3) with automatic NoOp fallback.
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import List, Optional

from app.core.config import settings
from app.rag.models import RetrievalResult
from app.rag.errors import RerankerError

logger = logging.getLogger(__name__)


class BaseReranker(ABC):
    """Abstract interface for document rerankers."""

    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: List[RetrievalResult],
        top_k: int = 5
    ) -> List[RetrievalResult]:
        """Reranks candidate retrieval results according to semantic relevance to query."""
        pass


class NoOpReranker(BaseReranker):
    """Pass-through reranker that returns candidate results as-is."""

    async def rerank(
        self,
        query: str,
        candidates: List[RetrievalResult],
        top_k: int = 5
    ) -> List[RetrievalResult]:
        return candidates[:top_k]


class BGEReranker(BaseReranker):
    """Cross-encoder reranker using FlagEmbedding's FlagReranker (BAAI/bge-reranker-v2-m3)."""

    def __init__(self, model_name: Optional[str] = None, device: Optional[str] = None):
        self.model_name = model_name or settings.reranker_model
        self.device = (device or settings.embedding_device).lower()
        self._reranker = None
        self._load_model()

    def _load_model(self):
        """Loads the FlagReranker model."""
        try:
            from FlagEmbedding import FlagReranker
            use_fp16 = (self.device == "cuda")
            self._reranker = FlagReranker(
                self.model_name,
                use_fp16=use_fp16,
                device=self.device
            )
            logger.info("Loaded FlagReranker '%s' on %s", self.model_name, self.device)
        except Exception as e:
            logger.warning(
                "FlagReranker could not be loaded (%s). Reranking will operate in fallback mode.",
                str(e)
            )
            self._reranker = None

    def _rerank_sync(
        self,
        query: str,
        candidates: List[RetrievalResult],
        top_k: int = 5
    ) -> List[RetrievalResult]:
        if not candidates or self._reranker is None:
            return candidates[:top_k]

        try:
            pairs = [[query, c.text] for c in candidates]
            scores = self._reranker.compute_score(pairs, normalize=True)

            if isinstance(scores, (float, int)):
                scores = [float(scores)]

            # Attach updated cross-encoder score to candidates while preserving hybrid score metadata
            for idx, cand in enumerate(candidates):
                if idx < len(scores):
                    meta = dict(cand.metadata or {})
                    meta["pre_rerank_score"] = round(float(cand.score), 6)
                    meta["rerank_score"] = round(float(scores[idx]), 6)
                    meta["score_type"] = "cross_encoder_rerank"
                    cand.metadata = meta
                    cand.score = float(scores[idx])

            # Sort descending by rerank score
            sorted_candidates = sorted(candidates, key=lambda x: x.score, reverse=True)
            return sorted_candidates[:top_k]
        except Exception as e:
            logger.error("Reranking failed: %s", str(e), exc_info=True)
            # Graceful degradation: return original candidate order
            return candidates[:top_k]

    async def rerank(
        self,
        query: str,
        candidates: List[RetrievalResult],
        top_k: int = 5
    ) -> List[RetrievalResult]:
        """Asynchronously compute reranked candidate list in worker thread."""
        pending=getattr(self,"_pending_rerank",None)
        if pending is not None and not pending.done():
            raise RuntimeError("RERANKER_WORKER_BUSY")
        self._pending_rerank=asyncio.create_task(asyncio.to_thread(self._rerank_sync, query, candidates, top_k))
        self._pending_rerank.add_done_callback(lambda task:None if task.cancelled() else task.exception())
        return await asyncio.shield(self._pending_rerank)


def get_reranker() -> BaseReranker:
    """Factory creating configured reranker or NoOp fallback."""
    if not settings.reranker_enabled:
        return NoOpReranker()

    try:
        return BGEReranker(
            model_name=settings.reranker_model,
            device=settings.embedding_device
        )
    except Exception as e:
        logger.warning("Failed to initialize BGEReranker (%s), falling back to NoOpReranker", e)
        return NoOpReranker()
