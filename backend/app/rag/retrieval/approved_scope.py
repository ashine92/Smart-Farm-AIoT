"""Database-enforced approved knowledge scope, single-worker BM25 lexical retrieval, and RRF fusion."""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import math
import re
from typing import Any, Dict, Iterable, List, Optional, Tuple
from uuid import UUID

from sqlalchemy import select

from app.core.database import get_session_context
from app.models.enums import ApprovalStatus, PublicationStatus
from app.models.knowledge import KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from app.rag.models import Evidence
from app.rag.retrieval.query_processor import QueryProcessor

_BM25_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kb-bm25")
_lexical_job: Optional[Tuple[Any, asyncio.Future]] = None
_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)


def _tokenize(text: str) -> List[str]:
    return _TOKEN_RE.findall((text or "").casefold())


async def load_scope(
    doc_ids: Optional[Iterable[str]] = None,
    chunk_ids: Optional[Iterable[str]] = None,
) -> Tuple[Dict[str, KnowledgeDocument], Dict[str, Dict[str, Any]]]:
    """Load currently active, approved, published documents and their indexed chunks from PostgreSQL."""
    async with get_session_context() as db:
        stmt = select(KnowledgeDocument).where(
            KnowledgeDocument.is_active == True,
            KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
        )
        if doc_ids is not None:
            valid_uuids = []
            for raw_id in doc_ids:
                try:
                    valid_uuids.append(UUID(str(raw_id)))
                except (ValueError, TypeError):
                    continue
            if not valid_uuids:
                return {}, {}
            stmt = stmt.where(KnowledgeDocument.id.in_(valid_uuids))

        docs_list = (await db.execute(stmt)).scalars().all()
        # Keep approved documents that are published or have indexed chunks
        docs: Dict[str, KnowledgeDocument] = {}
        approved_uuids = []
        for d in docs_list:
            pub = getattr(d.publication_status, "value", d.publication_status)
            if pub in (PublicationStatus.PUBLISHED.value, "PUBLISHED", None) or d.indexed_at is not None or (d.chunk_count or 0) > 0:
                docs[str(d.id)] = d
                approved_uuids.append(d.id)

        if not approved_uuids:
            return {}, {}

        c_stmt = select(KnowledgeChunk).where(KnowledgeChunk.document_id.in_(approved_uuids))
        if chunk_ids is not None:
            c_ids = [str(cid) for cid in chunk_ids if cid]
            if not c_ids:
                return docs, {}
            c_stmt = c_stmt.where(KnowledgeChunk.qdrant_point_id.in_(c_ids))

        chunk_rows = (await db.execute(c_stmt)).scalars().all()
        chunks: Dict[str, Dict[str, Any]] = {}
        for row in chunk_rows:
            meta = dict(row.metadata_ or {})
            text = meta.get("text") or row.text_preview or ""
            cid = str(row.qdrant_point_id or row.id)
            doc_obj = docs.get(str(row.document_id))
            chunks[cid] = {
                "chunk_id": cid,
                "doc_id": str(row.document_id),
                "chunk_index": row.chunk_index,
                "chunk_type": row.chunk_type,
                "parent_id": str(row.parent_chunk_id) if row.parent_chunk_id else meta.get("parent_id"),
                "heading": row.heading,
                "section_path": row.section_path if isinstance(row.section_path, list) else [],
                "text": text,
                "title": meta.get("title") or (doc_obj.title if doc_obj else ""),
                "filename": meta.get("filename") or (Path_name(doc_obj.file_path) if doc_obj and doc_obj.file_path else ""),
                "page": meta.get("page") or meta.get("physical_page"),
                "metadata": meta,
            }
        return docs, chunks


def Path_name(path_str: str) -> str:
    return path_str.replace("\\", "/").rsplit("/", 1)[-1] if path_str else ""


def lexical_evidence(
    query: str,
    docs: Dict[str, Any],
    chunks: Dict[str, Dict[str, Any]],
    limit: int = 6,
) -> List[Evidence]:
    """Deterministic BM25 (k1=1.5, b=0.75) over approved chunks."""
    q_tokens = _tokenize(query)
    if not q_tokens or not chunks or limit <= 0:
        return []

    # Accept both scope shapes: {"doc_id","chunk_id"} (this loader) and {"document_id"} keyed by chunk id.
    items = [{**item, "chunk_id": item.get("chunk_id") or str(key),
              "doc_id": item.get("doc_id") or item.get("document_id")} for key, item in chunks.items()]
    tokenized_docs: List[List[str]] = []
    doc_freqs: Dict[str, int] = {}
    q_unique = set(q_tokens)

    total_len = 0
    for item in items:
        combined = f"{item.get('title', '')} {item.get('heading', '')} {item.get('text', '')}"
        toks = _tokenize(combined)
        tokenized_docs.append(toks)
        total_len += len(toks)
        seen_in_doc = set(toks) & q_unique
        for qt in seen_in_doc:
            doc_freqs[qt] = doc_freqs.get(qt, 0) + 1

    n_docs = len(items)
    if n_docs == 0 or not doc_freqs:
        return []
    avgdl = max(1.0, total_len / n_docs)
    k1 = 1.5
    b = 0.75

    scored: List[Tuple[float, Dict[str, Any]]] = []
    for item, toks in zip(items, tokenized_docs):
        if not toks:
            continue
        candidate_label = f"{item.get('text', '')} {item.get('heading', '')} {item.get('title', '')}"
        if not QueryProcessor.supports_explicit_crop(query, candidate_label):
            continue
        dl = len(toks)
        tf_map: Dict[str, int] = {}
        for t in toks:
            if t in q_unique:
                tf_map[t] = tf_map.get(t, 0) + 1
        if not tf_map:
            continue
        score = 0.0
        for qt, tf in tf_map.items():
            df = doc_freqs.get(qt, 0)
            idf = math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))
            denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
            score += idf * (tf * (k1 + 1.0)) / max(1e-9, denom)
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    results: List[Evidence] = []
    for rank, (bm25_score, item) in enumerate(scored[:limit], start=1):
        doc_obj = docs.get(item["doc_id"]) if isinstance(docs, dict) else None
        meta = dict(item.get("metadata") or {})
        meta["bm25_score"] = round(bm25_score, 4)
        meta["bm25_rank"] = rank
        meta["retrieval_legs"] = ["bm25"]
        rrf_equiv = 1.0 / (60.0 + rank)
        results.append(
            Evidence(
                evidence_id=f"bm25_{item['chunk_id'][:12]}",
                chunk_id=item["chunk_id"],
                parent_id=item.get("parent_id"),
                doc_id=item["doc_id"],
                text=item.get("text") or "",
                score=rrf_equiv,
                retrieval_method="bm25",
                title=item.get("title") or getattr(doc_obj, "title", "") or "",
                filename=item.get("filename") or "",
                section=item.get("heading"),
                section_path=item.get("section_path") or [],
                source_url=meta.get("source_url") or getattr(doc_obj, "source_url", None),
                page=item.get("page"),
                variety_specificity=meta.get("variety_specificity"),
                evidence_level=meta.get("evidence_level"),
                claim_type=meta.get("claim_type"),
                source_organization=meta.get("source_organization") or getattr(doc_obj, "author_or_organization", None),
                source_year=meta.get("source_year"),
                publication_date=meta.get("publication_date"),
                document_number=meta.get("document_number") or getattr(doc_obj, "document_number", None),
                version=meta.get("version") or getattr(doc_obj, "version", None),
                trust_tier=meta.get("trust_tier") or getattr(doc_obj, "trust_tier", None) or "GOLD_VERIFIED",
                metadata=meta,
            )
        )
    return results


async def async_lexical_evidence(
    query: str,
    docs: Dict[str, Any],
    chunks: Dict[str, Dict[str, Any]],
    limit: int = 6,
) -> List[Evidence]:
    """Execute BM25 on dedicated single-worker pool, sharing inflight job for identical key across cancellation."""
    global _lexical_job
    loop = asyncio.get_running_loop()
    key = (query, len(docs), len(chunks), limit)

    if _lexical_job is not None:
        active_key, active_fut = _lexical_job
        if not active_fut.done() and active_key == key:
            return await asyncio.shield(active_fut)

    fut = loop.run_in_executor(_BM25_EXECUTOR, lexical_evidence, query, docs, chunks, limit)
    _lexical_job = (key, fut)

    def _cleanup(done_fut: asyncio.Future) -> None:
        global _lexical_job
        if _lexical_job is not None and _lexical_job[1] is done_fut:
            _lexical_job = None

    fut.add_done_callback(_cleanup)
    return await asyncio.shield(fut)


def fuse(
    vector_evidence: List[Evidence],
    bm25_evidence: List[Evidence],
    current_chunks: Dict[str, Dict[str, Any]],
    limit: int = 3,
    rrf_k: int = 60,
) -> List[Evidence]:
    """Reciprocal Rank Fusion (k=60) over post-validated current_chunks."""
    merged: Dict[str, Evidence] = {}
    rrf_scores: Dict[str, float] = {}
    legs_map: Dict[str, set] = {}

    for rank, ev in enumerate(vector_evidence or [], start=1):
        if current_chunks and ev.chunk_id not in current_chunks:
            continue
        merged[ev.chunk_id] = ev
        rrf_scores[ev.chunk_id] = rrf_scores.get(ev.chunk_id, 0.0) + (1.0 / (rrf_k + rank))
        legs = set((ev.metadata or {}).get("retrieval_legs") or [ev.retrieval_method or "vector"])
        legs_map.setdefault(ev.chunk_id, set()).update(legs)

    for rank, ev in enumerate(bm25_evidence or [], start=1):
        if current_chunks and ev.chunk_id not in current_chunks:
            continue
        if ev.chunk_id not in merged:
            merged[ev.chunk_id] = ev
        rrf_scores[ev.chunk_id] = rrf_scores.get(ev.chunk_id, 0.0) + (1.0 / (rrf_k + rank))
        legs_map.setdefault(ev.chunk_id, set()).add("bm25")

    ranked_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)
    fused: List[Evidence] = []
    for cid in ranked_ids[:limit]:
        base = merged[cid]
        meta = dict(base.metadata or {})
        legs_sorted = sorted(legs_map.get(cid, {"hybrid"}))
        meta["retrieval_legs"] = legs_sorted
        meta["score_type"] = "hybrid_rrf"
        updated = base.model_copy(
            update={
                "score": rrf_scores[cid],
                "retrieval_method": "hybrid" if len(legs_sorted) > 1 else legs_sorted[0],
                "metadata": meta,
            }
        )
        fused.append(updated)
    return fused
