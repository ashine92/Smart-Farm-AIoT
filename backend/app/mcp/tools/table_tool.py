"""
Table Tool - Deterministic Table QA and Numerical Verification through MCP.
Queries Structured Table JSON for exact lookups, arithmetic aggregations,
and cell-level provenance with bounding boxes.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.rag.document_intelligence.table_qa_engine import TableQAEngine
from app.rag.document_intelligence.citation_manager import TableCitationManager

logger = logging.getLogger(__name__)


def _get_shared_kb_dir() -> Path:
    return Path(settings.knowledge_base_dir).resolve()


def _get_review_kb_dir() -> Path:
    return Path(settings.knowledge_review_dir).resolve()


def _extract_tables_from_markdown_file(md_path: Path, doc_id: str) -> Optional[Dict[str, Any]]:
    """Synthesize structured tables from Markdown pipe tables when tables.json is absent (e.g. LlamaCloud parse)."""
    if not md_path.exists():
        return None
    try:
        content = md_path.read_text(encoding="utf-8", errors="replace")
        lines = content.splitlines()
        tables: List[Dict[str, Any]] = []
        current_heading = "Bảng số liệu kỹ thuật"
        idx = 0
        while idx < len(lines):
            line = lines[idx].strip()
            if line.startswith("#"):
                current_heading = line.lstrip("#").replace("*", "").strip()
                idx += 1
                continue
            if line.startswith("|") and line.endswith("|") and idx + 1 < len(lines):
                sep_line = lines[idx + 1].strip()
                if sep_line.startswith("|") and "-" in sep_line:
                    headers = [c.strip().replace("*", "") for c in line.strip("|").split("|")]
                    rows_data = []
                    cells_data = []
                    r_idx = 0
                    idx += 2
                    while idx < len(lines) and lines[idx].strip().startswith("|"):
                        r_cells = [c.strip().replace("*", "") for c in lines[idx].strip().strip("|").split("|")]
                        row_dict = {}
                        for c_i, h_name in enumerate(headers):
                            col_key = h_name or f"col_{c_i}"
                            val = r_cells[c_i] if c_i < len(r_cells) else ""
                            row_dict[col_key] = val
                            cells_data.append({
                                "row_index": r_idx,
                                "col_index": c_i,
                                "column_name": col_key,
                                "raw_text": val,
                                "page_number": 1,
                            })
                        rows_data.append(row_dict)
                        r_idx += 1
                        idx += 1
                    if rows_data:
                        tbl_id = f"md_table_{len(tables) + 1}"
                        tables.append({
                            "table_id": tbl_id,
                            "title": current_heading,
                            "page_numbers": [1],
                            "columns": [{"name": h or f"col_{i}", "index": i} for i, h in enumerate(headers)],
                            "rows": rows_data,
                            "cells": cells_data,
                        })
                    continue
            idx += 1
        if tables:
            return {"document_id": doc_id, "tables": tables}
    except Exception as e:
        logger.error(f"Error extracting markdown tables from {md_path}: {e}")
    return None


def _load_document_tables(doc_id: str) -> Optional[Dict[str, Any]]:
    """Loads tables.json from shared knowledge base or review staging, falling back to Markdown table extraction."""
    shared_path = _get_shared_kb_dir() / "documents" / doc_id / "tables.json"
    if shared_path.exists():
        try:
            with open(shared_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error reading shared tables.json for doc {doc_id}: {e}")

    review_path = _get_review_kb_dir() / doc_id / "tables.json"
    if review_path.exists():
        try:
            with open(review_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error reading review tables.json for doc {doc_id}: {e}")

    for md_candidate in (
        _get_shared_kb_dir() / "documents" / doc_id / "content.md",
        _get_review_kb_dir() / doc_id / "content.md",
    ):
        synthesized = _extract_tables_from_markdown_file(md_candidate, doc_id)
        if synthesized:
            return synthesized

    return None


async def query_table(
    query: str,
    operation: str = "lookup",
    target_column: Optional[str] = None,
    row_query: Optional[str] = None,
    row_query_2: Optional[str] = None,
    table_id: Optional[str] = None,
    doc_ids: Optional[List[str]] = None,
    project_ids: Optional[List[str]] = None,
    filters: Optional[List[Dict[str, Any]]] = None,
) -> MCPToolResult:
    """
    Executes deterministic Table QA on Structured Table JSON without LLM hallucination.
    """
    try:
        from uuid import UUID
        try:
            doc_ids=[UUID(str(value)) for value in doc_ids] if doc_ids else None
            project_ids=[UUID(str(value)) for value in project_ids] if project_ids else None
        except (ValueError,TypeError):
            return MCPToolResult.error('INVALID_ENTITY_ID: Cần UUID tài liệu/project thật trước khi truy vấn bảng.')
        from app.core.database import get_session_context
        from sqlalchemy import select
        from app.models.knowledge import KnowledgeDocument
        from app.models.enums import EmbeddingStatus, ApprovalStatus, PublicationStatus

        # 1. Authorize and resolve eligible documents
        async with get_session_context() as db:
            stmt = select(KnowledgeDocument.id, KnowledgeDocument.title).filter(
                KnowledgeDocument.is_active == True,
                KnowledgeDocument.approval_status == ApprovalStatus.APPROVED,
                KnowledgeDocument.publication_status == PublicationStatus.PUBLISHED,
            )
            if project_ids:
                stmt = stmt.filter(KnowledgeDocument.project_id.in_(project_ids))
            if doc_ids:
                stmt = stmt.filter(KnowledgeDocument.id.in_(doc_ids))

            res = await db.execute(stmt)
            eligible_docs = {str(row[0]): row[1] for row in res.all()}

        if not eligible_docs:
            return MCPToolResult.json_result({
                "status": "db_no_documents",
                "message": "Không tìm thấy tài liệu bảng biểu hợp lệ (đã được phê duyệt và phát hành) trong cơ sở tri thức.",
                "has_sufficient_evidence": False,
                "evidence": []
            })

        # 2. Search for matching table across eligible documents
        matched_table = None
        matched_doc_id = None
        matched_tables_registry = None

        norm_q = query.lower()

        for d_id, doc_title in eligible_docs.items():
            tables_data = _load_document_tables(d_id)
            if not tables_data:
                continue

            for tbl in tables_data.get("tables", []):
                tbl_id_curr = tbl.get("table_id")
                tbl_title_curr = tbl.get("title", "").lower()

                # Match by explicit table_id
                if table_id and tbl_id_curr == table_id:
                    matched_table = tbl
                    matched_doc_id = d_id
                    matched_tables_registry = tables_data
                    break

                # Match by table title or query keywords
                if norm_q and (tbl_title_curr in norm_q or norm_q in tbl_title_curr):
                    matched_table = tbl
                    matched_doc_id = d_id
                    matched_tables_registry = tables_data
                    break

                # Match if columns contain target_column
                if target_column:
                    col_names = [c.get("name", "").lower() for c in tbl.get("columns", [])]
                    if any(target_column.lower() in cn for cn in col_names):
                        matched_table = tbl
                        matched_doc_id = d_id
                        matched_tables_registry = tables_data
                        break

            if matched_table:
                break

        # Fallback to first available table in eligible docs if specific table not matched
        if not matched_table:
            for d_id in eligible_docs:
                tables_data = _load_document_tables(d_id)
                if tables_data and tables_data.get("tables"):
                    matched_table = tables_data["tables"][0]
                    matched_doc_id = d_id
                    matched_tables_registry = tables_data
                    break

        if not matched_table:
            return MCPToolResult.json_result({
                "status": "table_not_found",
                "message": f"Không tìm thấy cấu trúc bảng dữ liệu phù hợp với truy vấn '{query}'",
                "has_sufficient_evidence": False,
                "evidence": []
            })

        # 3. Execute deterministic calculation via TableQAEngine
        qa_result = TableQAEngine.execute_query(
            table=matched_table,
            operation=operation,
            target_column=target_column,
            row_query=row_query or query,
            row_query_2=row_query_2,
            filters=filters,
        )

        # 4. Validate evidence
        validated_evidence = []
        for ev in qa_result.get("evidence", []):
            is_valid, err = TableCitationManager.validate_evidence(ev, matched_tables_registry)
            if is_valid:
                validated_evidence.append(ev)
            else:
                logger.warning(f"Cell evidence validation warning: {err}")

        qa_result["evidence"] = validated_evidence
        from app.citations.provenance import record_source, record_reference, capture, public_value
        record_source('table_cells','Ô/hàng/cột bảng đã qua TableCitationManager',state='derived',
            scope={'document_id':matched_doc_id},fields=[{'parameter':'evidence','value':validated_evidence}])
        record_reference({'document_id':matched_doc_id,'title':eligible_docs.get(matched_doc_id),
            'verification':'retrieved','supports':'Phép tính '+operation+' trên các ô được kiểm tra trong evidence; không xác nhận toàn bộ tài liệu.'})
        if capture.get() is not None:
            capture.get().setdefault('transformations',[]).append({'method':'TableQAEngine.'+operation,
                'inputs':public_value(validated_evidence),'outputs':public_value(qa_result),
                'limitations':['Chỉ các ô trong evidence đã qua kiểm tra cấu trúc.']})
        qa_result["has_sufficient_evidence"] = bool(validated_evidence)
        qa_result["document_id"] = matched_doc_id
        qa_result["document_title"] = eligible_docs.get(matched_doc_id, "Tài liệu kỹ thuật")

        if validated_evidence:
            qa_result["citation_reference"] = TableCitationManager.build_citation_reference(validated_evidence[0])

        return MCPToolResult.json_result(qa_result)

    except Exception as e:
        logger.error(f"Table QA tool error: {e}", exc_info=True)
        return MCPToolResult.error('TABLE_QUERY_FAILED: Chưa đọc được cấu trúc bảng. Chi tiết kỹ thuật được giữ trong nhật ký backend.')


def register_table_tools() -> None:
    """Registers table tools with MCP registry."""
    tool_registry.register(
        name="table.query",
        description=(
            "Truy vấn và tính toán số liệu bảng kỹ thuật nông nghiệp một cách XÁC ĐỊNH (LOOKUP, SUM, AVG, MIN, MAX, COMPARE, COUNT). "
            "Sử dụng công cụ này khi người dùng hỏi các số liệu bảng biểu chính xác (ví dụ hệ số Kc, liều lượng phân bón NPK, mật độ trồng, chồi giống, ngưỡng IoT)."
        ),
        handler=query_table,
        input_schema=ToolInputSchema(
            properties={
                "query": {"type": "string", "description": "Câu hỏi hoặc từ khóa đối tượng cần tra cứu trong bảng."},
                "operation": {
                    "type": "string",
                    "description": "Loại phép toán xác định: 'lookup', 'sum', 'avg', 'min', 'max', 'compare', 'count', 'filter', 'cross_page_lookup', 'cross_page_aggregation'",
                    "default": "lookup",
                    "enum": ["lookup", "sum", "avg", "min", "max", "compare", "count", "filter", "cross_page_lookup", "cross_page_aggregation"]
                },
                "target_column": {"type": "string", "description": "Tên cột cần tra cứu hoặc tính toán (ví dụ: 'Kc', 'Khối lượng chồi (gam)', 'K2O', 'Thời gian')."},
                "row_query": {"type": "string", "description": "Tên hàng hoặc giai đoạn cần tra (ví dụ: 'Giữa vụ', 'Chồi ngọn', 'Bón lót')."},
                "row_query_2": {"type": "string", "description": "Đối tượng thứ hai (khi sử dụng operation='compare')."},
                "table_id": {"type": "string", "description": "ID bảng cụ thể (nếu đã biết từ kết quả tìm kiếm trước)."},
                "doc_ids": {"type": "array", "description": "Danh sách ID tài liệu được chọn để lọc (tùy chọn)."},
                "project_ids": {"type": "array", "description": "Danh sách ID của knowledge project (tùy chọn)."},
            },
            required=["query"],
        ),
        required_permission="kb.view",
    )
