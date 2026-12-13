"""
Knowledge Base Document & Chunks MCP Tools.
Implements:
- document.get: Retrieve knowledge document metadata and optionally its evidence chunks for provenance & citations.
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


async def get_document(
    document_id: str,
    include_chunks: bool = False,
    limit: int = 5,
    offset: int = 0,
) -> MCPToolResult:
    """
    Get metadata for a knowledge document, and optionally retrieve its indexed text chunks
    to provide verifiable provenance and evidence citations in a single round-trip.
    """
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

        from app.mcp.tools.document_scope import document_visible
        ctx=current_tool_context.get()
        if not document_visible(doc,ctx.user_id,ctx.user_role):
            return MCPToolResult.error(f"Không tìm thấy tài liệu với ID: {document_id}")

        doc_data: Dict[str, Any] = {
            "id": str(doc.id),
            "title": doc.title,
            "source_type": doc.source_type.value if hasattr(doc.source_type, "value") else str(doc.source_type),
            "chunk_count": doc.chunk_count,
            "is_active": doc.is_active,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "project_id": str(doc.project_id) if hasattr(doc, "project_id") and doc.project_id else None,
        }
        from app.citations.provenance import document_reference
        document_reference(doc)

        # If evidence chunks are requested (or when called via document.get_chunks alias)
        if include_chunks:
            chunks_query = (
                select(KnowledgeChunk)
                .where(KnowledgeChunk.document_id == doc_uuid)
                .order_by(KnowledgeChunk.chunk_index.asc())
                .offset(offset)
                .limit(max(1, min(limit or 5, 20)))
            )
            chunks_res = await session.execute(chunks_query)
            chunks = chunks_res.scalars().all()
            for chunk in chunks:
                metadata=chunk.metadata_ or {}
                document_reference(doc,chunk_id=str(chunk.id),snippet=metadata.get('text') or chunk.text_preview,
                                   page=metadata.get('page'),section=chunk.section_path)

            doc_data["chunks"] = [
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
            doc_data["returned_chunks"] = len(doc_data["chunks"])
            doc_data["offset"] = offset

        return MCPToolResult.json_result(doc_data)


def register_document_tools() -> None:
    """Register unified Document inspection tool into MCP registry."""
    tool_registry.register(
        name="document.get",
        description=(
            "Lấy thông tin metadata của tài liệu trong Cơ sở tri thức, kèm tùy chọn trích xuất "
            "các đoạn phân đoạn (chunks) làm bằng chứng/trích dẫn xác thực nguồn tài liệu."
        ),
        handler=get_document,
        input_schema=ToolInputSchema(
            properties={
                "document_id": {"type": "string", "description": "UUID của tài liệu cần tra cứu"},
                "include_chunks": {
                    "type": "boolean",
                    "description": "Đặt true nếu cần lấy kèm các đoạn văn bản (chunks) làm bằng chứng trích dẫn",
                    "default": False,
                },
                "limit": {"type": "integer", "description": "Số lượng chunk tối đa khi include_chunks=true (mặc định 5)", "default": 5},
                "offset": {"type": "integer", "description": "Vị trí bắt đầu phân trang chunk", "default": 0},
            },
            required=["document_id"],
        ),
        required_permission="kb.view",
        category="knowledge",
        aliases=["document.get_chunks", "document.get_detail"],
        additional_search_text="chi tiết tài liệu tri thức xem chunks phân đoạn bằng chứng trích dẫn document get metadata chunks provenance",
        tags=["knowledge", "document", "rag", "provenance"],
    )
