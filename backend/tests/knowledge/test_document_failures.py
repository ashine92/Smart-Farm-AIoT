import pytest
import uuid
import os
from pathlib import Path
from sqlalchemy import select
from app.core.database import get_session_context
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.models.user import User
from app.models.enums import ApprovalStatus, EmbeddingStatus, PublicationStatus, UserRole
from app.services.knowledge_pipeline import KnowledgePipelineService
from app.mcp.tools.rag_tool import search_knowledge

@pytest.mark.asyncio
async def test_extraction_failure():
    async with get_session_context() as db:
        proj = (await db.execute(select(KnowledgeProject))).scalars().first()
        doc = KnowledgeDocument(
            title="Fail Doc",
            source_type="file",
            original_file_path="storage/does_not_exist_xyz123.txt",
            file_path="storage/does_not_exist_xyz123.txt",
            project_id=proj.id,
            approval_status=ApprovalStatus.DRAFT,
            publication_status=PublicationStatus.DRAFT,
            embedding_status=EmbeddingStatus.PENDING
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        doc_id = doc.id
        
    svc = KnowledgePipelineService()
    async with get_session_context() as db:
        await svc.process_uploaded_document(db, doc_id)
        
    async with get_session_context() as db:
        doc = await db.get(KnowledgeDocument, doc_id)
        assert doc.embedding_status == EmbeddingStatus.FAILED
        assert doc.error_code == "EXTRACTION_FAILED"
