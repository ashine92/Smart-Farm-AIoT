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
from datetime import datetime, timezone, date

import shutil
from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks, UploadFile, File, Form, Query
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
from app.schemas.knowledge import (
    KnowledgeProjectOut, KnowledgeProjectCreate, KnowledgeProjectUpdate,
    KnowledgeDocumentOut, KnowledgeChunkOut,
    KnowledgeDocumentUpdate, KnowledgeSearchRequest, KnowledgeSearchResult, KnowledgeSearchEvidence
)
from app.models.enums import KnowledgeSourceType, EmbeddingStatus, ApprovalStatus
from app.rag.pipeline import RAGPipeline
from app.rag.ingestion.document_processor import DocumentProcessor
from app.rag.retrieval.retriever import KnowledgeRetriever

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

    # 2. Synchronize & Load Documents Metadata from knowledge_base/documents/
    metadata_path = base_dir / "metadata" / "documents.jsonl"
    try:
        from app.rag.knowledge_base.registry import DocumentRegistry
        doc_registry = DocumentRegistry(metadata_path)
        docs_dir = base_dir / "documents"
        if docs_dir.exists():
            doc_registry.sync_with_documents_directory(docs_dir)
    except Exception as sync_err:
        logger.error("Error syncing documents.jsonl with knowledge_base/documents/: %s", sync_err)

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
                        if data.get("uuid"):
                            doc_metadata[str(data["uuid"])] = data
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
    stmt = (
        select(KnowledgeProject)
        .options(
            selectinload(
                KnowledgeProject.documents.and_(
                    KnowledgeDocument.is_active == True,
                    KnowledgeDocument.approval_status == ApprovalStatus.APPROVED
                )
            )
        )
    )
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
    stmt = (
        select(KnowledgeProject)
        .options(
            selectinload(
                KnowledgeProject.documents.and_(
                    KnowledgeDocument.is_active == True,
                    KnowledgeDocument.approval_status == ApprovalStatus.APPROVED
                )
            )
        )
        .offset(skip)
        .limit(limit)
    )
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
    skip: int = 0,
    limit: int = 100,
    project_id: Optional[uuid.UUID] = None,
    embedding_status: Optional[EmbeddingStatus] = None,
    approval_status: Optional[ApprovalStatus] = None,
    is_active: Optional[bool] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """List all available documents with filtering and pagination."""
    stmt = select(KnowledgeDocument)
    
    if project_id is not None:
        stmt = stmt.filter(KnowledgeDocument.project_id == project_id)
    if embedding_status is not None:
        stmt = stmt.filter(KnowledgeDocument.embedding_status == embedding_status)
    if approval_status is not None:
        stmt = stmt.filter(KnowledgeDocument.approval_status == approval_status)
    if is_active is not None:
        stmt = stmt.filter(KnowledgeDocument.is_active == is_active)
        
    stmt = stmt.order_by(KnowledgeDocument.created_at.desc()).offset(skip).limit(limit)
    result = await db.execute(stmt)
    return result.scalars().all()


@router.get("/documents/{document_id}/chunks", response_model=List[KnowledgeChunkOut])
async def list_document_chunks(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """List granular chunks and headings for a specific document with dual-source fallback."""
    # 1. Primary source: PostgreSQL knowledge_chunks
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.document_id == document_id).order_by(KnowledgeChunk.chunk_index)
    result = await db.execute(stmt)
    chunks = result.scalars().all()
    if chunks:
        out = []
        for c in chunks:
            meta = dict(c.metadata_ or {})
            chunk_text = meta.get("text") or c.text_preview or ""
            char_cnt = meta.get("char_count") or len(chunk_text)
            tok_cnt = meta.get("token_count") or max(1, len(chunk_text) // 4)
            page_num = meta.get("page")
            
            out.append(KnowledgeChunkOut(
                id=c.id,
                document_id=c.document_id,
                chunk_index=c.chunk_index,
                chunk_type=c.chunk_type,
                parent_chunk_id=c.parent_chunk_id,
                qdrant_point_id=c.qdrant_point_id,
                heading=c.heading,
                section_path=c.section_path if isinstance(c.section_path, list) else [str(c.section_path)],
                text_preview=c.text_preview or chunk_text[:280].strip(),
                content_hash=c.content_hash,
                metadata_=meta,
                created_at=c.created_at,
                text=chunk_text,
                char_count=char_cnt,
                token_count=tok_cnt,
                page=page_num,
            ))
        return out

    # 2. Secondary source: Qdrant Vector Store
    try:
        from qdrant_client import QdrantClient
        from qdrant_client.http import models as qmodels

        qc = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None)
        filter_doc = qmodels.Filter(
            must=[qmodels.FieldCondition(key="doc_id", match=qmodels.MatchValue(value=str(document_id)))]
        )
        points, _ = qc.scroll(
            collection_name=settings.qdrant_collection,
            scroll_filter=filter_doc,
            limit=1000,
            with_payload=True,
        )
        if points:
            points.sort(key=lambda p: p.payload.get("chunk_index", 0))
            out = []
            for p in points:
                text = p.payload.get("text") or ""
                preview = text[:280].strip()
                heading = p.payload.get("heading")
                sec_path = p.payload.get("section_path") or []
                c_type = p.payload.get("chunk_type") or "section"
                c_idx = p.payload.get("chunk_index", 0)
                meta = dict(p.payload.get("metadata") or {})
                meta["text"] = text
                meta["char_count"] = len(text)
                meta["token_count"] = max(1, len(text) // 4)
                
                out.append(KnowledgeChunkOut(
                    id=uuid.UUID(p.id) if isinstance(p.id, str) and len(p.id) == 36 else uuid.uuid4(),
                    document_id=document_id,
                    chunk_index=c_idx,
                    chunk_type=str(c_type)[:20],
                    parent_chunk_id=None,
                    qdrant_point_id=str(p.id),
                    heading=str(heading)[:255] if heading else None,
                    section_path=sec_path if isinstance(sec_path, list) else [str(sec_path)],
                    text_preview=preview,
                    content_hash=p.payload.get("content_hash") or "",
                    metadata_=meta,
                    created_at=datetime.now(timezone.utc),
                    text=text,
                    char_count=len(text),
                    token_count=max(1, len(text) // 4),
                    page=p.payload.get("page") or meta.get("page"),
                ))
            return out
    except Exception as e:
        logger.warning(f"Fallback Qdrant query for doc {document_id} chunks failed: {e}")

    # 3. Tertiary source: Dynamic Chunking from Document Content
    doc = await db.get(KnowledgeDocument, document_id)
    if doc:
        content = ""
        kb_dir = get_knowledge_base_dir()
        for cand in [
            doc.normalized_markdown_path,
            kb_dir / "documents" / str(doc.id) / "content.md",
            doc.file_path,
        ]:
            if cand and Path(cand).exists():
                try:
                    with open(cand, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        if content:
                            break
                except Exception:
                    pass
        if content:
            from app.rag.ingestion.chunking import StructureAwareChunker
            chunker = StructureAwareChunker(max_chunk_size=800, min_chunk_size=150)
            c_results = chunker.chunk(content)
            out = []
            for idx, cr in enumerate(c_results):
                out.append(KnowledgeChunkOut(
                    id=uuid.uuid4(),
                    document_id=document_id,
                    chunk_index=idx,
                    chunk_type=cr.chunk_type,
                    parent_chunk_id=None,
                    qdrant_point_id=f"gen_{idx}",
                    heading=cr.heading,
                    section_path=cr.section_path,
                    text_preview=cr.text[:280].strip(),
                    content_hash=hashlib.sha256(cr.text.encode()).hexdigest(),
                    metadata_={"text": cr.text, "char_count": len(cr.text), "token_count": max(1, len(cr.text) // 4)},
                    created_at=datetime.now(timezone.utc),
                    text=cr.text,
                    char_count=len(cr.text),
                    token_count=max(1, len(cr.text) // 4),
                    page=None,
                ))
            return out

    return []


@router.get("/documents/resolve")
async def resolve_document(
    name: str = Query(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Find and return full document info and content by citation name, title, DOC-XXX ID, or filename."""
    stmt = select(KnowledgeDocument)
    result = await db.execute(stmt)
    docs = result.scalars().all()
    clean_name = name.strip().lower()

    # Canonical mapping for DOC-XXX codes
    from app.rag.knowledge_base.registry import CANONICAL_UUID_METADATA
    doc_code_to_uuid = {}
    for u_str, meta in CANONICAL_UUID_METADATA.items():
        doc_code = meta.get("document_id", "").lower()
        if doc_code:
            doc_code_to_uuid[doc_code] = u_str

    matched = None

    # 1. Exact UUID match
    try:
        query_uuid = uuid.UUID(name.strip())
        for d in docs:
            if d.id == query_uuid:
                matched = d
                break
    except ValueError:
        pass

    # 2. DOC-XXX code match (e.g. "DOC-001", "DOC-004")
    if not matched:
        for code, u_str in doc_code_to_uuid.items():
            if code in clean_name:
                for d in docs:
                    if str(d.id).lower() == u_str.lower():
                        matched = d
                        break
                if matched:
                    break

    # 3. Exact match on title or filename
    if not matched:
        for d in docs:
            d_title = (d.title or "").strip().lower()
            d_file = (d.file_path or "").strip().lower()
            f_name = Path(d_file).name.lower()
            f_stem = Path(d_file).stem.lower()
            if clean_name == d_title or clean_name == f_name or clean_name == f_stem or clean_name == d_file:
                matched = d
                break

    # 4. Scored best-match (token overlap & substring length) to prevent false VietGAP matches
    if not matched:
        best_score = 0.0
        best_candidate = None
        query_tokens = set(re.findall(r'[\w]+', clean_name))

        for d in docs:
            d_title = (d.title or "").strip().lower()
            d_file = (d.file_path or "").strip().lower()
            f_stem = Path(d_file).stem.lower()

            # Direct containment check
            if clean_name == d_title:
                score = 1.0
            elif clean_name in d_title or d_title in clean_name:
                # Ratio of overlap length to avoid short words matching long unrelated titles
                overlap_len = min(len(clean_name), len(d_title))
                max_len = max(len(clean_name), len(d_title))
                score = overlap_len / max_len if max_len > 0 else 0.0
            else:
                title_tokens = set(re.findall(r'[\w]+', d_title))
                stem_tokens = set(re.findall(r'[\w]+', f_stem))
                all_tokens = title_tokens | stem_tokens
                intersection = query_tokens & all_tokens
                union = query_tokens | all_tokens
                score = len(intersection) / len(union) if union else 0.0

            if score > best_score:
                best_score = score
                best_candidate = d

        # Require a solid threshold of match (>= 0.3)
        if best_candidate and best_score >= 0.3:
            matched = best_candidate

    if matched:
        content = ""
        if matched.normalized_markdown_path and os.path.exists(matched.normalized_markdown_path):
            try:
                with open(matched.normalized_markdown_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
            except Exception:
                pass

        if not content:
            kb_dir = get_knowledge_base_dir()
            alt_path = kb_dir / "documents" / str(matched.id) / "content.md"
            if alt_path.exists():
                try:
                    with open(alt_path, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                except Exception:
                    pass

        if not content and matched.file_path:
            kb_dir = get_knowledge_base_dir()
            for candidate in [Path(matched.file_path), kb_dir / matched.file_path, kb_dir / Path(matched.file_path).name]:
                if candidate.exists() and candidate.is_file():
                    try:
                        with open(candidate, "r", encoding="utf-8", errors="ignore") as f:
                            content = f.read()
                            break
                    except Exception:
                        pass

        # If file content empty, reconstruct from chunks in PostgreSQL
        if not content:
            c_stmt = select(KnowledgeChunk).where(KnowledgeChunk.document_id == matched.id).order_by(KnowledgeChunk.chunk_index)
            c_res = await db.execute(c_stmt)
            c_list = c_res.scalars().all()
            if c_list:
                content = "\n\n".join([(c.metadata_ or {}).get("text") or c.text_preview for c in c_list if ((c.metadata_ or {}).get("text") or c.text_preview)])

        return {
            "id": str(matched.id),
            "title": matched.title,
            "content": content,
            "description": matched.description,
            "author": matched.author_or_organization or "Ban Kỹ thuật Nông nghiệp SATY Farm",
            "publication_date": str(matched.publication_date) if matched.publication_date else None,
            "document_type": matched.document_type.value if hasattr(matched.document_type, "value") else str(matched.document_type or "TECHNICAL_GUIDELINE"),
            "chunk_count": matched.chunk_count,
            "source_type": matched.source_type.value if hasattr(matched.source_type, "value") else str(matched.source_type or "LOCAL_FILE"),
            "file_path": matched.file_path,
            "source_url": matched.source_url,
        }

    # If no matched document in DB, scan disk in knowledge_base directory
    kb_dir = get_knowledge_base_dir()
    for root, _, files in os.walk(kb_dir):
        for f in files:
            if clean_name in f.lower() or f.lower().startswith(clean_name.split('.')[0]):
                full_p = Path(root) / f
                if full_p.suffix in [".md", ".txt", ".json", ".yaml"]:
                    try:
                        with open(full_p, "r", encoding="utf-8", errors="ignore") as fp:
                            c = fp.read()
                        rel = str(full_p.relative_to(kb_dir)) if full_p.is_relative_to(kb_dir) else str(full_p)
                        return {
                            "id": None,
                            "title": f,
                            "content": c,
                            "description": "Tài liệu kỹ thuật nông nghiệp trích xuất từ thư mục tri thức gốc.",
                            "author": "SATY Farm Agronomy",
                            "publication_date": None,
                            "document_type": "TECHNICAL_GUIDELINE",
                            "chunk_count": 1,
                            "source_type": "LOCAL_FILE",
                            "file_path": rel,
                            "source_url": None,
                        }
                    except Exception:
                        pass

    raise HTTPException(status_code=404, detail=f"Document '{name}' not found")


@router.get("/documents/{document_id}/content")
async def get_document_content(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Get readable markdown content for viewing the original RAG document."""
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    content = ""
    if doc.normalized_markdown_path and os.path.exists(doc.normalized_markdown_path):
        try:
            with open(doc.normalized_markdown_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except Exception:
            pass

    if not content:
        kb_dir = get_knowledge_base_dir()
        alt_path = kb_dir / "documents" / str(document_id) / "content.md"
        if alt_path.exists():
            try:
                with open(alt_path, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
            except Exception:
                pass

    if not content and doc.file_path:
        kb_dir = get_knowledge_base_dir()
        for candidate in [Path(doc.file_path), kb_dir / doc.file_path, kb_dir / Path(doc.file_path).name]:
            if candidate.exists() and candidate.is_file():
                try:
                    with open(candidate, "r", encoding="utf-8", errors="ignore") as f:
                        content = f.read()
                        break
                except Exception:
                    pass

    # If content still empty, reconstruct from chunks in PostgreSQL
    if not content:
        c_stmt = select(KnowledgeChunk).where(KnowledgeChunk.document_id == document_id).order_by(KnowledgeChunk.chunk_index)
        c_res = await db.execute(c_stmt)
        c_list = c_res.scalars().all()
        if c_list:
            content = "\n\n".join([(c.metadata_ or {}).get("text") or c.text_preview for c in c_list if ((c.metadata_ or {}).get("text") or c.text_preview)])

    return {
        "id": str(doc.id),
        "title": doc.title,
        "content": content,
        "description": doc.description,
        "author": doc.author_or_organization or "Ban Kỹ thuật Nông nghiệp SATY Farm",
        "publication_date": str(doc.publication_date) if doc.publication_date else None,
        "document_type": doc.document_type.value if hasattr(doc.document_type, "value") else str(doc.document_type or "TECHNICAL_GUIDELINE"),
        "chunk_count": doc.chunk_count,
        "source_type": doc.source_type.value if hasattr(doc.source_type, "value") else str(doc.source_type or "LOCAL_FILE"),
        "file_path": doc.file_path,
        "source_url": doc.source_url,
    }


@router.get("/documents/{document_id}", response_model=KnowledgeDocumentOut)
async def get_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Get a specific knowledge document by ID."""
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    return doc


@router.get("/projects/{project_id}", response_model=KnowledgeProjectOut)
async def get_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Get project details and its documents."""
    result = await db.execute(
        select(KnowledgeProject)
        .options(
            selectinload(
                KnowledgeProject.documents.and_(
                    KnowledgeDocument.is_active == True
                )
            )
        )
        .filter(KnowledgeProject.id == project_id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


@router.post("/projects", response_model=KnowledgeProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    body: KnowledgeProjectCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.create")),
) -> Any:
    """Create a new knowledge category folder."""
    name_clean = body.name.strip()
    if not name_clean:
        raise HTTPException(status_code=400, detail="Tên thư mục không được để trống.")

    stmt = select(KnowledgeProject).where(KnowledgeProject.name == name_clean)
    existing = (await db.execute(stmt)).scalars().first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Thư mục '{name_clean}' đã tồn tại."
        )

    project = KnowledgeProject(
        name=name_clean,
        description=body.description.strip() if body.description else None,
        tags=body.tags or ["agriculture"],
        created_by=current_user.id,
    )
    db.add(project)
    await db.commit()
    await db.refresh(project)
    return project


@router.patch("/projects/{project_id}", response_model=KnowledgeProjectOut)
async def update_project(
    project_id: uuid.UUID,
    body: KnowledgeProjectUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.update")),
) -> Any:
    """Update a knowledge category folder."""
    project = await db.get(KnowledgeProject, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Thư mục không tồn tại.")

    if body.name is not None:
        name_clean = body.name.strip()
        if not name_clean:
            raise HTTPException(status_code=400, detail="Tên thư mục không được để trống.")
        if name_clean != project.name:
            stmt = select(KnowledgeProject).where(
                KnowledgeProject.name == name_clean,
                KnowledgeProject.id != project_id
            )
            existing = (await db.execute(stmt)).scalars().first()
            if existing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Thư mục '{name_clean}' đã tồn tại."
                )
            project.name = name_clean

    if body.description is not None:
        project.description = body.description.strip() if body.description else None
    if body.tags is not None:
        project.tags = body.tags

    await db.commit()
    await db.refresh(project)
    return project


@router.delete("/projects/{project_id}")
async def delete_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.delete")),
) -> Any:
    """Delete a knowledge category folder and hard-delete all documents contained within."""
    result = await db.execute(
        select(KnowledgeProject)
        .options(selectinload(KnowledgeProject.documents))
        .filter(KnowledgeProject.id == project_id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Thư mục không tồn tại.")

    from app.services.knowledge_pipeline import KnowledgePipelineService
    pipeline_svc = KnowledgePipelineService(rag_pipeline=get_rag_pipeline())

    doc_ids = [doc.id for doc in project.documents]
    failed_docs = []
    for doc_id in doc_ids:
        try:
            await pipeline_svc.hard_delete_document(db, doc_id)
        except Exception as e:
            logger.error("Failed to delete document %s during project deletion: %s", doc_id, e)
            failed_docs.append(str(doc_id))

    await db.delete(project)
    await db.commit()

    if failed_docs:
        return {
            "status": "partial_success",
            "message": f"Đã xóa thư mục, nhưng có {len(failed_docs)} tài liệu dọn dẹp chưa hoàn tất.",
        }
    return {"status": "success", "message": "Đã xóa thư mục và tất cả tài liệu liên quan thành công."}


@router.post("/search", response_model=KnowledgeSearchResult)
async def search_knowledge(
    request: KnowledgeSearchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Search knowledge base with hybrid retrieval and reranking."""
    retriever = KnowledgeRetriever()
    
    project_id_strs = [str(pid) for pid in request.project_ids] if request.project_ids else None
    
    # 4. Search Eligibility Rules: Only READY + APPROVED + active documents + PUBLISHED
    from app.models.enums import PublicationStatus
    stmt = select(KnowledgeDocument.id).filter(
        KnowledgeDocument.is_active == True,
        KnowledgeDocument.embedding_status == EmbeddingStatus.COMPLETED,
        KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
        KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED
    )
    if request.project_ids:
        stmt = stmt.filter(KnowledgeDocument.project_id.in_(request.project_ids))
        
    res = await db.execute(stmt)
    doc_ids = [str(d) for d in res.scalars().all()]
    
    if not doc_ids:
        # If no document meets the criteria, return empty immediately
        return KnowledgeSearchResult(
            query=request.query, 
            has_sufficient_evidence=False, 
            evidence=[], 
            retrieval_metadata={"reason": "No eligible documents found"}
        )

    rag_context = await retriever.retrieve(query=request.query, doc_ids=doc_ids, limit=request.top_k)
    
    evidence = []
    for c in rag_context.evidence:
        evidence.append(KnowledgeSearchEvidence(
            chunk_id=c.chunk_id,
            document_id=c.doc_id,
            text=c.text,
            score=c.score,
            title=c.title,
            source_url=c.source_url,
            metadata_=c.metadata
        ))
        
    return KnowledgeSearchResult(
        query=request.query,
        has_sufficient_evidence=len(evidence) > 0,
        evidence=evidence,
        retrieval_metadata=rag_context.retrieval_metadata
    )


async def _run_processing_phase_1(
    document_id: uuid.UUID,
):
    try:
        from app.services.knowledge_pipeline import KnowledgePipelineService
        pipeline_svc = KnowledgePipelineService(rag_pipeline=get_rag_pipeline())
        async with get_session_context() as db:
            await pipeline_svc.process_uploaded_document(db, document_id)
    except Exception as outer_e:
        logger.error(f"Error in background processing task: {outer_e}")


@router.post("/projects/{project_id}/documents", response_model=KnowledgeDocumentOut, status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str = Form(...),
    author_or_organization: str = Form(...),
    publication_date: date = Form(...),
    document_type: str = Form(...),
    description: Optional[str] = Form(None),
    publisher: Optional[str] = Form(None),
    document_number: Optional[str] = Form(None),
    version: Optional[str] = Form(None),
    language: Optional[str] = Form(None),
    source_url: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.create")),
) -> Any:
    """Upload a new document (PDF/DOCX) to a project and queue for background indexing."""
    
    # Metadata validation
    if not title.strip():
        raise HTTPException(status_code=422, detail="Title cannot be empty")
    if not author_or_organization.strip():
        raise HTTPException(status_code=422, detail="Author or Organization cannot be empty")
    
    from app.models.enums import DocumentType
    try:
        doc_type_enum = DocumentType(document_type)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid document_type. Allowed values are: {[e.value for e in DocumentType]}")

    project = await db.get(KnowledgeProject, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    allowed_extensions = [".pdf", ".docx", ".txt", ".md"]
    file_ext = Path(file.filename).suffix.lower()
    if file_ext not in allowed_extensions:
        raise HTTPException(status_code=422, detail=f"Unsupported file type. Allowed: {', '.join(allowed_extensions)}")

    max_upload_size = int(os.getenv("MAX_DOCUMENT_UPLOAD_SIZE_BYTES", str(500 * 1024 * 1024)))
    if getattr(file, "size", None) and file.size > max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Dung lượng tệp vượt quá giới hạn tối đa ({max_upload_size // (1024 * 1024)} MB).",
        )

    # Save original file into review storage (per-document directory)
    from app.services import knowledge_storage as kb_storage
    safe_ext = file_ext  # already validated
    content_bytes = await file.read()
    if len(content_bytes) > max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Dung lượng tệp vượt quá giới hạn tối đa ({max_upload_size // (1024 * 1024)} MB).",
        )
    content_hash = hashlib.sha256(content_bytes).hexdigest()
    
    # Check if exactly same file content exists
    existing = await db.execute(select(KnowledgeDocument).filter(KnowledgeDocument.content_hash == content_hash))
    if existing.scalars().first():
        raise HTTPException(status_code=409, detail="Document with exactly the same content already exists.")

    # Generate document ID first so we can use it for storage path
    doc_id = uuid.uuid4()
    dest_path_str = kb_storage.save_original_to_review(
        document_id=str(doc_id),
        content_bytes=content_bytes,
        file_extension=safe_ext,
    )

    doc_title = title.strip()

    from app.models.enums import PublicationStatus
    doc = KnowledgeDocument(
        id=doc_id,
        title=doc_title,
        author_or_organization=author_or_organization.strip(),
        publication_date=publication_date,
        document_type=doc_type_enum,
        publisher=publisher,
        document_number=document_number,
        version=version,
        language=language,
        source_url=source_url,
        source_type=KnowledgeSourceType.FILE,
        original_file_path=dest_path_str,
        file_path=dest_path_str,  # keep backward compat
        content_hash=content_hash,
        chunk_count=0,
        project_id=project.id,
        embedding_status=EmbeddingStatus.PENDING,
        description=description,
        approval_status=ApprovalStatus.DRAFT,
        publication_status=PublicationStatus.DRAFT,
        uploaded_by_user_id=current_user.id,
        metadata_={
            "filename": file.filename,
            "extension": file_ext,
            "size_bytes": len(content_bytes)
        }
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    
    # Run Phase 1 processing in background
    background_tasks.add_task(_run_processing_phase_1, doc.id)

    return doc


@router.patch("/documents/{document_id}", response_model=KnowledgeDocumentOut)
async def update_document(
    document_id: uuid.UUID,
    body: KnowledgeDocumentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.update")),
) -> Any:
    """Update metadata of a knowledge document."""
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    if body.title is not None:
        doc.title = body.title
    if body.description is not None:
        doc.description = body.description
    if body.project_id is not None:
        target_project = await db.get(KnowledgeProject, body.project_id)
        if not target_project:
            raise HTTPException(status_code=404, detail="Thư mục phân loại đích không tồn tại.")
        doc.project_id = body.project_id
    if body.author_or_organization is not None:
        doc.author_or_organization = body.author_or_organization
    if body.publication_date is not None:
        doc.publication_date = body.publication_date
    if body.document_type is not None:
        doc.document_type = body.document_type
    if body.publisher is not None:
        doc.publisher = body.publisher
    if body.document_number is not None:
        doc.document_number = body.document_number
    if body.version is not None:
        doc.version = body.version
    if body.language is not None:
        doc.language = body.language
    if body.source_url is not None:
        doc.source_url = body.source_url
    if body.metadata_ is not None:
        # Merge dict
        doc.metadata_ = {**doc.metadata_, **body.metadata_}

    await db.commit()
    await db.refresh(doc)

    # If the document is already APPROVED, sync metadata updates to documents.jsonl
    if doc.approval_status == ApprovalStatus.APPROVED:
        try:
            from app.services import knowledge_storage as kb_storage
            registry = kb_storage.get_document_registry()
            shared_doc_dir = kb_storage._resolve_shared_dir() / "documents" / str(doc.id)
            doc_meta = dict(doc.metadata_ or {})
            registry.upsert_approved_document(
                doc_uuid=str(doc.id),
                title=doc.title,
                shared_dir=shared_doc_dir if shared_doc_dir.exists() else None,
                author=doc.author_or_organization,
                publication_date=doc.publication_date.isoformat() if doc.publication_date else None,
                document_type=str(doc.document_type.value if hasattr(doc.document_type, "value") else (doc.document_type or "")),
                language=doc.language,
                domain=doc_meta.get("domains") or doc_meta.get("domain"),
                crop=doc_meta.get("crop"),
                disease=doc_meta.get("disease"),
                pest=doc_meta.get("pest"),
                tags=doc_meta.get("tags"),
                chunk_count=doc.chunk_count,
                status="INDEXED",
            )
        except Exception as reg_err:
            logger.error("Failed to sync updated document %s to documents.jsonl: %s", doc.id, reg_err)

    return doc


@router.delete("/documents/{document_id}")
async def delete_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.delete")),
) -> Any:
    """Delete a knowledge document. Both ADMIN and AGRICULTURAL_EXPERT have kb.delete."""
    from app.services import knowledge_storage as kb_storage
    from app.models.enums import PublicationStatus

    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    # Call the KnowledgePipelineService for robust hard delete
    from app.services.knowledge_pipeline import KnowledgePipelineService
    pipeline_svc = KnowledgePipelineService(rag_pipeline=get_rag_pipeline())
    
    try:
        await pipeline_svc.hard_delete_document(db, document_id)
        return {"status": "success", "message": "Document permanently deleted from all storage."}
    except RuntimeError as e:
        return {"status": "partial_success", "message": str(e)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Unexpected error during hard delete of {document_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Internal server error during document deletion.")


@router.post("/documents/{document_id}/reindex")
async def reindex_document(
    document_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.update")),
) -> Any:
    """Delete existing index and chunks, then re-index the document."""
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    base_dir = get_knowledge_base_dir().parent
    disk_path = base_dir / doc.file_path.lstrip('/')
    if not disk_path.exists():
        raise HTTPException(status_code=404, detail="Original file not found on disk, cannot re-index.")
        
    # Re-indexing now uses generation_id to preserve old vectors until successful.
    # Therefore, we keep the document as COMPLETED so it remains searchable.
    
    background_tasks.add_task(_run_background_indexing, disk_path, doc.id, doc.project_id, doc.title)
    
    return {"status": "success", "message": "Document re-indexing has been queued"}


from pydantic import BaseModel
from datetime import datetime

class ApprovalRequest(BaseModel):
    decision: str  # "APPROVE", "DENY"
    note: Optional[str] = None


async def _run_publishing_phase_2(document_id: uuid.UUID):
    try:
        from app.services.knowledge_pipeline import KnowledgePipelineService
        pipeline_svc = KnowledgePipelineService(rag_pipeline=get_rag_pipeline())
        async with get_session_context() as db:
            await pipeline_svc.publish_approved_document(db, document_id)
    except Exception as e:
        logger.error(f"Background publishing failed: {e}")


@router.post("/documents/{document_id}/approval")
async def approve_document(
    document_id: uuid.UUID,
    request: ApprovalRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.approve")),
) -> Any:
    """Agricultural Expert approves, denies, or requests revision for a document."""
    from app.models.enums import ApprovalStatus, PublicationStatus
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    doc.reviewed_by_user_id = current_user.id
    doc.reviewed_at = datetime.utcnow()
    doc.review_note = request.note
    
    if request.decision == "APPROVE":
        from sqlalchemy import func
        doc.approval_status = ApprovalStatus.APPROVED
        doc.publication_status = PublicationStatus.PUBLISHED
        doc.published_at = datetime.utcnow()

        chunk_cnt_res = await db.execute(
            select(func.count(KnowledgeChunk.id)).where(KnowledgeChunk.document_id == doc.id)
        )
        existing_chunks = chunk_cnt_res.scalar() or 0
        if existing_chunks > 0:
            doc.chunk_count = existing_chunks
            doc.embedding_status = EmbeddingStatus.COMPLETED
            doc.indexed_at = doc.indexed_at or datetime.utcnow()
            doc.error_code = None
            doc.error_message = None

        await db.commit()
        background_tasks.add_task(_run_publishing_phase_2, doc.id)
        return {
            "status": "success",
            "message": "Document approved by Expert and immediately published.",
            "document_id": str(doc.id),
            "approval_status": doc.approval_status.value,
            "publication_status": doc.publication_status.value,
            "embedding_status": doc.embedding_status.value if hasattr(doc.embedding_status, "value") else str(doc.embedding_status),
            "chunk_count": doc.chunk_count or 0,
        }
        
    elif request.decision == "DENY":
        if not request.note:
            raise HTTPException(status_code=400, detail="Review note is required when denying a document.")
        deleted_doc_id = str(doc.id)
        deleted_title = doc.title
        from app.services.knowledge_pipeline import KnowledgePipelineService
        pipeline_svc = KnowledgePipelineService(rag_pipeline=get_rag_pipeline())
        await pipeline_svc.hard_delete_document(db, doc.id)
        return {
            "status": "success",
            "action": "HARD_DELETED",
            "document_id": deleted_doc_id,
            "title": deleted_title,
            "message": "Document denied by Expert and permanently deleted (including all files, chunks, vectors, and metadata).",
        }
        
    else:
        raise HTTPException(status_code=400, detail="Invalid decision. Use APPROVE or DENY.")


@router.get("/review-queue", response_model=List[KnowledgeDocumentOut])
async def get_review_queue(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.approve")),
) -> Any:
    """List documents waiting for Expert Review."""
    from app.models.enums import ApprovalStatus
    stmt = select(KnowledgeDocument).filter(
        KnowledgeDocument.approval_status == ApprovalStatus.PENDING_APPROVAL,
        KnowledgeDocument.is_active == True
    ).order_by(KnowledgeDocument.created_at.desc()).offset(skip).limit(limit)
    
    res = await db.execute(stmt)
    return res.scalars().all()


@router.get("/documents/{document_id}/normalized-content")
async def get_normalized_content(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.review_content")),
) -> Any:
    """Get the canonical markdown content for a document.
    
    RESTRICTED: Only AGRICULTURAL_EXPERT (kb.review_content) can access.
    ADMIN will receive 403 Forbidden.
    """
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    if not doc.normalized_markdown_path or not os.path.exists(doc.normalized_markdown_path):
        raise HTTPException(status_code=404, detail="Normalized content not found. Document might still be processing or failed.")
        
    with open(doc.normalized_markdown_path, "r", encoding="utf-8") as f:
        content = f.read()
        
    return {
        "content": content,
        "content_hash": doc.content_hash,
        "updated_at": doc.updated_at.isoformat() if doc.updated_at else None
    }


class NormalizedContentUpdate(BaseModel):
    content: str
    expected_hash: Optional[str] = None


@router.put("/documents/{document_id}/normalized-content")
async def update_normalized_content(
    document_id: uuid.UUID,
    body: NormalizedContentUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.review_content")),
) -> Any:
    """Update the canonical markdown content for a document.
    
    RESTRICTED: Only AGRICULTURAL_EXPERT (kb.review_content) can edit.
    """
    from app.models.enums import ApprovalStatus
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
        
    if not doc.normalized_markdown_path or not os.path.exists(doc.normalized_markdown_path):
        raise HTTPException(status_code=404, detail="Normalized content file not found. Document might still be processing or failed.")

    # Concurrency check
    if body.expected_hash and doc.content_hash and body.expected_hash != doc.content_hash:
        raise HTTPException(status_code=409, detail="Document has been modified by someone else since you opened it. Please reload.")
        
    with open(doc.normalized_markdown_path, "w", encoding="utf-8") as f:
        f.write(body.content)
        
    # Parse frontmatter if exists to sync back to DB
    if body.content.startswith("---\n"):
        end_idx = body.content.find("\n---\n", 4)
        if end_idx != -1:
            frontmatter_text = body.content[4:end_idx]
            for line in frontmatter_text.split("\n"):
                if ":" in line:
                    key, val = line.split(":", 1)
                    key = key.strip()
                    val = val.strip()
                    if key == "title" and val:
                        doc.title = val
                    elif key == "author" and val:
                        doc.author_or_organization = val
                    elif key == "publication_date" and val:
                        try:
                            doc.publication_date = date.fromisoformat(val)
                        except ValueError:
                            pass
                    elif key == "document_type" and val:
                        from app.models.enums import DocumentType
                        try:
                            doc.document_type = DocumentType(val)
                        except ValueError:
                            pass
                            
    # Also recalculate content hash since content changed
    import hashlib
    doc.content_hash = hashlib.md5(body.content.encode('utf-8')).hexdigest()
    
    # If the document was previously verified, editing it moves it back to PENDING_APPROVAL
    if doc.approval_status == ApprovalStatus.APPROVED:
        doc.approval_status = ApprovalStatus.PENDING_APPROVAL
        # Note: We keep the old generation active in Qdrant until reverified, 
        # so we don't necessarily need to touch embedding_status here unless we want to mark it stale
        
    await db.commit()
    
    return {
        "status": "success", 
        "message": "Normalized content updated",
        "content_hash": doc.content_hash
    }


@router.get("/documents/{document_id}/original-file")
async def get_original_file(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.review_content")),
) -> Any:
    """Download original uploaded file for Expert review.
    
    RESTRICTED: Only AGRICULTURAL_EXPERT (kb.review_content) can access.
    ADMIN will receive 403 Forbidden.
    """
    from fastapi.responses import FileResponse
    
    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if not doc.original_file_path or not os.path.exists(doc.original_file_path):
        raise HTTPException(status_code=404, detail="Original file not found.")
    
    original_filename = (doc.metadata_ or {}).get("filename", Path(doc.original_file_path).name)
    
    return FileResponse(
        path=doc.original_file_path,
        filename=original_filename,
        media_type="application/octet-stream",
    )


@router.get("/documents/{document_id}/assets/{asset_filename}")
async def get_document_asset(
    document_id: uuid.UUID,
    asset_filename: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("kb.view")),
) -> Any:
    """Download/view an extracted image asset associated with a document."""
    from fastapi.responses import FileResponse

    # Path traversal protection: filename must only be a basename
    safe_filename = Path(asset_filename).name
    if not safe_filename or safe_filename != asset_filename:
        raise HTTPException(status_code=400, detail="Invalid asset filename.")

    doc = await db.get(KnowledgeDocument, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    # Check asset locations: review storage or knowledge_base directory
    possible_dirs = []
    if doc.normalized_markdown_path:
        possible_dirs.append(Path(doc.normalized_markdown_path).parent / "assets")
    if doc.file_path:
        base_dir = get_knowledge_base_dir().parent
        possible_dirs.append((base_dir / doc.file_path.lstrip('/')).parent / "assets")
    possible_dirs.append(Path(f"/app/storage/knowledge/review/{document_id}/assets"))

    for asset_dir in possible_dirs:
        candidate_file = asset_dir / safe_filename
        if candidate_file.exists() and candidate_file.is_file():
            media_type = "image/png"
            if safe_filename.endswith(".jpg") or safe_filename.endswith(".jpeg"):
                media_type = "image/jpeg"
            elif safe_filename.endswith(".webp"):
                media_type = "image/webp"
            return FileResponse(path=str(candidate_file), media_type=media_type)

    raise HTTPException(status_code=404, detail=f"Asset '{safe_filename}' not found for document.")
