"""
RAG Pipeline - High-level facade integrating Qdrant, BGE-M3, Structure-Aware Chunking, and Evidence Aggregation.
Preserves backward-compatible interfaces for MCP tools and Farm AI Agent.
"""

import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

from app.core.config import settings
from app.rag.embeddings.bge_m3 import EmbeddingService
from app.rag.ingestion.chunking import get_chunker, ChunkResult
from app.rag.ingestion.document_processor import DocumentProcessor
from app.rag.stores.qdrant_store import QdrantVectorStore
from app.rag.retrieval.retriever import KnowledgeRetriever
from app.rag.models import ChunkPayload, RAGContext, ChunkType
from app.rag.ingestion.claim_extractor import ClaimExtractor

logger = logging.getLogger(__name__)


class RAGPipeline:
    """Modular RAG Pipeline backed by Qdrant and BAAI/bge-m3."""

    def __init__(self) -> None:
        self.embedding_service = EmbeddingService.get_instance()
        self.vector_store = QdrantVectorStore()
        self.doc_processor = DocumentProcessor()
        self.retriever = KnowledgeRetriever(
            embedding_service=self.embedding_service,
            vector_store=self.vector_store
        )

    async def ingest_document(
        self,
        file_path: str,
        doc_id: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> int:
        """
        Processes a document, generates structure-aware / parent-child chunks,
        computes BGE-M3 dense and sparse embeddings, and upserts into Qdrant.
        Purges existing points for doc_id to avoid orphan chunks.
        """
        path = Path(file_path)
        if not path.exists():
            logger.error("Document path %s does not exist for ingestion.", file_path)
            return 0

        # 1. Parse document and extract domain metadata
        parsed_doc = self.doc_processor.parse_file(path)
        doc_meta = dict(parsed_doc.metadata)
        if metadata:
            doc_meta.update(metadata)

        # 2. Chunking based on configured strategy
        strategy = settings.chunking_strategy
        chunker = get_chunker(strategy)
        chunk_results: List[ChunkResult] = chunker.chunk(parsed_doc.text, doc_meta)

        # 2b. Add Figure chunks for multimodal-ready RAG retrieval
        if "figures" in parsed_doc.metadata and isinstance(parsed_doc.metadata["figures"], dict):
            fig_data = parsed_doc.metadata["figures"].get("figures", [])
            for f_item in fig_data:
                caption = f_item.get("caption") or f"Hình ảnh trang {f_item.get('page_number')}"
                fig_text_items = f_item.get("figure_text", [])
                text_content = [f"### [HÌNH] {caption}\n\n![{caption}]({f_item.get('image_path')})"]
                if f_item.get("caption"):
                    text_content.append(f"\n\n*{f_item.get('caption')}*")
                if fig_text_items:
                    text_content.append(f"\n\n*Nội dung văn bản nhận diện trong sơ đồ:* {', '.join(fig_text_items[:30])}")

                fig_meta = dict(doc_meta or {})
                fig_meta.update({
                    "evidence_type": "figure",
                    "figure_id": f_item.get("figure_id"),
                    "page_number": f_item.get("page_number"),
                    "bbox": f_item.get("bbox"),
                    "caption": f_item.get("caption"),
                    "caption_bbox": f_item.get("caption_bbox"),
                    "image_path": f_item.get("image_path"),
                    "extraction_method": f_item.get("extraction_method"),
                    "figure_type": f_item.get("figure_type"),
                    "verified_figure_text": fig_text_items,
                })

                chunk_results.append(ChunkResult(
                    text="".join(text_content),
                    chunk_type=ChunkType.FIGURE.value,
                    heading=caption,
                    metadata=fig_meta,
                ))

        if not chunk_results:
            logger.warning("No chunks generated for document: %s", file_path)
            return 0

        import uuid
        generation_id = str(uuid.uuid4())

        # 4. Generate BGE-M3 Dense + Sparse representations
        chunk_texts = [c.text for c in chunk_results]
        hybrid_embeddings = await self.embedding_service.encode_hybrid(chunk_texts)

        dense_vectors = [h.dense for h in hybrid_embeddings]
        sparse_vectors = [h.sparse for h in hybrid_embeddings]

        # 5. Build Qdrant Point Payloads
        payloads: List[ChunkPayload] = []
        for i, c in enumerate(chunk_results):
            # Extract claims to determine chunk's primary claim type
            claims = ClaimExtractor.extract(c.text, doc_meta)
            primary_claim = claims[0] if claims else None
            claim_type = primary_claim.claim_type.value if primary_claim else None
            evidence_level = primary_claim.evidence_level.value if primary_claim else doc_meta.get("evidence_level")

            pub_date_str = doc_meta.get("publication_date")
            inferred_year = doc_meta.get("source_year")
            if not inferred_year and isinstance(pub_date_str, str) and len(pub_date_str) >= 4:
                try:
                    inferred_year = int(pub_date_str[:4])
                except ValueError:
                    inferred_year = None

            payloads.append(
                ChunkPayload(
                    doc_id=doc_id,
                    chunk_id=c.chunk_id,
                    chunk_index=i,
                    text=c.text,
                    chunk_type=c.chunk_type,
                    parent_id=c.parent_id,
                    title=doc_meta.get("title") or path.stem.replace("_", " ").title(),
                    filename=path.name,
                    source_type=doc_meta.get("source_type") or "document",
                    source_url=doc_meta.get("source_url"),
                    language=doc_meta.get("language") or "vi",
                    crop=doc_meta.get("crop"),
                    cultivar=doc_meta.get("cultivar"),
                    topic=doc_meta.get("topic"),
                    subtopic=doc_meta.get("subtopic"),
                    growth_stage=doc_meta.get("growth_stage"),
                    region=doc_meta.get("region") or "Vietnam",
                    variety_specificity=doc_meta.get("variety_specificity") or "GENERAL_PINEAPPLE",
                    heading=c.heading,
                    heading_level=c.heading_level,
                    section_path=c.section_path,
                    content_hash=parsed_doc.content_hash,
                    processing_version=parsed_doc.processing_version,
                    generation_id=generation_id,
                    evidence_level=evidence_level,
                    claim_type=claim_type,
                    source_title=doc_meta.get("source_title") or doc_meta.get("title"),
                    source_organization=doc_meta.get("source_organization") or doc_meta.get("author_or_organization"),
                    source_year=inferred_year,
                    publication_date=str(pub_date_str) if pub_date_str else None,
                    document_number=doc_meta.get("document_number"),
                    version=doc_meta.get("version"),
                    trust_tier=doc_meta.get("trust_tier") or "GOLD_VERIFIED",
                    applicability={
                        "region": doc_meta.get("region"),
                        "production_system": doc_meta.get("production_system")
                    },
                    metadata=c.metadata
                )
            )

        # 6. Upsert into Qdrant (graceful degradation if Qdrant is offline)
        try:
            await self.vector_store.upsert_chunks(payloads, dense_vectors, sparse_vectors)
            qdrant_success = True
            logger.info("Successfully indexed %d chunks for doc_id '%s' (%s).", len(payloads), doc_id, file_path)
            
            # Safe re-indexing: Clean up old generations only after successful upsert
            try:
                await self.vector_store.delete_old_generations(doc_id, generation_id)
            except Exception as e:
                logger.warning("Cleanup of old generations failed for doc_id '%s': %s", doc_id, e)
                
        except Exception as e:
            logger.warning(
                "Qdrant upsert failed for doc_id '%s' (%s). "
                "Chunks were generated (%d) but NOT indexed in vector store. "
                "Re-sync when Qdrant is available. Error: %s",
                doc_id, file_path, len(payloads), e
            )
            raise RuntimeError('VECTOR_INDEX_FAILED: chunks chưa được lập chỉ mục; không được xuất bản.') from e

        # 7. Persist chunks into PostgreSQL knowledge_chunks for relational integrity
        try:
            import uuid
            import hashlib
            from app.core.database import get_session_context
            from app.models.knowledge_chunk import KnowledgeChunk
            from sqlalchemy import delete

            doc_uuid = uuid.UUID(doc_id)
            async with get_session_context() as db_session:
                await db_session.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc_uuid))
                for idx, p in enumerate(payloads):
                    meta = dict(p.metadata or {})
                    meta["text"] = p.text
                    meta["char_count"] = len(p.text)
                    meta["token_count"] = max(1, len(p.text) // 4)
                    if hasattr(p, "page") and p.page:
                        meta["page"] = p.page
                    
                    db_chunk = KnowledgeChunk(
                        document_id=doc_uuid,
                        chunk_index=p.chunk_index,
                        chunk_type=str(p.chunk_type)[:20],
                        qdrant_point_id=str(p.chunk_id),
                        heading=str(p.heading)[:255] if p.heading else None,
                        section_path=p.section_path if isinstance(p.section_path, list) else [str(p.section_path)],
                        text_preview=p.text[:280].strip(),
                        content_hash=p.content_hash or hashlib.sha256(p.text.encode()).hexdigest(),
                        metadata_=meta,
                    )
                    db_session.add(db_chunk)
                await db_session.commit()
                logger.info("Successfully persisted %d chunks into PostgreSQL knowledge_chunks for doc_id '%s'.", len(payloads), doc_id)
        except Exception as e:
            logger.warning("Failed to persist chunks to PostgreSQL knowledge_chunks for doc_id '%s': %s", doc_id, e)
            raise RuntimeError('RELATIONAL_INDEX_FAILED: Chưa lưu được generation chunk hiện tại.') from e

        return len(payloads)

    # Similarity score thresholds for tiered confidence
    # RRF scores are in range [0.001, 0.02] (theoretical max ~0.01639 * boosts).
    # These thresholds are calibrated for the RRF scoring used in hybrid_search.
    SCORE_THRESHOLD_HIGH = 0.012   # High confidence — reliable context (top hybrid match)
    SCORE_THRESHOLD_MEDIUM = 0.004 # Medium — reliable single-modality or secondary match
    # Below MEDIUM → LOW — filtered out, not sent to LLM

    async def search(
        self,
        query: str,
        limit: int = 3,
        doc_ids: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        Executes hybrid retrieval, parent expansion, and aggregation.
        Applies similarity threshold filtering to prevent noisy context.
        Returns standardized and backward-compatible dictionary items enriched with provenance.
        """
        from app.rag.retrieval.approved_scope import load_scope,async_lexical_evidence,fuse
        from app.rag.timing import phase, remaining
        import asyncio
        try:
            with phase("eligible_scope_and_chunks"):
                docs,chunks=await load_scope(doc_ids)
            if not docs:return {'status':'no_results','documents':[],'evidence':[],'has_sufficient_evidence':False,'retrieval_metadata':{'approval_filter':'database','reason':'NO_APPROVED_PUBLISHED_DOCUMENTS'}}
            doc_ids=list(docs)
            with phase("bm25"):
                bm25=await async_lexical_evidence(query,docs,chunks,max(limit*2,6))
            try:
                # Reserve half the remaining invocation for authoritative
                # revalidation, hydration and citations. No extension of the
                # caller deadline, and no second unbounded fallback.
                budget=remaining()
                with phase("vector_retrieval"):
                    if getattr(getattr(self,'embedding_service',None),'_initialized',True) is False:
                        # Startup warm-up owns heavy model initialization. A
                        # request already has real approved BM25 evidence; it
                        # must not start a cold model that outlives its deadline
                        # and starves citation/PDF workers after cancellation.
                        rag_context=RAGContext(query=query,retrieval_metadata={
                            'fallback_used':True,'fallback_reason':'EMBEDDING_NOT_READY',
                            'initialization_owner':'startup_warmup'})
                    else:
                        rag_context: RAGContext = await asyncio.wait_for(
                            self.retriever.retrieve(query=query,doc_ids=doc_ids,limit=limit),
                            timeout=budget*.5 if budget is not None else None)
            except Exception as error:
                rag_context=RAGContext(query=query,retrieval_metadata={'fallback_used':True,'fallback_reason':type(error).__name__})
            # Recheck revocation/content changes that happened during retrieval.
            candidate_ids=list({e.chunk_id for e in [*rag_context.evidence,*bm25]})
            with phase("revalidate_candidate_chunks"):
                current_docs,current_chunks=await load_scope(doc_ids,chunk_ids=candidate_ids)
            with phase("fusion"):
                from app.rag.retrieval.query_processor import QueryProcessor
                original_count=len(rag_context.evidence)
                rag_context.evidence=[e for e in rag_context.evidence
                    if QueryProcessor.supports_explicit_crop(query,e.text+" "+str(e.section or "")+" "+str(e.title or ""))]
                rag_context.retrieval_metadata['crop_scope_omitted']=original_count-len(rag_context.evidence)
                rag_context.evidence=fuse(rag_context.evidence,bm25,current_chunks,limit)
            from app.citations.provenance import document_reference
            for item in rag_context.evidence:
                doc=current_docs.get(item.doc_id)
                if doc is not None:
                    document_reference(doc,snippet=item.text,chunk_id=item.chunk_id,page=item.page,section=item.section)
            rag_context.retrieval_metadata.update(approval_filter='database_pre_and_post',
                sparse_algorithm='BGE-M3 learned sparse (not BM25)',lexical_algorithm='BM25 k1=1.5 b=0.75',fusion='RRF k=60',
                actual_legs=sorted({leg for ev in rag_context.evidence for leg in ev.metadata.get('retrieval_legs',[])}))

            formatted_results = []
            filtered_count = 0

            for ev in rag_context.evidence:
                # Tiered confidence classification
                if ev.score >= self.SCORE_THRESHOLD_HIGH:
                    confidence_tier = "high"
                elif ev.score >= self.SCORE_THRESHOLD_MEDIUM:
                    confidence_tier = "medium"
                else:
                    # LOW confidence — skip this result to avoid feeding noisy context to LLM
                    filtered_count += 1
                    logger.debug(
                        "Filtered low-confidence result (score=%.4f, threshold=%.4f): %s",
                        ev.score, self.SCORE_THRESHOLD_MEDIUM, ev.title,
                    )
                    continue

                ev_meta = dict(ev.metadata or {})
                formatted_results.append({
                    "content": ev.text,
                    "metadata": {
                        **ev_meta,
                        "doc_id": ev.doc_id,
                        "chunk_id": ev.chunk_id,
                        "parent_id": ev.parent_id,
                        "title": ev.title,
                        "filename": ev.filename,
                        "section": ev.section,
                        "section_path": ev.section_path,
                        "variety_specificity": ev.variety_specificity,
                        "source_url": ev.source_url,
                        "page": ev.page if ev.page is not None else ev_meta.get("physical_page") or ev_meta.get("page"),
                        "physical_page": ev_meta.get("physical_page") if ev_meta.get("physical_page") is not None else ev.page,
                        "printed_page": ev_meta.get("printed_page"),
                        "source_organization": ev.source_organization or ev_meta.get("source_organization") or ev_meta.get("author_or_organization"),
                        "source_year": ev.source_year or ev_meta.get("source_year"),
                        "publication_date": ev.publication_date or ev_meta.get("publication_date"),
                        "document_number": ev.document_number or ev_meta.get("document_number"),
                        "version": ev.version or ev_meta.get("version"),
                        "trust_tier": ev.trust_tier or ev_meta.get("trust_tier"),
                        "retrieval_method": ev.retrieval_method,
                        "confidence_tier": confidence_tier,
                    },
                    "distance": round(1.0 - max(0.0, min(1.0, ev.score)), 4),
                    "score": round(ev.score, 6),
                    "score_type": ev_meta.get("score_type") or rag_context.retrieval_metadata.get("score_type", "hybrid_rrf"),
                    "source_title": ev.title or ev.filename or ""
                })

            if filtered_count > 0:
                logger.info(
                    "RAG similarity filter: kept %d, filtered %d low-confidence results (threshold=%.4f)",
                    len(formatted_results), filtered_count, self.SCORE_THRESHOLD_MEDIUM,
                )

            # Format conflicts for output
            formatted_conflicts = []
            for c in rag_context.conflicts:
                formatted_conflicts.append({
                    "parameter": c.parameter,
                    "type": c.conflict_type.value,
                    "description": c.description,
                    "evidence_a_source": c.evidence_a.get("doc"),
                    "evidence_b_source": c.evidence_b.get("doc")
                })

            status = "success" if formatted_results else ("below_threshold" if filtered_count > 0 else "no_results")
            if not formatted_results and rag_context.retrieval_metadata.get("fallback_reason"):
                status = "retrieval_error"

            return {
                "status": status,
                "query": query,
                "documents": [
                    {
                        "id": r["metadata"]["doc_id"],
                        "chunk_id": r["metadata"]["chunk_id"],
                        "content": r["content"],
                        "source": r["source_title"],
                        "score": r["score"],
                        "score_type": r.get("score_type") or rag_context.retrieval_metadata.get("score_type", "hybrid_rrf"),
                        "metadata": r["metadata"]
                    }
                    for r in formatted_results
                ],
                "evidence": formatted_results,  # backward compatibility
                "conflicts_detected": formatted_conflicts,
                "sub_queries": [sq.query for sq in rag_context.sub_queries],
                "filtered_low_confidence": filtered_count,
                "retrieval_metadata": {
                    "collection": settings.qdrant_collection,
                    "embedding_model": settings.embedding_model,
                    "top_k": limit,
                    "threshold": self.SCORE_THRESHOLD_MEDIUM,
                    "score_type": "hybrid_rrf",
                    **(rag_context.retrieval_metadata or {})
                }
            }

        except Exception as e:
            logger.error("RAG search failed: %s", str(e), exc_info=True)
            return {'status':'retrieval_error','documents':[],'evidence':[], 'has_sufficient_evidence':False,
                'message':'Không xác minh được phiên bản tri thức được phép; chưa cung cấp khuyến cáo.',
                'retrieval_metadata':{'fallback_used':False,'error_type':type(e).__name__,'approval_filter':'fail_closed'}}

