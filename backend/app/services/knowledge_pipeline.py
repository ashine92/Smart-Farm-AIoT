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
from app.models.enums import EmbeddingStatus, ApprovalStatus, PublicationStatus
from app.rag.ingestion.document_processor import DocumentProcessor
from app.rag.ingestion.vietnamese_normalizer import VietnameseTextNormalizer
from app.rag.pipeline import RAGPipeline
from app.services import knowledge_storage as storage

logger = logging.getLogger(__name__)


class KnowledgePipelineService:
    def __init__(self, rag_pipeline: Optional[RAGPipeline] = None):
        self.doc_processor = DocumentProcessor()
        self.rag_pipeline = rag_pipeline or RAGPipeline()
        self.normalizer = VietnameseTextNormalizer()

    async def process_uploaded_document(
        self, db: AsyncSession, document_id: uuid.UUID
    ) -> None:
        """
        Phase 1: Extraction & Normalization
        Extract text from original file, normalize, and generate Markdown.
        Moves status to PENDING_APPROVAL (ready for Expert review).
        """
        doc = await db.get(KnowledgeDocument, document_id)
        if not doc:
            logger.error(f"Document {document_id} not found.")
            return

        try:
            doc.embedding_status = EmbeddingStatus.PROCESSING
            await db.commit()

            if not doc.original_file_path or not os.path.exists(doc.original_file_path):
                raise FileNotFoundError(f"Original file not found: {doc.original_file_path}")

            # 1. Parse and extract
            parsed_doc = self.doc_processor.parse_file(Path(doc.original_file_path))
            
            if not parsed_doc.text or len(parsed_doc.text.strip()) == 0:
                raise ValueError("Extraction resulted in empty text.")

            # 2. Normalize Vietnamese
            normalized_text = self.normalizer.normalize(parsed_doc.text)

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
                normalized_text
            ]
            markdown_content = "\n".join(frontmatter_lines)
            
            # 4. Save normalized markdown into review storage
            markdown_path = storage.save_normalized_to_review(
                document_id=str(doc.id),
                markdown_content=markdown_content,
            )

            # 4b. Save structured tables if extracted
            if "tables" in parsed_doc.metadata and parsed_doc.metadata["tables"]:
                storage.save_tables_to_review(
                    document_id=str(doc.id),
                    tables_data=parsed_doc.metadata["tables"],
                )

            # 4c. Save structured TOC if extracted
            if "toc" in parsed_doc.metadata and parsed_doc.metadata["toc"]:
                storage.save_toc_to_review(
                    document_id=str(doc.id),
                    toc_data=parsed_doc.metadata["toc"],
                )

            # 4d. Save structured figures if extracted
            if "figures" in parsed_doc.metadata and parsed_doc.metadata["figures"]:
                storage.save_figures_to_review(
                    document_id=str(doc.id),
                    figures_data=parsed_doc.metadata["figures"],
                )

            # 5. Update Database
            doc.normalized_markdown_path = markdown_path
            doc.content_hash = parsed_doc.content_hash
            
            # Transition to review queue
            doc.embedding_status = EmbeddingStatus.COMPLETED  # Phase 1 complete
            doc.approval_status = ApprovalStatus.PENDING_APPROVAL
            doc.error_code = None
            doc.error_message = None
            await db.commit()

        except Exception as e:
            logger.error(f"Failed to process document {document_id}: {e}", exc_info=True)
            doc.embedding_status = EmbeddingStatus.FAILED
            doc.error_code = "EXTRACTION_FAILED"
            doc.error_message = str(e)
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

        # ── Step 1: Promote files to shared Knowledge Base ──
        try:
            shared_original, shared_content = storage.promote_to_shared(
                document_id=str(doc.id),
                original_path=doc.original_file_path,
                normalized_path=doc.normalized_markdown_path,
            )
            # Update paths to point to shared location
            doc.file_path = shared_content  # canonical file_path for indexing
            doc.normalized_markdown_path = shared_content
            await db.commit()
        except Exception as e:
            logger.error(f"Storage promotion failed for {document_id}: {e}", exc_info=True)
            doc.error_code = "STORAGE_PROMOTION_FAILED"
            doc.error_message = str(e)
            doc.publication_status = PublicationStatus.DRAFT
            await db.commit()
            return  # Do NOT proceed to indexing

        # ── Step 2: Index into Qdrant ──
        try:
            doc.embedding_status = EmbeddingStatus.PROCESSING
            await db.commit()

            if not os.path.exists(shared_content):
                raise FileNotFoundError("Shared content.md not found after promotion.")

            metadata = doc.metadata_ or {}
            metadata["title"] = doc.title
            metadata["source_type"] = doc.source_type
            metadata["project_id"] = str(doc.project_id) if doc.project_id else None
            metadata["author_or_organization"] = doc.author_or_organization
            metadata["publication_date"] = doc.publication_date.isoformat() if doc.publication_date else None
            metadata["document_type"] = doc.document_type
            metadata["publisher"] = doc.publisher
            metadata["document_number"] = doc.document_number
            metadata["version"] = doc.version
            metadata["language"] = doc.language
            metadata["source_url"] = doc.source_url
            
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
            
            doc.parser_version = self.doc_processor.PARSER_VERSION
            doc.chunker_version = self.doc_processor.CHUNKER_VERSION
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
            doc.embedding_status = EmbeddingStatus.FAILED
            doc.error_code = "INDEXING_FAILED"
            doc.error_message = str(e)
            doc.publication_status = PublicationStatus.DRAFT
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

        # 2. Delete from Qdrant
        # delete_by_doc_id deletes ALL chunks matching doc_id filter in Qdrant
        qdrant_ok = True
        try:
            await self.rag_pipeline.vector_store.delete_by_doc_id(str(doc.id))
        except Exception as e:
            logger.error(f"Qdrant cleanup failed during hard delete of {document_id}: {e}")
            qdrant_ok = False
            doc.error_code = "QDRANT_DELETE_FAILED"
            doc.error_message = str(e)
            doc.embedding_status = EmbeddingStatus.FAILED
            metadata = dict(doc.metadata_ or {})
            metadata["cleanup_failed"] = True
            doc.metadata_ = metadata
            await db.commit()

        # 3. Delete from Local Fallback Index
        fallback_ok = True
        try:
            if hasattr(self.rag_pipeline.retriever, 'fallback_search'):
                # Call fallback search cleanup if it has such a method
                # Usually fallback index operates on the same shared content, so removing files handles most of it,
                # but if there's a BM25 cache, we clear it.
                if hasattr(self.rag_pipeline.retriever.fallback_search, 'remove_document'):
                    await self.rag_pipeline.retriever.fallback_search.remove_document(str(doc.id))
        except Exception as e:
            logger.error(f"Fallback index cleanup failed during hard delete of {document_id}: {e}")
            fallback_ok = False
            doc.error_code = "FALLBACK_DELETE_FAILED"
            doc.error_message = str(e)
            await db.commit()

        # 4. Remove physical files and remove from knowledge_base/metadata/documents.jsonl
        files_ok = True
        try:
            storage.remove_review_artifacts(str(doc.id))
            storage.remove_shared_artifacts(str(doc.id))
            for path_attr in (doc.original_file_path, doc.normalized_markdown_path, doc.file_path):
                if path_attr:
                    p = Path(path_attr)
                    if p.exists() and p.is_file():
                        p.unlink(missing_ok=True)
            # Automatically remove from documents.jsonl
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
            files_ok = False
            doc.error_code = "STORAGE_DELETE_FAILED"
            doc.error_message = str(e)
            await db.commit()

        # 5. Delete DB Record ONLY if external cleanup succeeded
        if qdrant_ok and fallback_ok and files_ok:
            await db.delete(doc)
            await db.commit()
            logger.info(f"Hard delete completed successfully for {document_id}")
        else:
            raise RuntimeError("Partial hard delete failure. Retained DB record for retry.")
