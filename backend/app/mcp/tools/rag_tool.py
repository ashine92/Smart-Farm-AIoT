"""
RAG Tool - Vector database search through MCP.
"""

import logging
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.rag.pipeline import RAGPipeline
from app.core.config import settings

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
                logger.info("No published knowledge_documents in DB")
                return MCPToolResult.json_result({
                    "status": "no_results",
                    "query": query,
                    "message": "Hiện chưa có tài liệu tri thức nào được duyệt và phát hành trong cơ sở dữ liệu.",
                    "has_sufficient_evidence": False,
                    "documents": [],
                    "evidence": [],
                })
                
            doc_ids = fetched_doc_ids

        # Truncate excessively long queries from LLM to prevent BGE-M3 CPU timeout while preserving key terms.
        # 250 chars easily covers full Vietnamese questions with scientific names (PMWaV, Dysmicoccus).
        MAX_QUERY_LEN = 250
        original_query = query
        if len(query) > MAX_QUERY_LEN:
            cut_pos = query[:MAX_QUERY_LEN].rfind(' ')
            if cut_pos > 30:
                query = query[:cut_pos]
            else:
                query = query[:MAX_QUERY_LEN]
            logger.info(f"RAG query truncated: '{original_query[:100]}...' -> '{query}'")

        # Cap limit to avoid excessive processing on CPU
        limit = min(limit, 5)

        pipeline = get_rag_pipeline()
        results = await pipeline.search(query=query, limit=limit, doc_ids=doc_ids)
        
        status = results.get("status", "no_results") if isinstance(results, dict) else "retrieval_error"
        evidence_list = results.get("evidence", []) if isinstance(results, dict) else []

        if status == "success" and evidence_list:
            results["has_sufficient_evidence"] = True
            results["message"] = f"Tìm thấy {len(evidence_list)} đoạn trích phù hợp có độ tin cậy cao từ cơ sở tri thức."
            return MCPToolResult.json_result(results)
        elif status == "below_threshold":
            return MCPToolResult.json_result({
                "status": "below_threshold",
                "query": query,
                "message": "Tìm thấy một số tài liệu liên quan nhưng độ tin cậy dưới ngưỡng threshold quy định.",
                "has_sufficient_evidence": False,
                "documents": [],
                "evidence": [],
                "retrieval_metadata": results.get("retrieval_metadata", {})
            })
        elif status == "retrieval_error":
            return MCPToolResult.json_result({
                "status": "retrieval_error",
                "query": query,
                "message": f"Lỗi hệ thống khi truy xuất cơ sở tri thức: {results.get('error', 'Unknown error')}",
                "has_sufficient_evidence": False,
                "documents": [],
                "evidence": [],
                "retrieval_metadata": results.get("retrieval_metadata", {})
            })
        else:
            return MCPToolResult.json_result({
                "status": "no_results",
                "query": query,
                "message": "Không tìm thấy tài liệu phù hợp trong cơ sở tri thức.",
                "has_sufficient_evidence": False,
                "documents": [],
                "evidence": [],
                "retrieval_metadata": results.get("retrieval_metadata", {}) if isinstance(results, dict) else {}
            })
    except Exception as e:
        logger.error(f"RAG search error: {e}", exc_info=True)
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
        risk_level="L0",
        category="research",
        aliases=["kb.search", "rag_tool.search_knowledge", "knowledge_base.search"],
        additional_search_text="cơ sở tri thức tài liệu kỹ thuật dứa md2 bệnh thối nõn phytophthora héo đỏ quy trình vietgap sinh lý cam sâu bệnh",
        tags=["knowledge", "rag", "disease", "documents"],
        pin=True,
    )

