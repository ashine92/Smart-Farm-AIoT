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

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from app.schemas.knowledge import KnowledgeProjectOut, KnowledgeDocumentOut, KnowledgeChunkOut
from app.models.enums import KnowledgeSourceType, EmbeddingStatus
from app.agents.rag import RAGPipeline
from app.rag.document_processor import DocumentProcessor

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/knowledge", tags=["knowledge"])

CATEGORY_METADATA = {
    "diseases": {
        "name": "Bệnh hại & Sâu bệnh (Diseases & Symptoms)",
        "description": "Tài liệu nhận diện các loại bệnh hại (bệnh héo Wilt, thối tim, nấm Phytophthora...) và phác đồ điều trị.",
        "tags": ["bệnh hại", "wilt", "phytophthora", "thối tim", "nấm bệnh"]
    },
    "fertilizer": {
        "name": "Dinh dưỡng & Phân bón (Fertilizer & Nutrition)",
        "description": "Hướng dẫn công thức bón phân NPK, trung vi lượng, quản lý dinh dưỡng theo từng giai đoạn phát triển.",
        "tags": ["phân bón", "npk", "dinh dưỡng", "kali", "vi lượng"]
    },
    "irrigation": {
        "name": "Kỹ thuật Tưới tiêu (Irrigation Management)",
        "description": "Kỹ thuật tưới nhỏ giọt, quản lý độ ẩm đất và tối ưu lịch tưới theo nhu cầu cây trồng.",
        "tags": ["tưới tiêu", "độ ẩm", "nhỏ giọt", "ec", "ph"]
    },
    "lettuce_cultivation": {
        "name": "Canh tác Rau xà lách (Lettuce Cultivation)",
        "description": "Quy trình kỹ thuật gieo trồng, chăm sóc và thu hoạch rau xà lách thủy canh / thổ canh.",
        "tags": ["xà lách", "canh tác", "thủy canh", "thu hoạch"]
    },
    "pest_management": {
        "name": "Quản lý Côn trùng & Sâu hại (Pest Management)",
        "description": "Biện pháp phòng trừ sâu hại tổng hợp IPM, bẫy dính sinh học và kiểm soát dịch hại an toàn.",
        "tags": ["sâu hại", "rệp sáp", "bọ trĩ", "ipm", "sinh học"]
    },
    "cultivation": {
        "name": "Quy trình Canh tác Dứa MD2 (Pineapple Cultivation)",
        "description": "Kỹ thuật chuẩn bị đất, mật độ trồng, xử lý ra hoa trái vụ và chăm sóc dứa MD2 tiêu chuẩn GlobalGAP.",
        "tags": ["dứa md2", "canh tác", "xử lý ra hoa", "globalgap", "nông nghiệp"]
    },
    "regulations": {
        "name": "Tiêu chuẩn & Quy định VietGAP/GlobalGAP",
        "description": "Quy chuẩn an toàn thực phẩm, tiêu chuẩn VietGAP/GlobalGAP và hồ sơ truy xuất nguồn gốc nông sản.",
        "tags": ["vietgap", "globalgap", "quy chuẩn", "an toàn thực phẩm", "truy xuất"]
    },
}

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

    subdirs = [d for d in base_dir.iterdir() if d.is_dir() and d.name != "uploads" and not d.name.startswith(".")]

    for folder in subdirs:
        folder_key = folder.name.lower()
        meta = CATEGORY_METADATA.get(folder_key, {
            "name": folder.name.replace("_", " ").title(),
            "description": f"Tài liệu chuyên đề {folder.name}",
            "tags": [folder.name]
        })

        proj_name = meta["name"]
        project = existing_projects.get(proj_name)

        if not project:
            project = KnowledgeProject(
                name=proj_name,
                description=meta["description"],
                tags=meta.get("tags", []),
                created_by=user_id
            )
            db.add(project)
            await db.flush()
            existing_projects[proj_name] = project

        doc_stmt = select(KnowledgeDocument).where(KnowledgeDocument.project_id == project.id)
        doc_res = await db.execute(doc_stmt)
        existing_docs = {d.title: d for d in doc_res.scalars().all()}

        allowed_exts = {".md", ".txt", ".pdf"}
        files = [f for f in folder.iterdir() if f.is_file() and f.suffix.lower() in allowed_exts]

        for file_path in files:
            try:
                content_bytes = file_path.read_bytes()
                content_hash = hashlib.sha256(content_bytes).hexdigest()
                size_bytes = len(content_bytes)
            except Exception as e:
                logger.error("Error reading file %s: %s", file_path, e)
                content_hash = None
                size_bytes = 0

            rel_path = f"/knowledge_base/{folder.name}/{file_path.name}"
            doc_title = file_path.name

            target_doc: Optional[KnowledgeDocument] = None
            needs_indexing = False

            if doc_title not in existing_docs:
                target_doc = KnowledgeDocument(
                    title=doc_title,
                    source_type=KnowledgeSourceType.FILE,
                    file_path=rel_path,
                    content_hash=content_hash,
                    chunk_count=0,
                    project_id=project.id,
                    embedding_status=EmbeddingStatus.PENDING,
                    description=f"Tài liệu {doc_title} ({size_bytes} bytes) trong chuyên mục {folder.name}",
                    metadata_={
                        "folder": folder.name,
                        "filename": doc_title,
                        "size_bytes": size_bytes,
                        "extension": file_path.suffix.lower()
                    }
                )
                db.add(target_doc)
                await db.flush()
                needs_indexing = True
            else:
                target_doc = existing_docs[doc_title]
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
                            "folder": folder.name,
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
                    await db.delete(doc)
                except Exception as e:
                    logger.error("Failed to cleanup deleted document '%s': %s", doc.title, e)

    await db.commit()

    # Re-query all projects with fresh documents
    stmt = select(KnowledgeProject).options(selectinload(KnowledgeProject.documents))
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/projects", response_model=List[KnowledgeProjectOut])
async def list_projects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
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


@router.post("/sync", response_model=List[KnowledgeProjectOut])
async def sync_knowledge(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Manually trigger a sync and indexing of all documents from the /knowledge_base directory on disk."""
    projects = await sync_knowledge_base_from_disk(db, current_user.id)
    return projects


@router.get("/documents", response_model=List[KnowledgeDocumentOut])
async def list_all_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """List all available documents across all projects for easy selective RAG."""
    await list_projects(db=db, current_user=current_user)
    result = await db.execute(select(KnowledgeDocument))
    return result.scalars().all()


@router.get("/documents/{document_id}/chunks", response_model=List[KnowledgeChunkOut])
async def list_document_chunks(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """List granular chunks and headings for a specific document."""
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.document_id == document_id).order_by(KnowledgeChunk.chunk_index)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/projects/{project_id}", response_model=KnowledgeProjectOut)
async def get_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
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
