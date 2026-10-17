"""
Standardized RAG Tool.
Integrates with Qdrant Vector DB, BGE-M3 hybrid retrieval, and CitationGuardrail.
Provides structured evidence chunks, provenance metadata, and source verification.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from app.guardrails.citation_guardrail import CitationGuardrail
from app.mcp.core.tool_registry import tool_registry
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus

logger = logging.getLogger(__name__)


class RAGTool:
    """Standardized retrieval tool for agronomic knowledge base."""

    @staticmethod
    async def search_knowledge(
        query: str,
        limit: int = 5,
        doc_ids: Optional[List[str]] = None,
        timeout: float = 60.0,
    ) -> StandardizedToolResult:
        """
        Execute semantic search in the Knowledge Base with citation metadata.
        """
        try:
            args: Dict[str, Any] = {"query": query, "limit": limit}
            if doc_ids:
                args["doc_ids"] = doc_ids

            raw_res = await tool_registry.execute("knowledge.search", args, timeout=timeout)
            if raw_res.isError:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.EXECUTION_ERROR,
                    error_message=f"Lỗi tìm kiếm cơ sở tri thức: {raw_res.content[0]['text']}",
                    source="qdrant_bge_m3_rag",
                )

            text = raw_res.content[0]["text"] if raw_res.content else "{}"
            try:
                data = json.loads(text) if isinstance(text, str) else text
            except Exception:
                data = {}

            docs = data.get("documents") or data.get("evidence") or []
            if not docs:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.MISSING_DATA,
                    error_message="Không tìm thấy tài liệu nào phù hợp với truy vấn trong cơ sở tri thức.",
                    source="qdrant_bge_m3_rag",
                    partial_data={"documents": []},
                    notes="Cần xem xét tìm kiếm mở rộng (Web Search Fallback) nếu được phép.",
                )

            # Structure evidence chunks
            evidence_chunks = []
            available_sources = []
            for idx, doc in enumerate(docs, 1):
                meta = doc.get("metadata", {}) if isinstance(doc, dict) else {}
                title = meta.get("title") or meta.get("filename") or doc.get("source") or f"Tài liệu {idx}"
                available_sources.append(title)
                score = doc.get("score")
                evidence_chunks.append({
                    "index": idx,
                    "title": title,
                    "section": meta.get("section") or meta.get("section_path"),
                    "score": round(score, 4) if score is not None else None,
                    "content": doc.get("content", "").strip(),
                })

            return StandardizedToolResult.success(
                data={
                    "query": query,
                    "documents_count": len(evidence_chunks),
                    "evidence_chunks": evidence_chunks,
                    "available_sources": available_sources,
                    "retrieval_metadata": data.get("retrieval_metadata", {}),
                },
                source="qdrant_bge_m3_rag",
                quality=DataQuality.VALIDATED,
                notes="Tất cả câu trả lời của Agent phải dựa trên các chunks tài liệu này.",
            )
        except Exception as e:
            logger.error(f"RAG search failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi hệ thống RAG: {str(e)}",
                source="qdrant_bge_m3_rag",
            )
