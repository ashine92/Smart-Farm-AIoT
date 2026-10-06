"""
RAG Tool - Vector database search through MCP.
"""

import logging
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.rag.pipeline import RAGPipeline

logger = logging.getLogger(__name__)

# Initialize pipeline lazily to avoid loading heavy models during import
_rag_pipeline = None


def get_rag_pipeline() -> RAGPipeline:
    global _rag_pipeline
    if _rag_pipeline is None:
        _rag_pipeline = RAGPipeline()
    return _rag_pipeline


async def search_knowledge(
    query: str,
    limit: int = 3,
    doc_ids: Optional[list] = None,
    project_ids: Optional[list] = None,
) -> MCPToolResult:
    """Search the knowledge base for farming techniques and manuals with selective documents filter."""
    try:
        from app.core.database import get_session_context
        from sqlalchemy import select
        from app.models.knowledge import KnowledgeDocument
        from app.models.enums import EmbeddingStatus, ApprovalStatus, PublicationStatus
        
        async with get_session_context() as db:
            stmt = select(KnowledgeDocument.id).filter(
                KnowledgeDocument.is_active == True,
                KnowledgeDocument.embedding_status == EmbeddingStatus.COMPLETED,
                KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
                KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED,
            )
            if project_ids:
                stmt = stmt.filter(KnowledgeDocument.project_id.in_(project_ids))
            
            # If doc_ids were provided in arguments, intersect with eligible docs
            if doc_ids:
                stmt = stmt.filter(KnowledgeDocument.id.in_(doc_ids))
                
            res = await db.execute(stmt)
            fetched_doc_ids = [str(d) for d in res.scalars().all()]
            
            if not fetched_doc_ids:
                return MCPToolResult.json_result({"message": "Không tìm thấy tài liệu hợp lệ nào trong cơ sở tri thức."})
                
            doc_ids = fetched_doc_ids

        # Truncate excessively long queries from LLM to prevent BGE-M3 CPU timeout.
        # BGE-M3 on CPU is very slow with long text (560M params).
        # Keep only the first 80 characters (approx 15-20 Vietnamese words) for optimal embedding speed.
        MAX_QUERY_LEN = 80
        original_query = query
        if len(query) > MAX_QUERY_LEN:
            # Try to cut at the last space before the limit to avoid splitting words
            cut_pos = query[:MAX_QUERY_LEN].rfind(' ')
            if cut_pos > 20:
                query = query[:cut_pos]
            else:
                query = query[:MAX_QUERY_LEN]
            logger.info(f"RAG query truncated: '{original_query[:100]}...' -> '{query}'")

        # Cap limit to avoid excessive processing on CPU
        limit = min(limit, 5)

        pipeline = get_rag_pipeline()
        results = await pipeline.search(query=query, limit=limit, doc_ids=doc_ids)
        
        if not results or not results.get("evidence"):
            return MCPToolResult.json_result({
                "message": "Không tìm thấy tài liệu phù hợp hoặc các tài liệu tìm thấy không đủ độ tin cậy (dưới ngưỡng threshold) trong cơ sở tri thức.",
                "has_sufficient_evidence": False
            })
            
        # explicitly set has_sufficient_evidence for Agent
        results["has_sufficient_evidence"] = True
        return MCPToolResult.json_result(results)
    except Exception as e:
        logger.error(f"RAG search error: {e}")
        return MCPToolResult.error(f"Knowledge search failed: {str(e)}")


def register_rag_tools() -> None:
    """Register RAG tools with the MCP tool registry."""
    tool_registry.register(
        name="knowledge.search",
        description="Tra cứu cơ sở tri thức nông nghiệp, tài liệu quy trình canh tác dứa và cẩm nang sâu bệnh (đặc biệt là bệnh Wilt).",
        handler=search_knowledge,
        input_schema=ToolInputSchema(
            properties={
                "query": {"type": "string", "description": "Câu hỏi hoặc từ khóa kỹ thuật cần tra cứu (LƯU Ý: Phải viết CỰC KỲ NGẮN GỌN, dùng từ khóa cốt lõi, không đưa cả một đoạn văn dài hoặc liệt kê quá nhiều vào đây để tránh quá tải)."},
                "limit": {"type": "integer", "description": "Số lượng đoạn trích tối đa", "default": 3},
                "doc_ids": {"type": "array", "description": "Danh sách ID tài liệu được chọn để lọc (tùy chọn)"},
                "project_ids": {"type": "array", "description": "Danh sách ID của knowledge project (tùy chọn)"},
            },
            required=["query"],
        ),
        required_permission="kb.view",
    )

