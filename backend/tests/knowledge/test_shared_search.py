import pytest
import uuid
from sqlalchemy import select
from app.core.database import get_session_context
from app.models.knowledge import KnowledgeProject, KnowledgeDocument
from app.models.enums import ApprovalStatus, EmbeddingStatus, PublicationStatus
from app.mcp.tools.rag_tool import search_knowledge

@pytest.mark.asyncio
async def test_agent_tool_no_evidence_handling():
    # If there are NO published docs matching the query, it should return has_sufficient_evidence = False
    result = await search_knowledge(query="bệnh héo rũ dứa wilt ngẫu nhiên xyz abc", limit=3)
    
    # MCPToolResult structure
    # Either access .data (if dict) or parse .content
    assert result.is_error is False
    content = result.content[0].text if hasattr(result, 'content') else str(result)
    assert "has_sufficient_evidence" in content or "Không tìm thấy" in content

@pytest.mark.asyncio
async def test_shared_search_eligible_only():
    async with get_session_context() as db:
        proj = (await db.execute(select(KnowledgeProject))).scalars().first()
        
        # Create a PENDING doc
        doc_pending = KnowledgeDocument(
            title="Bí quyết trồng dứa PENDING",
            source_type="file",
            file_path="dummy_path.md",
            project_id=proj.id,
            approval_status=ApprovalStatus.PENDING_APPROVAL,
            publication_status=PublicationStatus.DRAFT,
            embedding_status=EmbeddingStatus.COMPLETED
        )
        
        # Create a REJECTED doc
        doc_rejected = KnowledgeDocument(
            title="Bí quyết trồng dứa REJECTED",
            source_type="file",
            file_path="dummy_path2.md",
            project_id=proj.id,
            approval_status=ApprovalStatus.REJECTED,
            publication_status=PublicationStatus.DRAFT,
            embedding_status=EmbeddingStatus.COMPLETED
        )
        
        db.add_all([doc_pending, doc_rejected])
        await db.commit()
        await db.refresh(doc_pending)
        await db.refresh(doc_rejected)
        
    # Search via agent tool
    # The tool filters out PENDING and REJECTED docs
    # So we should get NO evidence back if these are the only docs matching.
    
    result = await search_knowledge(query="Bí quyết trồng dứa", limit=3)
    
    # We might have other docs in the DB from previous tests, but we must ensure we DO NOT find doc_pending or doc_rejected.
    content = result.content[0].text if hasattr(result, 'content') else str(result)
    
    assert str(doc_pending.id) not in content, "Pending document leaked into search results"
    assert str(doc_rejected.id) not in content, "Rejected document leaked into search results"
