"""
KnowledgeRetriever: The Main Orchestrator for Smart Farm AIoT Advanced RAG.
Coordinates Query Decomposition -> Attentive Routing -> BGE-M3 Hybrid Search -> Reranking -> Parent Expansion -> Aggregation with Graceful Degradation.
"""

import logging
import re
import time
from typing import List, Dict, Any, Optional
from app.rag.timing import phase

from app.core.config import settings
from app.rag.models import (
    RetrievalResult,
    SubQuery,
    RAGContext,
    ChunkType,
)
from app.rag.embeddings.bge_m3 import EmbeddingService
from app.rag.stores.qdrant_store import QdrantVectorStore
from app.rag.retrieval.query_processor import QueryProcessor
from app.rag.retrieval.reranker import get_reranker
from app.rag.retrieval.aggregator import EvidenceAggregator
from app.rag.retrieval.fallback import LocalFallbackSearch

logger = logging.getLogger(__name__)


class KnowledgeRetriever:
    """End-to-end RAG orchestrator delivering grounded context to Smart Farm AI agents."""

    def __init__(
        self,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[QdrantVectorStore] = None,
        query_processor: Optional[QueryProcessor] = None,
        aggregator: Optional[EvidenceAggregator] = None,
        fallback_search: Optional[LocalFallbackSearch] = None
    ):
        self.embedding_service = embedding_service or EmbeddingService.get_instance()
        self.vector_store = vector_store or QdrantVectorStore()
        self.query_processor = query_processor or QueryProcessor()
        self.reranker = get_reranker()
        self.aggregator = aggregator or EvidenceAggregator()
        self.fallback_search = fallback_search or LocalFallbackSearch()

    async def retrieve(
        self,
        query: str,
        doc_ids: Optional[List[str]] = None,
        limit: Optional[int] = None
    ) -> RAGContext:
        """
        Executes the full modular retrieval pipeline with multi-layer fallbacks.
        """
        t_start = time.perf_counter()
        top_k = limit or settings.top_k
        candidates_limit = max(settings.retrieval_candidates, top_k * 2)

        retrieval_meta: Dict[str, Any] = {
            "query": query,
            "top_k": top_k,
            "fallback_used": False,
            "latencies_ms": {}
        }

        # Step 1: Query Analysis & Decomposition
        t0 = time.perf_counter()
        sub_queries: List[SubQuery] = await self.query_processor.process(query)
        retrieval_meta["latencies_ms"]["query_decomposition"] = round((time.perf_counter() - t0) * 1000, 2)
        retrieval_meta["sub_queries_count"] = len(sub_queries)

        results_by_subquery: Dict[str, List[RetrievalResult]] = {}

        # Step 2: Retrieval for each SubQuery
        for sq in sub_queries:
            # Metadata filter construction (Attentive Routing)
            filters = {}
            if doc_ids:
                filters["doc_id"] = doc_ids
            if settings.attentive_retrieval_enabled and sq.topic:
                filters["topic"] = sq.topic

            sq_results: List[RetrievalResult] = []
            try:
                # 2a. BGE-M3 Dense + Sparse Encoding
                t_emb = time.perf_counter()
                with phase("query_embedding"):
                    hybrid_emb = await self.embedding_service.encode_retrieval_query(sq.query)
                retrieval_meta["latencies_ms"]["embedding"] = round((time.perf_counter() - t_emb) * 1000, 2)

                # 2b. Qdrant Hybrid Search (Dense + Sparse + RRF)
                t_search = time.perf_counter()
                with phase("dense_sparse_rrf"):
                    sq_results = await self.vector_store.hybrid_search(
                    query_dense=hybrid_emb.dense,
                    query_sparse=hybrid_emb.sparse,
                    filters=filters if filters else None,
                    limit=candidates_limit,
                    dense_weight=settings.dense_weight,
                    sparse_weight=settings.sparse_weight
                )
                retrieval_meta["latencies_ms"]["qdrant_search"] = round((time.perf_counter() - t_search) * 1000, 2)

            except Exception as e:
                logger.warning("Primary Qdrant hybrid retrieval failed (%s). Activating local fallback search.", e)
                retrieval_meta["fallback_used"] = True
                try:
                    with phase("local_fallback"):
                        sq_results = await self.fallback_search.search(sq.query, limit=top_k, eligible_doc_ids=doc_ids)
                except Exception as fe:
                    logger.error("Fallback search also failed: %s", fe)
                    sq_results = []

            results_by_subquery[sq.id] = sq_results

        # Step 3: Flatten candidate pool
        candidate_pool: List[RetrievalResult] = []
        for res_list in results_by_subquery.values():
            candidate_pool.extend(res_list)

        # Step 4: Optional Cross-Encoder Reranking
        t_rerank = time.perf_counter()
        if settings.reranker_enabled and candidate_pool:
            try:
                with phase("rerank"):
                    candidate_pool = await self.reranker.rerank(query, candidate_pool, top_k=top_k)
            except Exception as rerank_err:
                logger.warning("Reranking failed (%s). Keeping standard hybrid scores.", rerank_err)
        else:
            candidate_pool = candidate_pool[:top_k]
        retrieval_meta["latencies_ms"]["reranker"] = round((time.perf_counter() - t_rerank) * 1000, 2)

        # Step 5: Parent Expansion (Child -> Parent Context resolution)
        t_parent = time.perf_counter()
        if settings.parent_child_enabled:
            with phase("parent_expansion"):
                candidate_pool = await self._expand_parents(candidate_pool)
        retrieval_meta["latencies_ms"]["parent_expansion"] = round((time.perf_counter() - t_parent) * 1000, 2)

        # Step 6: Relevance Thresholding
        t_filter = time.perf_counter()
        if settings.reranker_enabled:
            filtered_candidates = [c for c in candidate_pool if c.score >= settings.relevance_threshold]
        else:
            # Raw RRF scores are in range [0.001, 0.02]. Only filter out near-zero noise if threshold is high.
            eff_thresh = settings.relevance_threshold if settings.relevance_threshold <= 0.02 else 0.001
            filtered_candidates = [c for c in candidate_pool if c.score >= eff_thresh]

        # Prioritize body content over TOC entries unless query asks about structure/TOC/chapters
        is_structure_query = bool(re.search(r"\b(mục lục|chương|table of contents|contents|trang nào|cấu trúc|danh mục|nằm ở mục nào)\b", query, re.IGNORECASE))
        if not is_structure_query:
            body_candidates = [
                c for c in filtered_candidates
                if c.metadata.get("chunk_type") != ChunkType.TOC.value and not c.metadata.get("is_toc")
            ]
            if body_candidates:
                filtered_candidates = body_candidates

        retrieval_meta["latencies_ms"]["relevance_filtering"] = round((time.perf_counter() - t_filter) * 1000, 2)
        retrieval_meta["candidates_filtered"] = len(candidate_pool) - len(filtered_candidates)

        # Step 7: Evidence Aggregation & Provenance Retention
        t_agg = time.perf_counter()
        rag_context = self.aggregator.aggregate(
            query=query,
            sub_queries=sub_queries,
            retrieval_results_by_subquery={"merged": filtered_candidates},
            retrieval_metadata=retrieval_meta
        )
        retrieval_meta["latencies_ms"]["aggregation"] = round((time.perf_counter() - t_agg) * 1000, 2)
        retrieval_meta["latencies_ms"]["total"] = round((time.perf_counter() - t_start) * 1000, 2)
        rag_context.retrieval_metadata = retrieval_meta

        return rag_context

    async def _expand_parents(self, candidates: List[RetrievalResult]) -> List[RetrievalResult]:
        """Replaces child retrieval fragments with their complete parent context blocks."""
        parent_ids_to_fetch = [
            c.parent_id for c in candidates
            if c.parent_id and c.metadata.get("chunk_type") != ChunkType.PARENT.value
        ]

        if not parent_ids_to_fetch:
            return candidates

        try:
            parent_chunks = await self.vector_store.get_by_ids(list(set(parent_ids_to_fetch)))
            parent_map = {p.chunk_id: p for p in parent_chunks}

            expanded: List[RetrievalResult] = []
            for cand in candidates:
                if cand.parent_id and cand.parent_id in parent_map:
                    parent_doc = parent_map[cand.parent_id]
                    merged_meta = dict(parent_doc.metadata or {})
                    merged_meta.update(cand.metadata or {})
                    merged_meta["matched_child_chunk_id"] = cand.chunk_id
                    expanded.append(
                        RetrievalResult(
                            chunk_id=parent_doc.chunk_id,
                            parent_id=None,
                            text=parent_doc.text,
                            score=cand.score,  # Retain high-precision child retrieval score
                            retrieval_method="parent_expanded",
                            doc_id=cand.doc_id or parent_doc.doc_id,
                            title=cand.title or parent_doc.title,
                            filename=cand.filename or parent_doc.filename,
                            section=cand.section or parent_doc.section,
                            section_path=cand.section_path or parent_doc.section_path,
                            source_url=cand.source_url or parent_doc.source_url,
                            page=cand.page if cand.page is not None else parent_doc.page,
                            crop=cand.crop or parent_doc.crop,
                            cultivar=cand.cultivar or parent_doc.cultivar,
                            variety_specificity=cand.variety_specificity or parent_doc.variety_specificity,
                            evidence_level=cand.evidence_level or parent_doc.evidence_level,
                            claim_type=cand.claim_type or parent_doc.claim_type,
                            source_organization=cand.source_organization or parent_doc.source_organization,
                            source_year=cand.source_year or parent_doc.source_year,
                            publication_date=cand.publication_date or parent_doc.publication_date,
                            document_number=cand.document_number or parent_doc.document_number,
                            version=cand.version or parent_doc.version,
                            trust_tier=cand.trust_tier or parent_doc.trust_tier,
                            applicability=cand.applicability or parent_doc.applicability,
                            metadata=merged_meta,
                        )
                    )
                else:
                    expanded.append(cand)
            return expanded
        except Exception as e:
            logger.warning("Parent expansion encountered error: %s. Using child fragments.", e)
            return candidates
