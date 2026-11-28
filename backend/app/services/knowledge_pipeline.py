import asyncio
import os
import uuid
import logging
from pathlib import Path
from datetime import datetime
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import settings
from app.models.knowledge import KnowledgeDocument, KnowledgeProject
from app.models.enums import EmbeddingStatus, ApprovalStatus, PublicationStatus, TrustTier
from app.rag.ingestion.document_processor import DocumentProcessor
from app.rag.ingestion.vietnamese_normalizer import VietnameseTextNormalizer
from app.rag.pipeline import RAGPipeline
from app.services import knowledge_storage as storage

logger = logging.getLogger(__name__)

# Limit concurrent heavy PDF/DOCX extraction threads to prevent CPU/RAM saturation
_EXTRACTION_SEMAPHORE = asyncio.Semaphore(2)


class KnowledgePipelineService:
    def __init__(self, rag_pipeline: Optional[RAGPipeline] = None):
        self.doc_processor = DocumentProcessor()
        self.rag_pipeline = rag_pipeline or RAGPipeline()
        self.normalizer = VietnameseTextNormalizer()

    @staticmethod
    async def _update_processing_progress(
        db: AsyncSession,
        doc: KnowledgeDocument,
        stage: str,
        progress: int,
        label: str,
        embedding_status: Optional[EmbeddingStatus] = None,
    ) -> None:
        meta = dict(doc.metadata_ or {})
        meta["processing_stage"] = stage
        meta["processing_progress"] = progress
        meta["processing_label"] = label
        meta["processing_updated_at"] = datetime.utcnow().isoformat()
        doc.metadata_ = meta
        if embedding_status is not None:
            doc.embedding_status = embedding_status
        await db.commit()

    async def process_uploaded_document(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> None:
        """
        Phase 1: Extraction & Normalization
        Extract text from original file, normalize, and generate Markdown.
        Runs CPU-intensive parsing in a background thread so the event loop never freezes.
        Moves status to PENDING_APPROVAL (ready for Expert review).
        """
        doc = await db.get(KnowledgeDocument, document_id)
        if not doc:
            logger.error(f"Document {document_id} not found.")
            return

        try:
            await self._update_processing_progress(
                db,
                doc,
                stage="QUEUED",
                progress=15,
                label="Đang chờ đến lượt trích xuất tài liệu...",
                embedding_status=EmbeddingStatus.PROCESSING,
            )

            async with _EXTRACTION_SEMAPHORE:
                if not doc.original_file_path or not os.path.exists(doc.original_file_path):
                    raise FileNotFoundError(f"Original file not found: {doc.original_file_path}")

                await self._update_processing_progress(
                    db,
                    doc,
                    stage="EXTRACTING",
                    progress=40,
                    label="Đang trích xuất văn bản, bảng biểu & hình ảnh...",
                    embedding_status=EmbeddingStatus.PROCESSING,
                )

                # 1. Parse and extract in a worker thread to avoid blocking FastAPI event loop
                parsed_doc = await asyncio.to_thread(
                    self.doc_processor.parse_file, Path(doc.original_file_path)
                )

                if not parsed_doc.text or len(parsed_doc.text.strip()) == 0:
                    raise ValueError("Extraction resulted in empty text.")

                await self._update_processing_progress(
                    db,
                    doc,
                    stage="NORMALIZING",
                    progress=75,
                    label="Đang chuẩn hóa tiếng Việt & tạo cấu trúc Markdown...",
                )

                # 2. Normalize Vietnamese in worker thread
                normalized_text = await asyncio.to_thread(
                    self.normalizer.normalize, parsed_doc.text
                )

                # 3. Generate Canonical Markdown with metadata frontmatter
                frontmatter_lines = [
                    "---",
                    f"document_id: {str(doc.id)}",
                    f"title: {doc.title}",
                    f"author: {doc.author_or_organization or ''}",
                    f"publication_date: {doc.publication_date.isoformat() if doc.publication_date else ''}",
                    f"document_type: {doc.document_type or ''}",
                    f"original_file: {Path(doc.original_file_path).name}",
                    "---",
                    "",
                    normalized_text,
                ]
                markdown_content = "\n".join(frontmatter_lines)

                await self._update_processing_progress(
                    db,
                    doc,
                    stage="SAVING_ARTIFACTS",
                    progress=90,
                    label="Đang lưu bản chuẩn hóa Markdown & dữ liệu bảng/hình...",
                )

                # 4. Save normalized markdown and structured artifacts in worker thread
                markdown_path = await asyncio.to_thread(
                    storage.save_normalized_to_review,
                    str(doc.id),
                    markdown_content,
                )

                if "tables" in parsed_doc.metadata and parsed_doc.metadata["tables"]:
                    await asyncio.to_thread(
                        storage.save_tables_to_review,
                        str(doc.id),
                        parsed_doc.metadata["tables"],
                    )

                if "toc" in parsed_doc.metadata and parsed_doc.metadata["toc"]:
                    await asyncio.to_thread(
                        storage.save_toc_to_review,
                        str(doc.id),
                        parsed_doc.metadata["toc"],
                    )

                if "figures" in parsed_doc.metadata and parsed_doc.metadata["figures"]:
                    await asyncio.to_thread(
                        storage.save_figures_to_review,
                        str(doc.id),
                        parsed_doc.metadata["figures"],
                    )

                # 5. Pre-calculate structure-aware chunk count so outer UI list matches Chunk Detail view immediately
                try:
                    from app.rag.ingestion.chunking import StructureAwareChunker
                    chunker = StructureAwareChunker(max_chunk_size=800, min_chunk_size=150)
                    preview_chunks = await asyncio.to_thread(chunker.chunk, markdown_content)
                    doc.chunk_count = len(preview_chunks)
                except Exception as chunk_err:
                    logger.warning("Could not pre-calculate chunk count for %s: %s", doc.id, chunk_err)

                # 6. Update Database
                doc.normalized_markdown_path = markdown_path
                doc.content_hash = parsed_doc.content_hash

                # Transition to review queue
                doc.embedding_status = EmbeddingStatus.COMPLETED  # Phase 1 complete
                doc.approval_status = ApprovalStatus.PENDING_APPROVAL
                doc.error_code = None
                doc.error_message = None

                meta = dict(doc.metadata_ or {})
                meta["processing_stage"] = "READY_FOR_REVIEW"
                meta["processing_progress"] = 100
                meta["processing_label"] = "Hoàn tất xử lý • Đang chờ chuyên gia phê duyệt"
                meta["processing_updated_at"] = datetime.utcnow().isoformat()
                doc.metadata_ = meta
                await db.commit()

        except Exception as e:
            logger.error(f"Failed to process document {document_id}: {e}", exc_info=True)
            doc.embedding_status = EmbeddingStatus.FAILED
            doc.error_code = "EXTRACTION_FAILED"
            doc.error_message = str(e)
            meta = dict(doc.metadata_ or {})
            meta["processing_stage"] = "FAILED"
            meta["processing_progress"] = 100
            meta["processing_label"] = f"Lỗi xử lý: {str(e)}"
            meta["processing_updated_at"] = datetime.utcnow().isoformat()
            doc.metadata_ = meta
            await db.commit()


    async def publish_approved_document(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> None:
        """
        Phase 2: Storage Promotion → Indexing → Publication

        Only called when Expert APPROVES.
        1. Promote artifacts from review storage to shared knowledge_base/
        2. Read the canonical Markdown from shared location
        3. Chunk + embed → Qdrant
        4. Mark as PUBLISHED
        """
        doc = await db.get(KnowledgeDocument, document_id)
        if not doc:
            return

        if doc.approval_status != ApprovalStatus.APPROVED:
            raise ValueError("Document must be APPROVED before publishing.")

        # Immediately mark as PUBLISHED and promote to GOLD_VERIFIED once approved by AGRICULTURAL_EXPERT
        doc.publication_status = PublicationStatus.PUBLISHED
        doc.trust_tier = TrustTier.GOLD_VERIFIED.value
        doc.published_at = doc.published_at or datetime.utcnow()
        meta_init = dict(doc.metadata_ or {})
        meta_init["processing_stage"] = "PUBLISHED"
        meta_init["processing_progress"] = 100
        meta_init["processing_label"] = "Đã thẩm định"
        doc.metadata_ = meta_init
        await db.commit()

        # ── Step 0: Version Superseding & Vector Tombstoning (TimelyRAG & TG-RAG) ──
        try:
            await self._supersede_older_versions(db, doc)
        except Exception as sup_err:
            logger.warning(f"Failed to process version superseding for {document_id}: {sup_err}", exc_info=True)

        # Check if chunks are already indexed in PostgreSQL
        from sqlalchemy import select, func
        from app.models.knowledge import KnowledgeChunk
        chunk_cnt_res = await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == doc.id)
        )
        existing_chunks = chunk_cnt_res.scalar() or 0

        # ── Step 1: Promote files to shared Knowledge Base ──
        shared_content = doc.normalized_markdown_path or doc.file_path
        already_promoted_md = Path(settings.knowledge_base_dir).resolve() / "documents" / str(doc.id) / "content.md"
        try:
            if already_promoted_md.exists():
                shared_content = str(already_promoted_md)
                doc.file_path = shared_content
                doc.normalized_markdown_path = shared_content
                await db.commit()
            elif doc.original_file_path and doc.normalized_markdown_path:
                _, shared_content = storage.promote_to_shared(
                    document_id=str(doc.id),
                    original_path=doc.original_file_path,
                    normalized_path=doc.normalized_markdown_path,
                )
                doc.file_path = shared_content
                doc.normalized_markdown_path = shared_content
                await db.commit()
        except Exception as e:
            if existing_chunks > 0:
                logger.info("Document %s already has %d chunks; keeping PUBLISHED status.", document_id, existing_chunks)
                doc.chunk_count = existing_chunks
                doc.embedding_status = EmbeddingStatus.COMPLETED
                doc.publication_status = PublicationStatus.PUBLISHED
                doc.error_code = None
                doc.error_message = None
                await db.commit()
                return
            logger.error(f"Storage promotion failed for {document_id}: {e}", exc_info=True)
            doc.error_code = "STORAGE_PROMOTION_FAILED"
            doc.error_message = str(e)
            await db.commit()
            return

        # ── Step 2: Index into Qdrant ──
        try:
            if existing_chunks > 0 and (not shared_content or not os.path.exists(shared_content)):
                doc.chunk_count = existing_chunks
                doc.embedding_status = EmbeddingStatus.COMPLETED
                doc.publication_status = PublicationStatus.PUBLISHED
                doc.indexed_at = doc.indexed_at or datetime.utcnow()
                doc.error_code = None
                doc.error_message = None
                await db.commit()
                return

            doc.embedding_status = EmbeddingStatus.PROCESSING
            await db.commit()

            if not shared_content or not os.path.exists(shared_content):
                raise FileNotFoundError("Shared content.md not found after promotion.")

            # Ensure shared content.md has all HTML tables and <sub>/<sup> artifacts cleaned before chunking & embedding into Qdrant
            try:
                raw_shared = Path(shared_content).read_text(encoding="utf-8", errors="ignore")
                if "<table" in raw_shared.lower() or "<sub" in raw_shared.lower() or "<sup" in raw_shared.lower():
                    cleaned_shared = self.normalizer.normalize(raw_shared)
                    Path(shared_content).write_text(cleaned_shared, encoding="utf-8")
            except Exception as norm_err:
                logger.debug("Shared content cleanup skipped for %s: %s", document_id, norm_err)

            metadata = dict(doc.metadata_ or {})
            metadata["title"] = doc.title
            metadata["source_type"] = doc.source_type.value if hasattr(doc.source_type, "value") else str(doc.source_type or "")
            metadata["project_id"] = str(doc.project_id) if doc.project_id else None
            metadata["author_or_organization"] = doc.author_or_organization
            metadata["publication_date"] = doc.publication_date.isoformat() if doc.publication_date else None
            metadata["document_type"] = doc.document_type.value if hasattr(doc.document_type, "value") else str(doc.document_type or "")
            metadata["publisher"] = doc.publisher
            metadata["document_number"] = doc.document_number
            metadata["version"] = doc.version
            metadata["language"] = doc.language
            metadata["source_url"] = doc.source_url
            metadata["trust_tier"] = doc.trust_tier or TrustTier.GOLD_VERIFIED.value
            metadata["supersedes_document_id"] = str(doc.supersedes_document_id) if doc.supersedes_document_id else None
            
            chunks_created = await self.rag_pipeline.ingest_document(
                file_path=shared_content,
                doc_id=str(doc.id),
                metadata=metadata
            )

            doc.chunk_count = chunks_created
            doc.embedding_status = EmbeddingStatus.COMPLETED
            doc.publication_status = PublicationStatus.PUBLISHED
            doc.published_at = datetime.utcnow()
            doc.indexed_at = datetime.utcnow()
            
            doc.parser_version = (self.doc_processor.PARSER_VERSION or "")[:20]
            doc.chunker_version = (self.doc_processor.CHUNKER_VERSION or "")[:20]
            doc.error_code = None
            doc.error_message = None

            # ── Step 3: Automatically synchronize knowledge_base/metadata/documents.jsonl ──
            try:
                registry = storage.get_document_registry()
                shared_doc_dir = Path(shared_content).parent
                doc_meta = dict(doc.metadata_ or {})
                reg_entry = registry.upsert_approved_document(
                    doc_uuid=str(doc.id),
                    title=doc.title,
                    shared_dir=shared_doc_dir,
                    author=doc.author_or_organization,
                    publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                    document_type=str(doc.document_type.value if hasattr(doc.document_type, "value") else (doc.document_type or "")),
                    language=doc.language,
                    domain=doc_meta.get("domains") or doc_meta.get("domain"),
                    crop=doc_meta.get("crop"),
                    disease=doc_meta.get("disease"),
                    pest=doc_meta.get("pest"),
                    tags=doc_meta.get("tags"),
                    reviewer=str(doc.reviewed_by_user_id) if doc.reviewed_by_user_id else "agricultural_expert",
                    review_note=doc.review_note,
                    chunk_count=chunks_created,
                    status="INDEXED",
                )
                doc_meta["document_id"] = reg_entry.get("document_id")
                doc.metadata_ = doc_meta
                logger.info(
                    "Synchronized approved document %s (%s) into documents.jsonl",
                    doc.id,
                    reg_entry.get("document_id"),
                )
            except Exception as reg_err:
                logger.error(f"Failed to sync documents.jsonl on approval for {document_id}: {reg_err}", exc_info=True)
            
            await db.commit()

        except Exception as e:
            logger.error(f"Failed to publish document {document_id}: {e}", exc_info=True)
            await db.rollback()
            doc = await db.get(KnowledgeDocument, document_id)
            if doc:
                if existing_chunks > 0:
                    doc.chunk_count = existing_chunks
                    doc.embedding_status = EmbeddingStatus.COMPLETED
                    doc.publication_status = PublicationStatus.PUBLISHED
                    doc.error_code = None
                    doc.error_message = None
                else:
                    doc.embedding_status = EmbeddingStatus.FAILED
                    doc.error_code = "INDEXING_FAILED"
                    doc.error_message = str(e)[:250]
                await db.commit()

    async def _supersede_older_versions(
        self, db: AsyncSession, new_doc: KnowledgeDocument
    ) -> None:
        """
        TimelyRAG / Vector Tombstoning mechanism:
        When a new document is approved and published, automatically supersede and
        purge Qdrant vectors for any older document it replaces (either explicitly linked
        via supersedes_document_id or sharing the same document_number with an older publication_date).
        """
        from sqlalchemy import delete, func
        from app.models.knowledge import KnowledgeChunk

        docs_to_supersede: list[KnowledgeDocument] = []

        # 1. Explicit superseding relationship
        if new_doc.supersedes_document_id and new_doc.supersedes_document_id != new_doc.id:
            explicit_old = await db.get(KnowledgeDocument, new_doc.supersedes_document_id)
            if explicit_old and not explicit_old.is_superseded:
                docs_to_supersede.append(explicit_old)

        # 2. Implicit superseding by matching document_number (if document_number is specified)
        if new_doc.document_number and new_doc.document_number.strip():
            norm_num = new_doc.document_number.strip().lower()
            stmt = select(KnowledgeDocument).where(
                KnowledgeDocument.id != new_doc.id,
                KnowledgeDocument.is_active == True,
                KnowledgeDocument.is_superseded == False,
                func.lower(KnowledgeDocument.document_number) == norm_num,
            )
            res = await db.execute(stmt)
            matching_docs = res.scalars().all()
            for cand in matching_docs:
                if any(d.id == cand.id for d in docs_to_supersede):
                    continue
                # Supersede if candidate has an older or equal publication date
                if not new_doc.publication_date or not cand.publication_date or cand.publication_date <= new_doc.publication_date:
                    docs_to_supersede.append(cand)

        if not docs_to_supersede:
            return

        new_meta = dict(new_doc.metadata_ or {})
        superseded_titles = []

        for old_doc in docs_to_supersede:
            old_doc.is_superseded = True
            old_doc.publication_status = PublicationStatus.SUPERSEDED
            old_meta = dict(old_doc.metadata_ or {})
            old_meta["superseded_by_id"] = str(new_doc.id)
            old_meta["superseded_by_title"] = new_doc.title
            old_meta["superseded_by_date"] = (
                new_doc.publication_date.isoformat() if new_doc.publication_date else datetime.utcnow().date().isoformat()
            )
            old_meta["superseded_at"] = datetime.utcnow().isoformat()
            old_doc.metadata_ = old_meta
            superseded_titles.append(old_doc.title)

            if not new_doc.supersedes_document_id:
                new_doc.supersedes_document_id = old_doc.id

            # Purge vectors of superseded document from Qdrant so RAG never retrieves outdated knowledge
            try:
                await self.rag_pipeline.vector_store.delete_by_doc_id(str(old_doc.id))
                logger.info(f"Tombstoned & purged Qdrant vectors for superseded document {old_doc.id} ('{old_doc.title}')")
            except Exception as q_err:
                logger.warning(f"Could not purge Qdrant vectors for superseded document {old_doc.id}: {q_err}")

            # Remove from local fallback search index if present
            try:
                if hasattr(self.rag_pipeline.retriever, "fallback_search") and hasattr(
                    self.rag_pipeline.retriever.fallback_search, "remove_document"
                ):
                    await self.rag_pipeline.retriever.fallback_search.remove_document(str(old_doc.id))
            except Exception:
                pass

        new_meta["supersedes_title"] = ", ".join(superseded_titles)
        new_meta["superseded_doc_ids"] = [str(d.id) for d in docs_to_supersede]
        new_doc.metadata_ = new_meta
        await db.commit()

    async def hard_delete_document(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> None:
        """
        Hard Delete Pipeline:
        Completely eradicate a document from all storage systems.
        1. Soft-delete immediately to remove from search.
        2. Delete from Qdrant (all generations).
        3. Delete from Local Fallback Index (if exists).
        4. Delete physical files (review + shared).
        5. Hard delete DB record.
        """
        doc = await db.get(KnowledgeDocument, document_id)
        if not doc:
            raise ValueError(f"Document {document_id} not found in database.")

        # 1. Soft-delete in DB first to ensure it disappears from Search immediately
        doc.is_active = False
        await db.commit()

        # 1b. Delete all chunks from PostgreSQL knowledge_chunks
        try:
            from sqlalchemy import delete
            from app.models.knowledge import KnowledgeChunk
            await db.execute(delete(KnowledgeChunk).where(KnowledgeChunk.document_id == doc.id))
            await db.commit()
        except Exception as chunk_err:
            logger.error(f"PostgreSQL chunk cleanup failed during hard delete of {document_id}: {chunk_err}")

        # 2. Delete from Qdrant
        # delete_by_doc_id deletes ALL chunks matching doc_id filter in Qdrant
        try:
            await self.rag_pipeline.vector_store.delete_by_doc_id(str(doc.id))
        except Exception as e:
            logger.error(f"Qdrant cleanup failed during hard delete of {document_id}: {e}")

        # 3. Delete from Local Fallback Index
        try:
            if hasattr(self.rag_pipeline.retriever, 'fallback_search'):
                if hasattr(self.rag_pipeline.retriever.fallback_search, 'remove_document'):
                    await self.rag_pipeline.retriever.fallback_search.remove_document(str(doc.id))
        except Exception as e:
            logger.error(f"Fallback index cleanup failed during hard delete of {document_id}: {e}")

        # 4. Remove physical files and remove from knowledge_base/metadata/documents.jsonl
        try:
            storage.remove_review_artifacts(str(doc.id))
            storage.remove_shared_artifacts(str(doc.id))
            for path_attr in (doc.original_file_path, doc.normalized_markdown_path, doc.file_path):
                if path_attr:
                    p = Path(path_attr)
                    if p.exists() and p.is_file():
                        p.unlink(missing_ok=True)
            try:
                registry = storage.get_document_registry()
                removed_entry = registry.remove_document_by_uuid_or_id(str(doc.id))
                if not removed_entry and doc.metadata_ and doc.metadata_.get("document_id"):
                    registry.remove_document_by_uuid_or_id(str(doc.metadata_["document_id"]))
                logger.info(f"Removed document {document_id} from documents.jsonl")
            except Exception as reg_err:
                logger.error(f"Failed to remove {document_id} from documents.jsonl: {reg_err}")
        except Exception as e:
            logger.error(f"Filesystem cleanup failed during hard delete of {document_id}: {e}")

        # 5. Permanently delete DB Record and metadata
        await db.delete(doc)
        await db.commit()
        logger.info(f"Hard delete completed successfully for {document_id}")
