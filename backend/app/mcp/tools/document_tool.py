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
    document_id: Optional[str] = None,
    include_chunks: bool = False,
    limit: int = 5,
    offset: int = 0,
    document_name: Optional[str] = None,
) -> MCPToolResult:
    """
    Get metadata for a knowledge document, and optionally retrieve its indexed text chunks
    to provide verifiable provenance and evidence citations in a single round-trip.
    """
    try:
        _enforce_kb_permission()
    except (ValueError, PermissionError) as e:
        return MCPToolResult.error(str(e))

    if not document_id:
        return await find_documents(document_name or '')
    try:
        doc_uuid = uuid.UUID(document_id)
    except (ValueError, TypeError):
        return MCPToolResult.error('INVALID_ENTITY_ID: Cần UUID tài liệu từ catalog, không dùng evidence ID. Hãy tìm theo tên tài liệu trước.')

    async with get_session_context() as session:
        from app.mcp.tools.document_scope import readable_documents
        query = readable_documents().where(KnowledgeDocument.id == doc_uuid)
        result = await session.execute(query)
        doc = result.scalar_one_or_none()

        from app.mcp.tools.document_scope import document_visible
        ctx=current_tool_context.get()
        if not document_visible(doc,ctx.user_id,ctx.user_role):
            return MCPToolResult.error(f"Không tìm thấy tài liệu với ID: {document_id}")

        from app.citations.provenance import document_reference
        document_reference(doc)

        doc_data: Dict[str, Any] = {
            "id": str(doc.id),
            "title": doc.title,
            "source_type": doc.source_type.value if hasattr(doc.source_type, "value") else str(doc.source_type),
            "chunk_count": doc.chunk_count,
            "is_active": doc.is_active,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
            "project_id": str(doc.project_id) if hasattr(doc, "project_id") and doc.project_id else None,
            "source_url":doc.source_url,
        }
        from app.citations.provenance import document_reference
        document_reference(doc)
        from app.citations.pdf_page_resolver import locate_document_pdf_path
        pdf=locate_document_pdf_path(doc_id=str(doc.id),original_file_path=doc.original_file_path,file_path=doc.file_path)
        if pdf:doc_data['view_url']=f'/api/v1/knowledge/documents/{doc.id}/pdf'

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
                    "text": (c.metadata_ or {}).get('text') or c.text_preview or '',
                    "content_complete": bool((c.metadata_ or {}).get('text')),
                    "page": (c.metadata_ or {}).get('page'),
                }
                for c in chunks
            ]
            doc_data["returned_chunks"] = len(doc_data["chunks"])
            doc_data["offset"] = offset
            doc_data['has_more'] = offset + len(chunks) < doc.chunk_count
            doc_data['read_scope'] = 'ordered_chunks'
            doc_data['warnings'] = ['CHUNK_PREVIEW_ONLY'] if any(not c['content_complete'] for c in doc_data['chunks']) else []

        return MCPToolResult.json_result(doc_data)


async def find_documents(query: str, limit: int = 10) -> MCPToolResult:
    try:
        _enforce_kb_permission()
    except (ValueError, PermissionError) as error:
        return MCPToolResult.error(str(error))
    from app.mcp.tools.document_scope import readable_documents, document_identity
    if not query.strip():
        return MCPToolResult.json_result({'status':'clarification_required','message':'Bạn muốn đọc tài liệu nào? Hãy nêu tên tài liệu.'})
    async with get_session_context() as session:
        from app.agents.action_contract import words
        terms=set(words(query).split())
        catalog=(await session.execute(readable_documents().order_by(KnowledgeDocument.title,KnowledgeDocument.id))).scalars().all()
        # Catalog title matching, not a tool router or full-text chunk retrieval.
        rows=[d for d in catalog if terms <= set(words(d.title).split())][:max(1,min(limit,20))]
    return MCPToolResult.json_result({'status':'clarification_required' if len(rows)>1 else 'success' if rows else 'not_found','entity_type':'document',
        'documents':[document_identity(d) for d in rows], 'returned_count':len(rows),
        'message':'Có nhiều tài liệu phù hợp. Hãy chọn tên/ID chính xác trong bảng trước khi đọc.' if len(rows)>1 else 'Catalog tài liệu được phép đọc; chưa đọc nội dung.' if rows else 'Không tìm thấy tài liệu đã phát hành phù hợp với tên này.'})


def register_document_tools() -> None:
    """Register unified Document inspection tool into MCP registry."""
    tool_registry.register(name='document.find', description='Tìm UUID tài liệu thật theo tên trong catalog đã duyệt/phát hành; không đọc nội dung, không tìm toàn văn.',
        handler=find_documents,input_schema=ToolInputSchema(properties={'query':{'type':'string'},'limit':{'type':'integer','default':10}},required=['query']),
        required_permission='kb.view',category='knowledge',operation_kind='document_lookup',tags=['document','catalog','tên tài liệu'])
    tool_registry.register(
        name="document.get",
        description=(
            "Lấy thông tin metadata của tài liệu trong Cơ sở tri thức, kèm tùy chọn trích xuất "
            "các đoạn phân đoạn (chunks) làm bằng chứng/trích dẫn xác thực nguồn tài liệu."
        ),
        handler=get_document,
        input_schema=ToolInputSchema(
            properties={
                "document_id": {"type": "string", "format":"uuid", "x-entity-collection":"documents", "description": "UUID của tài liệu cần tra cứu"},
                "document_name": {"type":"string","description":"Tên tài liệu nếu chưa biết UUID; chỉ tra catalog, chưa đọc nội dung."},
                "include_chunks": {
                    "type": "boolean",
                    "description": "Đặt true nếu cần lấy kèm các đoạn văn bản (chunks) làm bằng chứng trích dẫn",
                    "default": False,
                },
                "limit": {"type": "integer", "description": "Số lượng chunk tối đa khi include_chunks=true (mặc định 5)", "default": 5},
                "offset": {"type": "integer", "description": "Vị trí bắt đầu phân trang chunk", "default": 0},
            },
            required=[],
        ),
        required_permission="kb.view",
        category="knowledge",
        operation_kind="document_read",
        aliases=["document.get_chunks", "document.get_detail"],
        additional_search_text="chi tiết tài liệu tri thức xem chunks phân đoạn bằng chứng trích dẫn document get metadata chunks provenance",
        tags=["knowledge", "document", "rag", "provenance"],
    )
