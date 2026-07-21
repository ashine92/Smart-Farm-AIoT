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
    """List all knowledge projects."""
    result = await db.execute(
        select(KnowledgeProject)
        .options(selectinload(KnowledgeProject.documents))
        .offset(skip)
        .limit(limit)
    )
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

    # Mock file saving and document creation
    # In a real app, save the file to S3/Disk and pass the path
    file_path = f"/data/uploads/{uuid.uuid4()}_{file.filename}"
    
    db_doc = KnowledgeDocument(
        title=file.filename or "Untitled",
        source_type=KnowledgeSourceType.FILE,
        file_path=file_path,
        project_id=project_id,
        embedding_status=EmbeddingStatus.PENDING
    )
    db.add(db_doc)
    await db.commit()
    await db.refresh(db_doc)

    # In a real implementation:
    # background_tasks.add_task(process_and_embed_document, db_doc.id, file_path)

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
