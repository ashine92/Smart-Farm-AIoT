"""
RAG Pipeline - High-level facade integrating Qdrant, BGE-M3, Structure-Aware Chunking, and Evidence Aggregation.
Preserves backward-compatible interfaces for MCP tools and Farm AI Agent.
"""

import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

from app.core.config import settings
from app.rag.embedding import EmbeddingService
from app.rag.chunking import get_chunker, ChunkResult
from app.rag.document_processor import DocumentProcessor
from app.rag.vector_store import QdrantVectorStore
from app.rag.retriever import KnowledgeRetriever
from app.rag.models import ChunkPayload, RAGContext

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

        if not chunk_results:
            logger.warning("No chunks generated for document: %s", file_path)
            return 0

        # 3. Clean up any existing points in Qdrant for this doc_id (Zero orphan chunks)
        qdrant_success = False
        try:
            await self.vector_store.delete_by_doc_id(doc_id)
        except Exception as e:
            logger.warning("Qdrant cleanup failed for doc_id '%s' (Qdrant may be offline): %s", doc_id, e)

        # 4. Generate BGE-M3 Dense + Sparse representations
        chunk_texts = [c.text for c in chunk_results]
        hybrid_embeddings = await self.embedding_service.encode_hybrid(chunk_texts)

        dense_vectors = [h.dense for h in hybrid_embeddings]
        sparse_vectors = [h.sparse for h in hybrid_embeddings]

        # 5. Build Qdrant Point Payloads
        payloads: List[ChunkPayload] = []
        for i, c in enumerate(chunk_results):
            payloads.append(
                ChunkPayload(
                    doc_id=doc_id,
                    chunk_id=c.chunk_id,
                    chunk_index=i,
                    text=c.text,
                    chunk_type=c.chunk_type,
                    parent_id=c.parent_id,
                    title=doc_meta.get("title", path.stem.replace("_", " ").title()),
                    filename=path.name,
                    source_type=doc_meta.get("source_type", "document"),
                    source_url=doc_meta.get("source_url"),
                    language=doc_meta.get("language", "vi"),
                    crop=doc_meta.get("crop"),
                    cultivar=doc_meta.get("cultivar"),
                    topic=doc_meta.get("topic"),
                    subtopic=doc_meta.get("subtopic"),
                    growth_stage=doc_meta.get("growth_stage"),
                    region=doc_meta.get("region", "Vietnam"),
                    variety_specificity=doc_meta.get("variety_specificity", "GENERAL_PINEAPPLE"),
                    heading=c.heading,
                    heading_level=c.heading_level,
                    section_path=c.section_path,
                    content_hash=parsed_doc.content_hash,
                    processing_version=parsed_doc.processing_version,
                    metadata=c.metadata
                )
            )

        # 6. Upsert into Qdrant (graceful degradation if Qdrant is offline)
        try:
            await self.vector_store.upsert_chunks(payloads, dense_vectors, sparse_vectors)
            qdrant_success = True
            logger.info("Successfully indexed %d chunks for doc_id '%s' (%s).", len(payloads), doc_id, file_path)
        except Exception as e:
            logger.warning(
                "Qdrant upsert failed for doc_id '%s' (%s). "
                "Chunks were generated (%d) but NOT indexed in vector store. "
                "Re-sync when Qdrant is available. Error: %s",
                doc_id, file_path, len(payloads), e
            )

        return len(payloads)

    async def search(
        self,
        query: str,
        limit: int = 3,
        doc_ids: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Executes hybrid retrieval, parent expansion, and aggregation.
        Returns backward-compatible dictionary items enriched with provenance.
        """
        try:
            rag_context: RAGContext = await self.retriever.retrieve(
                query=query,
                doc_ids=doc_ids,
                limit=limit
            )

            formatted_results = []
            for ev in rag_context.evidence:
                formatted_results.append({
                    "content": ev.text,
                    "metadata": {
                        "doc_id": ev.doc_id,
                        "chunk_id": ev.chunk_id,
                        "parent_id": ev.parent_id,
                        "title": ev.title,
                        "filename": ev.filename,
                        "section": ev.section,
                        "section_path": ev.section_path,
                        "variety_specificity": ev.variety_specificity,
                        "source_url": ev.source_url,
                        "page": ev.page,
                        "retrieval_method": ev.retrieval_method,
                        **(ev.metadata or {})
                    },
                    "distance": round(1.0 - max(0.0, min(1.0, ev.score)), 4),
                    "score": ev.score,
                    "source_title": ev.title or f"Tài liệu: {ev.filename}"
                })

            return formatted_results

        except Exception as e:
            logger.error("RAG search failed: %s", str(e), exc_info=True)
            # Fallback to local file scan
            try:
                fallback_results = await self.retriever.fallback_search.search(query, limit=limit)
                return [
                    {
                        "content": r.text,
                        "metadata": r.metadata,
                        "distance": round(1.0 - r.score, 4),
                        "score": r.score,
                        "source_title": r.title
                    }
                    for r in fallback_results
                ]
            except Exception as fe:
                logger.error("Fallback search failed: %s", fe)
                return []
