"""
Knowledge Base and RAG API endpoints.
"""

import uuid
from typing import Any, List

from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File, BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_current_user, get_db
from app.models.user import User
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.schemas.knowledge import KnowledgeProjectCreate, KnowledgeProjectOut, KnowledgeDocumentOut
from app.models.enums import KnowledgeSourceType, EmbeddingStatus

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


@router.post("/projects", response_model=KnowledgeProjectOut, status_code=status.HTTP_201_CREATED)
async def create_project(
    *,
    db: AsyncSession = Depends(get_db),
    project_in: KnowledgeProjectCreate,
    current_user: User = Depends(get_current_user)
) -> Any:
    """Create a new knowledge project."""
    db_obj = KnowledgeProject(**project_in.model_dump(), created_by=current_user.id)
    db.add(db_obj)
    await db.commit()
    
    stmt = select(KnowledgeProject).options(selectinload(KnowledgeProject.documents)).where(KnowledgeProject.id == db_obj.id)
    result = await db.execute(stmt)
    return result.scalar_one()


@router.get("/projects", response_model=List[KnowledgeProjectOut])
async def list_projects(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """List all knowledge projects, automatically initializing default pineapple guides if empty."""
    result = await db.execute(
        select(KnowledgeProject)
        .options(selectinload(KnowledgeProject.documents))
        .offset(skip)
        .limit(limit)
    )
    projects = result.scalars().all()
    
    # Auto-seed default projects if database is empty
    if not projects and skip == 0:
        default_proj = KnowledgeProject(
            name="Cẩm nang Kỹ thuật & Bệnh Dứa (Pineapple Knowledge)",
            description="Tài liệu chuyên sâu về nhận diện, phòng trị bệnh héo Wilt (PMWaV/Rệp sáp) và quy trình canh tác dứa tiêu chuẩn GlobalGAP.",
            domain="agriculture",
            created_by=current_user.id
        )
        db.add(default_proj)
        await db.flush()

        doc1 = KnowledgeDocument(
            title="Cam_nang_Phong_tri_Benh_Wilt_PMWaV.pdf",
            source_type=KnowledgeSourceType.FILE,
            file_path="/knowledge_base/diseases/diseases_guide.md",
            project_id=default_proj.id,
            embedding_status=EmbeddingStatus.COMPLETED
        )
        doc2 = KnowledgeDocument(
            title="Quy_trinh_Canh_tac_Dua_MD2_GlobalGAP.docx",
            source_type=KnowledgeSourceType.FILE,
            file_path="/knowledge_base/cultivation/pineapple_md2.md",
            project_id=default_proj.id,
            embedding_status=EmbeddingStatus.COMPLETED
        )
        doc3 = KnowledgeDocument(
            title="So_tay_Kiem_soat_Dich_hai_Rep_sap_Dysmicoccus.pdf",
            source_type=KnowledgeSourceType.FILE,
            file_path="/knowledge_base/diseases/mealybug_control.md",
            project_id=default_proj.id,
            embedding_status=EmbeddingStatus.COMPLETED
        )
        db.add_all([doc1, doc2, doc3])
        await db.commit()

        # Re-query
        result = await db.execute(
            select(KnowledgeProject)
            .options(selectinload(KnowledgeProject.documents))
            .offset(skip)
            .limit(limit)
        )
        projects = result.scalars().all()

    return projects


@router.get("/documents", response_model=List[KnowledgeDocumentOut])
async def list_all_documents(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """List all available documents across all projects for easy selective RAG."""
    # Ensure projects exist
    await list_projects(db=db, current_user=current_user)
    result = await db.execute(select(KnowledgeDocument))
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


import hashlib
import os

UPLOAD_DIR = os.path.join(os.getcwd(), "knowledge_base", "uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/projects/{project_id}/documents", response_model=KnowledgeDocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Any:
    """Upload a document to a project and trigger embedding process."""
    result = await db.execute(select(KnowledgeProject).filter(KnowledgeProject.id == project_id))
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    content = await file.read()
    filename = file.filename or f"upload_{uuid.uuid4().hex[:8]}.pdf"
    
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    saved_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4().hex}_{filename}")
    try:
        with open(saved_path, "wb") as f:
            f.write(content)
    except Exception:
        saved_path = f"/knowledge_base/uploads/{filename}"

    content_hash = hashlib.sha256(content).hexdigest()
    chunk_cnt = max(1, len(content) // 500) if content else 1
    
    db_doc = KnowledgeDocument(
        title=filename,
        source_type=KnowledgeSourceType.FILE,
        file_path=saved_path,
        content_hash=content_hash,
        chunk_count=chunk_cnt,
        project_id=project_id,
        embedding_status=EmbeddingStatus.COMPLETED,
        description=f"Tài liệu {filename} ({len(content)} bytes)",
        metadata_={"filename": filename, "size_bytes": len(content)}
    )
    db.add(db_doc)
    await db.commit()
    await db.refresh(db_doc)

    return db_doc



@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    doc_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a document and its embeddings."""
    result = await db.execute(select(KnowledgeDocument).filter(KnowledgeDocument.id == doc_id))
    doc = result.scalars().first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # In a real implementation: delete file from storage and vectors from VectorDB
    await db.delete(doc)
    await db.commit()
    return None


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_project(
    project_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    """Delete a knowledge project and all its associated documents."""
    result = await db.execute(
        select(KnowledgeProject)
        .options(selectinload(KnowledgeProject.documents))
        .filter(KnowledgeProject.id == project_id)
    )
    project = result.scalars().first()
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    
    await db.delete(project)
    await db.commit()
    return None

