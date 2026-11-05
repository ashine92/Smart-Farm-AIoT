"""
Knowledge Base Document & Chunks MCP Tools.
Implements:
- document.get: Retrieve knowledge document metadata
- document.get_chunks: Retrieve real document chunks to verify provenance and RAG indexing
Architecture: MCP Tool Handler -> SQLAlchemy Session -> KnowledgeDocument / KnowledgeChunk
"""

import logging
import uuid
from typing import Any, Dict, List, Optional
from sqlalchemy import select

from app.core.database import get_session_context
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.models.knowledge import KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk

logger = logging.getLogger(__name__)


def _enforce_kb_permission() -> None:
    ctx = current_tool_context.get()
    if not ctx:
        raise ValueError("Security Error: Missing ToolExecutionContext")
    if "kb.view" not in ctx.permissions and ctx.user_role != "ADMIN":
        raise PermissionError("Quyền truy cập bị từ chối: Cần quyền 'kb.view' để xem tài liệu tri thức.")


async def get_document(document_id: str) -> MCPToolResult:
    """Get metadata for a knowledge document."""
    try:
        _enforce_kb_permission()
    except (ValueError, PermissionError) as e:
        return MCPToolResult.error(str(e))

    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        return MCPToolResult.error(f"Định dạng document_id không hợp lệ: {document_id}")

    async with get_session_context() as session:
        query = select(KnowledgeDocument).where(KnowledgeDocument.id == doc_uuid)
        result = await session.execute(query)
        doc = result.scalar_one_or_none()

        if not doc:
            return MCPToolResult.error(f"Không tìm thấy tài liệu với ID: {document_id}")

        return MCPToolResult.json_result({
            "id": str(doc.id),
            "title": doc.title,
            "source_type": doc.source_type.value if hasattr(doc.source_type, "value") else str(doc.source_type),
            "chunk_count": doc.chunk_count,
            "is_active": doc.is_active,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "project_id": str(doc.project_id) if hasattr(doc, "project_id") and doc.project_id else None,
        })


async def get_document_chunks(document_id: str, limit: int = 10, offset: int = 0) -> MCPToolResult:
    """Retrieve indexed text chunks for a document to verify RAG provenance."""
    try:
        _enforce_kb_permission()
    except (ValueError, PermissionError) as e:
        return MCPToolResult.error(str(e))

    try:
        doc_uuid = uuid.UUID(document_id)
    except ValueError:
        return MCPToolResult.error(f"Định dạng document_id không hợp lệ: {document_id}")

    async with get_session_context() as session:
        # Check document existence
        doc_query = select(KnowledgeDocument).where(KnowledgeDocument.id == doc_uuid)
        doc_res = await session.execute(doc_query)
        doc = doc_res.scalar_one_or_none()
        if not doc:
            return MCPToolResult.error(f"Không tìm thấy tài liệu ID: {document_id}")

        # Fetch chunks
        chunks_query = (
            select(KnowledgeChunk)
            .where(KnowledgeChunk.document_id == doc_uuid)
            .order_by(KnowledgeChunk.chunk_index.asc())
            .offset(offset)
            .limit(limit)
        )
        chunks_res = await session.execute(chunks_query)
        chunks = chunks_res.scalars().all()

        chunks_data = [
            {
                "id": str(c.id),
                "chunk_index": c.chunk_index,
                "chunk_type": c.chunk_type,
                "heading": c.heading,
                "section_path": c.section_path,
                "qdrant_point_id": c.qdrant_point_id,
                "text_preview": c.text_preview[:300] if c.text_preview else "",
            }
            for c in chunks
        ]

        return MCPToolResult.json_result({
            "document_id": document_id,
            "document_title": doc.title,
            "total_chunks_in_document": doc.chunk_count,
            "returned_chunks": len(chunks_data),
            "offset": offset,
            "chunks": chunks_data,
        })


def register_document_tools() -> None:
    """Register Document & Chunks inspection tools into MCP registry."""
    tool_registry.register(
        name="document.get",
        description="Lấy thông tin metadata chi tiết của một tài liệu trong Cơ sở tri thức theo document_id.",
        handler=get_document,
        input_schema=ToolInputSchema(
            properties={
                "document_id": {"type": "string", "description": "UUID của tài liệu cần tra cứu"},
            },
            required=["document_id"],
        ),
        required_permission="kb.view",
        category="knowledge",
        additional_search_text="chi tiết tài liệu tri thức document get document metadata",
        tags=["knowledge", "document", "rag"],
    )

    tool_registry.register(
        name="document.get_chunks",
        description="Truy xuất các đoạn phân đoạn (chunks) thực tế của một tài liệu để kiểm tra tính toàn vẹn RAG.",
        handler=get_document_chunks,
        input_schema=ToolInputSchema(
            properties={
                "document_id": {"type": "string", "description": "UUID của tài liệu"},
                "limit": {"type": "integer", "description": "Số lượng chunk tối đa cần lấy (mặc định 10)"},
                "offset": {"type": "integer", "description": "Vị trí bắt đầu (phân trang)"},
            },
            required=["document_id"],
        ),
        required_permission="kb.view",
        category="knowledge",
        additional_search_text="xem chunks phân đoạn tài liệu tri thức provenance get chunks",
        tags=["knowledge", "chunks", "rag"],
    )

