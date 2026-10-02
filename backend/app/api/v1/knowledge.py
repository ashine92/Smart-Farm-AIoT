"""
Knowledge Base and RAG API endpoints.
Files are managed directly from the /knowledge_base directory in the source code.
Integrates Qdrant, BGE-M3, and PostgreSQL knowledge_chunks metadata.
"""

import hashlib
import logging
import os
from pathlib import Path
from typing import Any, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db
from app.core.permissions import require_permission
from app.core.database import get_session_context
from app.models.user import User
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from app.schemas.knowledge import KnowledgeProjectOut, KnowledgeDocumentOut, KnowledgeChunkOut
from app.models.enums import KnowledgeSourceType, EmbeddingStatus, ApprovalStatus
from app.agents.rag import RAGPipeline
from app.rag.document_processor import DocumentProcessor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge", tags=["knowledge"])

_rag_pipeline_instance: Optional[RAGPipeline] = None


def get_rag_pipeline() -> RAGPipeline:
    global _rag_pipeline_instance
    if _rag_pipeline_instance is None:
        _rag_pipeline_instance = RAGPipeline()
    return _rag_pipeline_instance


def get_knowledge_base_dir() -> Path:
    """Locate the root knowledge_base directory reliably across environments."""
    current_file = Path(__file__).resolve()
    possible_paths = [
        # Docker container mount point (highest priority)
        Path("/knowledge_base"),
        # Project root relative to backend/app/api/v1/knowledge.py
        current_file.parents[4] / "knowledge_base",
        current_file.parents[3] / "knowledge_base",
        # CWD-based fallback (local dev)
        Path.cwd() / "knowledge_base",
        Path.cwd().parent / "knowledge_base",
    ]
    for p in possible_paths:
        if p.exists() and p.is_dir():
            logger.info("Found knowledge_base at: %s", p)
            return p
    logger.warning("knowledge_base directory not found in any expected location!")
    return current_file.parents[4] / "knowledge_base"


async def sync_knowledge_base_from_disk(
    db: AsyncSession,
    user_id: Optional[uuid.UUID] = None
) -> List[KnowledgeProject]:
    """
    Scans the knowledge_base directory on disk, creates/updates KnowledgeProject and 
    KnowledgeDocument records, chunks and indexes them into Qdrant.
    """
    import json
    import yaml

    base_dir = get_knowledge_base_dir()
    logger.info("Scanning knowledge base directory at: %s", base_dir)

    if not base_dir.exists():
        logger.warning("Knowledge base directory does not exist: %s", base_dir)
        return []

    pipeline = get_rag_pipeline()
    current_proc_version = pipeline.doc_processor.get_processing_version()

    # Get all existing projects from DB
    stmt = select(KnowledgeProject).options(selectinload(KnowledgeProject.documents))
    res = await db.execute(stmt)
    existing_projects = {p.name: p for p in res.scalars().all()}

    # 1. Load Taxonomy to create projects
    taxonomy_path = base_dir / "taxonomy" / "taxonomy.yaml"
    domains = {}
    if taxonomy_path.exists():
        try:
            with open(taxonomy_path, "r", encoding="utf-8") as f:
                taxonomy_data = yaml.safe_load(f)
                domains = taxonomy_data.get("domain", {})
        except Exception as e:
            logger.error("Error reading taxonomy.yaml: %s", e)

    # Ensure projects exist for all domains
    for domain_key, domain_info in domains.items():
        proj_name = domain_info.get("name", domain_key.replace("_", " ").title())
        if proj_name not in existing_projects:
            project = KnowledgeProject(
                name=proj_name,
                description=f"Tài liệu chuyên đề {proj_name}",
                tags=[domain_key],
                created_by=user_id
            )
            db.add(project)
            existing_projects[proj_name] = project
            
    # Add a fallback project
    if "Chưa phân loại" not in existing_projects:
        uncategorized_proj = KnowledgeProject(
            name="Chưa phân loại",
            description="Tài liệu chưa được phân loại vào chuyên đề cụ thể",
            tags=[],
            created_by=user_id
        )
        db.add(uncategorized_proj)
        existing_projects["Chưa phân loại"] = uncategorized_proj

    await db.flush()

    # 2. Load Documents Metadata
    metadata_path = base_dir / "metadata" / "documents.jsonl"
    doc_metadata = {}
    if metadata_path.exists():
        try:
            with open(metadata_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        data = json.loads(line)
                        doc_id = data.get("document_id")
                        if doc_id:
                            doc_metadata[doc_id] = data
        except Exception as e:
            logger.error("Error reading documents.jsonl: %s", e)

    # 3. Scan for curated markdown files
    curated_dir = base_dir / "03_curated" / "markdown"
    if not curated_dir.exists():
        logger.warning("Curated directory does not exist: %s", curated_dir)
        files = []
    else:
        files = [f for f in curated_dir.iterdir() if f.is_file() and f.suffix.lower() == ".md"]

    # We need all existing docs globally to check for updates
    all_docs_stmt = select(KnowledgeDocument)
    all_docs_res = await db.execute(all_docs_stmt)
    existing_docs = {d.file_path: d for d in all_docs_res.scalars().all()}

    for file_path in files:
        try:
            content_bytes = file_path.read_bytes()
            content_hash = hashlib.sha256(content_bytes).hexdigest()
            size_bytes = len(content_bytes)
        except Exception as e:
            logger.error("Error reading file %s: %s", file_path, e)
            continue

        doc_id = file_path.stem  # e.g., "DOC-001"
        meta = doc_metadata.get(doc_id, {})
        
        # Use title from metadata if available, otherwise filename
        doc_title = meta.get("title", file_path.name)
        
        # Determine project
        domain_list = [d.strip() for d in meta.get("domain", [])]
        target_proj_name = "Chưa phân loại"
        if domain_list:
            first_domain = domain_list[0]
            if first_domain in domains:
                target_proj_name = domains[first_domain].get("name", target_proj_name)
        
        project = existing_projects.get(target_proj_name, existing_projects["Chưa phân loại"])
        
        rel_path = f"/knowledge_base/03_curated/markdown/{file_path.name}"
        
        target_doc = existing_docs.get(rel_path)
        needs_indexing = False

        if not target_doc:
            target_doc = KnowledgeDocument(
                title=doc_title,
                source_type=KnowledgeSourceType.FILE,
                file_path=rel_path,
                content_hash=content_hash,
                chunk_count=0,
                project_id=project.id,
                embedding_status=EmbeddingStatus.PENDING,
                description=meta.get("title", f"Tài liệu {doc_title} ({size_bytes} bytes)"),
                approval_status=ApprovalStatus.DRAFT,
                metadata_={
                    "document_id": doc_id,
                    "filename": file_path.name,
                    "size_bytes": size_bytes,
                    "extension": file_path.suffix.lower(),
                    "tags": meta.get("tags", []),
                    "domains": domain_list,
                    "crop": meta.get("crop", []),
                    "disease": meta.get("disease", []),
                    "pest": meta.get("pest", []),
                    "document_type": meta.get("document_type", [])
                }
            )
            db.add(target_doc)
            await db.flush()
            needs_indexing = True
        else:
            # Update title and metadata if changed
            target_doc.title = doc_title
            target_doc.metadata_["domains"] = domain_list
            target_doc.metadata_["tags"] = meta.get("tags", [])
            target_doc.project_id = project.id
            
            if (
                target_doc.content_hash != content_hash
                or target_doc.processing_version != current_proc_version
                or target_doc.embedding_status != EmbeddingStatus.COMPLETED
            ):
                target_doc.content_hash = content_hash
                target_doc.embedding_status = EmbeddingStatus.PENDING
                needs_indexing = True

        # Ingest into Qdrant & create chunk records
        if needs_indexing and target_doc:
            try:
                num_chunks = await pipeline.ingest_document(
                    file_path=str(file_path),
                    doc_id=str(target_doc.id),
                    metadata={
                        "title": doc_title,
                        "project_id": str(project.id)
                    }
                )
                target_doc.chunk_count = num_chunks
                target_doc.embedding_status = EmbeddingStatus.COMPLETED
                target_doc.processing_version = current_proc_version
                target_doc.embedding_model = settings.embedding_model
                target_doc.chunker_version = settings.chunking_strategy
                target_doc.parser_version = DocumentProcessor.PARSER_VERSION
            except Exception as ie:
                logger.error("Failed to index document %s into Qdrant: %s", file_path, ie)
                target_doc.embedding_status = EmbeddingStatus.FAILED

    # ---------------------------------------------------------
    # CLEANUP PHASE: Remove documents that no longer exist on disk
    # ---------------------------------------------------------
    all_docs_stmt = select(KnowledgeDocument)
    all_docs_res = await db.execute(all_docs_stmt)
    all_docs = all_docs_res.scalars().all()
    
    for doc in all_docs:
        parts = doc.file_path.split("/knowledge_base/")
        if len(parts) == 2:
            disk_path = base_dir / parts[1]
            if not disk_path.exists():
                logger.info("Document '%s' not found on disk, deleting from DB and Qdrant...", doc.title)
                try:
                    await pipeline.vector_store.delete_by_doc_id(str(doc.id))
                except Exception as e:
                    logger.error("Failed to delete document '%s' from Qdrant: %s", doc.title, e)
                
                try:
                    await db.delete(doc)
                except Exception as e:
                    logger.error("Failed to delete document '%s' from DB: %s", doc.title, e)

    await db.commit()
    db.expire_all()

    # ---------------------------------------------------------
    # CLEANUP PHASE 2: Remove empty legacy projects
    # ---------------------------------------------------------
    # Delete projects that have 0 documents AND are not in our taxonomy
    valid_project_names = set([d.get("name", k.replace("_", " ").title()) for k, d in domains.items()])
    valid_project_names.add("Chưa phân loại")
    
    empty_projects_stmt = select(KnowledgeProject).options(selectinload(KnowledgeProject.documents))
    empty_projects_res = await db.execute(empty_projects_stmt)
    for p in empty_projects_res.scalars().all():
        if len(p.documents) == 0 and p.name not in valid_project_names:
            logger.info("Deleting empty legacy project '%s'", p.name)
            await db.delete(p)

    await db.commit()
    db.expire_all()

    # Re-query all projects with fresh documents
    stmt = select(KnowledgeProject).options(selectinload(KnowledgeProject.documents))
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/projects", response_model=List[KnowledgeProjectOut])
async def list_projects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """List all knowledge projects, automatically syncing from /knowledge_base directory if empty."""
    stmt = select(KnowledgeProject).options(selectinload(KnowledgeProject.documents)).offset(skip).limit(limit)
    result = await db.execute(stmt)
    projects = result.scalars().all()

    if not projects and skip == 0:
        projects = await sync_knowledge_base_from_disk(db, current_user.id)

    return projects


async def _run_sync_knowledge_background(user_id: uuid.UUID):
    try:
        async with get_session_context() as db:
            await sync_knowledge_base_from_disk(db, user_id)
            logger.info("Background knowledge sync completed successfully.")
    except Exception as e:
        logger.error("Background knowledge sync failed: %s", e, exc_info=True)


@router.post("/sync")
async def sync_knowledge(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_permission("kb.create")),
) -> Any:
    """Manually trigger a sync and indexing of all documents from the /knowledge_base directory on disk (runs in background)."""
    background_tasks.add_task(_run_sync_knowledge_background, current_user.id)
    return {"message": "Quá trình đồng bộ đang chạy ngầm...", "status": "processing"}


@router.get("/documents", response_model=List[KnowledgeDocumentOut])
async def list_all_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """List all available documents across all projects for easy selective RAG."""
    await list_projects(db=db, current_user=current_user)
    result = await db.execute(select(KnowledgeDocument))
    return result.scalars().all()


@router.get("/documents/{document_id}/chunks", response_model=List[KnowledgeChunkOut])
async def list_document_chunks(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """List granular chunks and headings for a specific document."""
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.document_id == document_id).order_by(KnowledgeChunk.chunk_index)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/projects/{project_id}", response_model=KnowledgeProjectOut)
async def get_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Get project details and its documents."""
    result = await db.execute(
        select(KnowledgeProject)
        .options(selectinload(KnowledgeProject.documents))
        .filter(KnowledgeProject.id == project_id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("/projects/{project_id}/documents")
async def upload_document_disabled(project_id: uuid.UUID) -> Any:
    """Upload endpoint has been disabled in favor of direct source code management."""
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Tính năng upload tài liệu từ giao diện đã được chuyển sang quản lý thủ công qua thư mục /knowledge_base/ trong source code."
    )


from pydantic import BaseModel

class ApprovalStatusUpdate(BaseModel):
    status: ApprovalStatus

@router.patch("/documents/{document_id}/approval", response_model=KnowledgeDocumentOut)
async def update_document_approval(
    document_id: uuid.UUID,
    body: ApprovalStatusUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.approve")),
) -> Any:
    """Update approval status of a document."""
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    doc.approval_status = body.status
    await db.commit()
    await db.refresh(doc)
    return doc
