"""
Qdrant Vector Store Client for Smart Farm AIoT.
Manages Dense (1024-dim Cosine) + Sparse vector indexing, hybrid retrieval, payload filtering, and orphan cleanup.
"""

import asyncio
import logging
from typing import List, Dict, Any, Optional
import uuid

from app.core.config import settings
from app.rag.models import (
    ChunkPayload,
    RetrievalResult,
    SparseVector,
    HybridEmbedding,
    ChunkType,
)
from app.rag.errors import VectorStoreError

logger = logging.getLogger(__name__)


class QdrantVectorStore:
    """Vector database manager interface for Qdrant."""

    def __init__(
        self,
        url: Optional[str] = None,
        api_key: Optional[str] = None,
        collection_name: Optional[str] = None
    ):
        self.url = url or settings.qdrant_url
        self.api_key = api_key or settings.qdrant_api_key or None
        self.collection_name = collection_name or settings.qdrant_collection
        self._client = None
        self._initialized = False

    def _get_client(self):
        """Lazy initializer for QdrantClient."""
        if self._client is None:
            try:
                from qdrant_client import QdrantClient
                self._client = QdrantClient(url=self.url, api_key=self.api_key, timeout=10.0)
            except Exception as e:
                logger.error("Failed to connect to Qdrant at %s: %s", self.url, str(e))
                raise VectorStoreError(f"Cannot connect to Qdrant at {self.url}: {e}") from e
        return self._client

    def _ensure_collection_sync(self):
        """Synchronously verifies and creates the Qdrant collection with Dense + Sparse support."""
        if self._initialized:
            return

        client = self._get_client()
        try:
            from qdrant_client.http import models as qmodels

            collections = client.get_collections().collections
            exists = any(c.name == self.collection_name for c in collections)

            if not exists:
                logger.info("Creating Qdrant collection '%s' with Dense + Sparse vectors...", self.collection_name)
                client.create_collection(
                    collection_name=self.collection_name,
                    vectors_config={
                        "dense": qmodels.VectorParams(
                            size=1024,
                            distance=qmodels.Distance.COSINE
                        )
                    },
                    sparse_vectors_config={
                        "sparse": qmodels.SparseVectorParams(
                            index=qmodels.SparseIndexParams(on_disk=False)
                        )
                    }
                )

                # Create payload indexes for metadata filtering
                index_fields = [
                    "doc_id", "chunk_type", "parent_id", "topic",
                    "crop", "cultivar", "growth_stage", "language",
                    "source_type", "variety_specificity",
                    "evidence_level", "claim_type", "source_organization",
                    "publication_date", "document_number", "trust_tier"
                ]
                for field_name in index_fields:
                    try:
                        client.create_payload_index(
                            collection_name=self.collection_name,
                            field_name=field_name,
                            field_schema=qmodels.PayloadSchemaType.KEYWORD
                        )
                    except Exception as ie:
                        logger.debug("Payload index for %s already exists or failed: %s", field_name, ie)

            self._initialized = True
        except Exception as e:
            logger.error("Error creating/verifying Qdrant collection '%s': %s", self.collection_name, str(e))
            raise VectorStoreError(f"Qdrant collection setup error: {e}") from e

    async def ensure_collection(self):
        """Asynchronously ensure collection exists."""
        await asyncio.to_thread(self._ensure_collection_sync)

    def _delete_by_doc_id_sync(self, doc_id: str):
        """Delete all points matching doc_id to eliminate orphan chunks."""
        client = self._get_client()
        try:
            from qdrant_client.http import models as qmodels
            client.delete(
                collection_name=self.collection_name,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="doc_id",
                                match=qmodels.MatchValue(value=doc_id)
                            )
                        ]
                    )
                )
            )
            logger.info("Purged existing chunks in Qdrant for doc_id: %s", doc_id)
        except Exception as e:
            logger.warning("Failed to delete existing points for doc_id %s: %s", doc_id, str(e))

    async def delete_by_doc_id(self, doc_id: str):
        """Async wrapper for point deletion."""
        await asyncio.to_thread(self._delete_by_doc_id_sync, doc_id)

    def _delete_old_generations_sync(self, doc_id: str, keep_generation_id: str):
        """Delete all points for doc_id EXCEPT the one with keep_generation_id."""
        client = self._get_client()
        try:
            from qdrant_client.http import models as qmodels
            client.delete(
                collection_name=self.collection_name,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="doc_id",
                                match=qmodels.MatchValue(value=doc_id)
                            )
                        ],
                        must_not=[
                            qmodels.FieldCondition(
                                key="generation_id",
                                match=qmodels.MatchValue(value=keep_generation_id)
                            )
                        ]
                    )
                )
            )
            logger.info("Purged old chunks in Qdrant for doc_id: %s (kept gen: %s)", doc_id, keep_generation_id)
        except Exception as e:
            logger.warning("Failed to delete old points for doc_id %s: %s", doc_id, str(e))

    async def delete_old_generations(self, doc_id: str, keep_generation_id: str):
        """Async wrapper for old generation deletion."""
        await asyncio.to_thread(self._delete_old_generations_sync, doc_id, keep_generation_id)

    def _upsert_chunks_sync(
        self,
        chunks: List[ChunkPayload],
        dense_vectors: List[List[float]],
        sparse_vectors: List[SparseVector]
    ):
        """Synchronously batch upsert points into Qdrant."""
        if not chunks:
            return

        self._ensure_collection_sync()
        client = self._get_client()

        try:
            from qdrant_client.http import models as qmodels

            points = []
            for i, chunk in enumerate(chunks):
                d_vec = dense_vectors[i] if i < len(dense_vectors) else [0.0] * 1024
                s_vec = sparse_vectors[i] if i < len(sparse_vectors) else SparseVector()

                # Ensure deterministic point ID based on doc_id and chunk_id
                point_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{chunk.doc_id}_{chunk.chunk_id}"))

                points.append(
                    qmodels.PointStruct(
                        id=point_id,
                        vector={
                            "dense": d_vec,
                            "sparse": qmodels.SparseVector(
                                indices=s_vec.indices,
                                values=s_vec.values
                            )
                        },
                        payload=chunk.model_dump()
                    )
                )

            client.upsert(
                collection_name=self.collection_name,
                points=points
            )
            logger.info("Successfully indexed %d chunks in Qdrant.", len(points))
        except Exception as e:
            logger.error("Failed to upsert chunks into Qdrant: %s", str(e), exc_info=True)
            raise VectorStoreError(f"Qdrant upsert failed: {e}") from e

    async def upsert_chunks(
        self,
        chunks: List[ChunkPayload],
        dense_vectors: List[List[float]],
        sparse_vectors: List[SparseVector]
    ):
        """Async wrapper for chunk upsertion."""
        await asyncio.to_thread(self._upsert_chunks_sync, chunks, dense_vectors, sparse_vectors)

    def _build_filter(self, filter_dict: Optional[Dict[str, Any]]):
        """Converts dictionary filters into Qdrant Filter object."""
        if not filter_dict:
            return None

        from qdrant_client.http import models as qmodels
        conditions = []
        for k, v in filter_dict.items():
            if v is not None:
                if isinstance(v, list):
                    conditions.append(
                        qmodels.FieldCondition(
                            key=k,
                            match=qmodels.MatchAny(any=v)
                        )
                    )
                else:
                    conditions.append(
                        qmodels.FieldCondition(
                            key=k,
                            match=qmodels.MatchValue(value=v)
                        )
                    )

        return qmodels.Filter(must=conditions) if conditions else None

    def _hybrid_search_sync(
        self,
        query_dense: List[float],
        query_sparse: SparseVector,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        dense_weight: float = 0.5,
        sparse_weight: float = 0.5
    ) -> List[RetrievalResult]:
        """Performs hybrid dense + sparse retrieval with Reciprocal Rank Fusion (RRF)."""
        self._ensure_collection_sync()
        client = self._get_client()

        try:
            from qdrant_client.http import models as qmodels
            q_filter = self._build_filter(filters)

            # 1. Retrieve Dense Candidates
            dense_res = client.query_points(
                collection_name=self.collection_name,
                query=query_dense,
                using="dense",
                query_filter=q_filter,
                limit=limit * 2,
                with_payload=True
            )
            dense_hits = dense_res.points

            # 2. Retrieve Sparse Candidates
            sparse_hits = []
            if query_sparse and query_sparse.indices:
                sparse_res = client.query_points(
                    collection_name=self.collection_name,
                    query=qmodels.SparseVector(
                        indices=query_sparse.indices,
                        values=query_sparse.values
                    ),
                    using="sparse",
                    query_filter=q_filter,
                    limit=limit * 2,
                    with_payload=True
                )
                sparse_hits = sparse_res.points

            # 3. Reciprocal Rank Fusion (RRF) & Weighted Score Combination
            rrf_k = 60
            scored_candidates: Dict[str, Dict[str, Any]] = {}

            for rank, hit in enumerate(dense_hits):
                pid = str(hit.id)
                rrf_score = dense_weight * (1.0 / (rrf_k + rank + 1))
                if pid not in scored_candidates:
                    scored_candidates[pid] = {
                        "hit": hit,
                        "rrf_score": rrf_score,
                        "raw_score": hit.score,
                        "method": "dense"
                    }
                else:
                    scored_candidates[pid]["rrf_score"] += rrf_score
                    scored_candidates[pid]["method"] = "hybrid"

            for rank, hit in enumerate(sparse_hits):
                pid = str(hit.id)
                rrf_score = sparse_weight * (1.0 / (rrf_k + rank + 1))
                if pid not in scored_candidates:
                    scored_candidates[pid] = {
                        "hit": hit,
                        "rrf_score": rrf_score,
                        "raw_score": hit.score,
                        "method": "sparse"
                    }
                else:
                    scored_candidates[pid]["rrf_score"] += rrf_score
                    scored_candidates[pid]["method"] = "hybrid"

            # Apply Evidence Level Boosts
            for pid, cand in scored_candidates.items():
                payload = cand["hit"].payload or {}
                ev_level = payload.get("evidence_level")
                if ev_level == "A":
                    cand["rrf_score"] *= 1.2
                elif ev_level == "B":
                    cand["rrf_score"] *= 1.1
                elif ev_level == "C":
                    cand["rrf_score"] *= 1.0
                else:
                    cand["rrf_score"] *= 0.9

            # Sort by combined RRF score descending
            sorted_candidates = sorted(
                scored_candidates.values(),
                key=lambda x: x["rrf_score"],
                reverse=True
            )[:limit]

            results: List[RetrievalResult] = []
            for item in sorted_candidates:
                hit = item["hit"]
                payload = hit.payload or {}
                raw_meta = dict(payload.get("metadata") or {})
                raw_meta.setdefault("raw_similarity_score", round(float(item.get("raw_score") or 0.0), 6))
                raw_meta.setdefault("rrf_score", round(float(item["rrf_score"]), 6))
                raw_meta.setdefault("score_type", "hybrid_rrf")
                resolved_page = (
                    payload.get("page")
                    or raw_meta.get("physical_page")
                    or raw_meta.get("page")
                    or raw_meta.get("page_number")
                )
                results.append(
                    RetrievalResult(
                        chunk_id=payload.get("chunk_id", str(hit.id)),
                        parent_id=payload.get("parent_id"),
                        text=payload.get("text", ""),
                        score=float(item["rrf_score"]),
                        retrieval_method=item["method"],
                        doc_id=payload.get("doc_id", ""),
                        title=payload.get("title", ""),
                        filename=payload.get("filename", ""),
                        section=payload.get("heading"),
                        section_path=payload.get("section_path", []),
                        source_url=payload.get("source_url"),
                        page=int(resolved_page) if isinstance(resolved_page, (int, float)) or (isinstance(resolved_page, str) and resolved_page.isdigit()) else None,
                        crop=payload.get("crop"),
                        cultivar=payload.get("cultivar"),
                        variety_specificity=payload.get("variety_specificity"),
                        evidence_level=payload.get("evidence_level"),
                        claim_type=payload.get("claim_type"),
                        source_organization=payload.get("source_organization") or raw_meta.get("source_organization") or raw_meta.get("author_or_organization"),
                        source_year=payload.get("source_year") or raw_meta.get("source_year"),
                        publication_date=payload.get("publication_date") or raw_meta.get("publication_date"),
                        document_number=payload.get("document_number") or raw_meta.get("document_number"),
                        version=payload.get("version") or raw_meta.get("version"),
                        trust_tier=payload.get("trust_tier") or raw_meta.get("trust_tier") or "GOLD_VERIFIED",
                        applicability=payload.get("applicability"),
                        metadata=raw_meta
                    )
                )

            return results
        except Exception as e:
            logger.error("Qdrant hybrid search error: %s", str(e), exc_info=True)
            raise VectorStoreError(f"Hybrid search failed: {e}") from e

    async def hybrid_search(
        self,
        query_dense: List[float],
        query_sparse: SparseVector,
        filters: Optional[Dict[str, Any]] = None,
        limit: int = 10,
        dense_weight: float = 0.5,
        sparse_weight: float = 0.5
    ) -> List[RetrievalResult]:
        """Async wrapper for hybrid retrieval."""
        return await asyncio.to_thread(
            self._hybrid_search_sync,
            query_dense,
            query_sparse,
            filters,
            limit,
            dense_weight,
            sparse_weight
        )

    def _get_by_ids_sync(self, point_ids: List[str]) -> List[RetrievalResult]:
        """Fetch points by their chunk_id or point_id (for parent expansion)."""
        if not point_ids:
            return []

        self._ensure_collection_sync()
        client = self._get_client()

        try:
            from qdrant_client.http import models as qmodels
            hits = client.scroll(
                collection_name=self.collection_name,
                scroll_filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="chunk_id",
                            match=qmodels.MatchAny(any=point_ids)
                        )
                    ]
                ),
                limit=len(point_ids),
                with_payload=True
            )[0]

            results = []
            for hit in hits:
                payload = hit.payload or {}
                raw_meta = dict(payload.get("metadata") or {})
                resolved_page = (
                    payload.get("page")
                    or raw_meta.get("physical_page")
                    or raw_meta.get("page")
                    or raw_meta.get("page_number")
                )
                results.append(
                    RetrievalResult(
                        chunk_id=payload.get("chunk_id", str(hit.id)),
                        parent_id=payload.get("parent_id"),
                        text=payload.get("text", ""),
                        score=1.0,
                        retrieval_method="parent_expansion",
                        doc_id=payload.get("doc_id", ""),
                        title=payload.get("title", ""),
                        filename=payload.get("filename", ""),
                        section=payload.get("heading"),
                        section_path=payload.get("section_path", []),
                        source_url=payload.get("source_url"),
                        page=int(resolved_page) if isinstance(resolved_page, (int, float)) or (isinstance(resolved_page, str) and resolved_page.isdigit()) else None,
                        crop=payload.get("crop"),
                        cultivar=payload.get("cultivar"),
                        variety_specificity=payload.get("variety_specificity"),
                        evidence_level=payload.get("evidence_level"),
                        claim_type=payload.get("claim_type"),
                        source_organization=payload.get("source_organization") or raw_meta.get("source_organization") or raw_meta.get("author_or_organization"),
                        source_year=payload.get("source_year") or raw_meta.get("source_year"),
                        publication_date=payload.get("publication_date") or raw_meta.get("publication_date"),
                        document_number=payload.get("document_number") or raw_meta.get("document_number"),
                        version=payload.get("version") or raw_meta.get("version"),
                        trust_tier=payload.get("trust_tier") or raw_meta.get("trust_tier") or "GOLD_VERIFIED",
                        applicability=payload.get("applicability"),
                        metadata=raw_meta
                    )
                )
            return results
        except Exception as e:
            logger.warning("Failed to retrieve points by IDs: %s", e)
            return []

    async def get_by_ids(self, point_ids: List[str]) -> List[RetrievalResult]:
        """Async wrapper for parent chunk expansion."""
        return await asyncio.to_thread(self._get_by_ids_sync, point_ids)
