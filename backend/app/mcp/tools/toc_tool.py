"""
TOC Tool - Document Navigation & Section Lookup through MCP.
Queries Structured TOC JSON for document structure questions, chapter/section locations,
and target page navigation without hallucinating page numbers.
"""

import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


def _get_shared_kb_dir() -> Path:
    return Path(settings.knowledge_base_dir).resolve()


def _get_review_kb_dir() -> Path:
    return Path(settings.knowledge_review_dir).resolve()


def _extract_toc_from_markdown_file(md_path: Path, doc_id: str) -> Optional[Dict[str, Any]]:
    """Synthesize structured TOC entries from Markdown headings when toc.json is not present (e.g., LlamaCloud parse)."""
    if not md_path.exists():
        return None
    try:
        content = md_path.read_text(encoding="utf-8", errors="replace")
        entries: List[Dict[str, Any]] = []
        heading_stack=[]
        heading_pattern = re.compile(r"^(#{1,4})\s+(.+)$")
        num_pattern = re.compile(r"^(?:\*\*)?([IVXLCDM]+|\d+(?:\.\d+)*)[\.\-\)]*\s*(.+)$")

        for idx, raw_line in enumerate(content.splitlines(), start=1):
            m = heading_pattern.match(raw_line.strip())
            if not m:
                continue
            level = len(m.group(1))
            clean_title = re.sub(r"\*+", "", m.group(2)).strip()
            if not clean_title or clean_title == "***":
                continue
            heading_stack=[entry for entry in heading_stack if entry[0]<level]
            heading_stack.append((level,clean_title))

            sec_num = None
            nm = num_pattern.match(clean_title)
            if nm:
                sec_num = nm.group(1).strip(".")

            entries.append({
                "entry_id": f"md_sec_{len(entries) + 1}",
                "number": sec_num,
                "title": clean_title,
                "section_path":[title for _,title in heading_stack],
                "level": level,
                "target_printed_page": None,
                "target_pdf_page": None,
                "resolution_status": "resolved_from_markdown",
                "source_pdf_page": None,
            })

        if entries:
            return {"document_id": doc_id, "toc_entries": entries, "source": "markdown_headings"}
    except Exception as e:
        logger.error(f"Error extracting TOC from markdown {md_path}: {e}")
    return None


def _load_document_toc(doc_id: str) -> Optional[Dict[str, Any]]:
    """Loads toc.json from shared knowledge base or review staging, falling back to Markdown heading extraction."""
    shared_path = _get_shared_kb_dir() / "documents" / doc_id / "toc.json"
    if shared_path.exists():
        try:
            with open(shared_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error reading shared toc.json for doc {doc_id}: {e}")

    review_path = _get_review_kb_dir() / doc_id / "toc.json"
    if review_path.exists():
        try:
            with open(review_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Error reading review toc.json for doc {doc_id}: {e}")

    # Fallback: synthesize TOC from normalized content.md (LlamaCloud v2 / Markdown documents)
    for md_candidate in (
        _get_shared_kb_dir() / "documents" / doc_id / "content.md",
        _get_review_kb_dir() / doc_id / "content.md",
    ):
        synthesized = _extract_toc_from_markdown_file(md_candidate, doc_id)
        if synthesized:
            return synthesized

    return None


async def query_document_toc(
    query: str,
    doc_id: Optional[str] = None,
    section_number: Optional[str] = None,
    **kwargs: Any,
) -> MCPToolResult:
    """
    Looks up sections, chapters, and page locations in the Structured Table of Contents.
    """
    try:
        from app.mcp.tools.document_tool import get_document
        from app.agents.knowledge_fallback import parse_tool_result
        if not doc_id:
            return MCPToolResult.json_result({'status':'clarification_required','message':'Hãy chọn tài liệu để tra mục lục; chưa chọn tài liệu mặc định.'})
        import uuid
        try: target_doc_id = str(uuid.UUID(doc_id))
        except (ValueError,TypeError): return MCPToolResult.error('INVALID_ENTITY_ID: Cần UUID tài liệu thật.')
        permission_result = await get_document(target_doc_id)
        if permission_result.isError: return permission_result
        toc_data = _load_document_toc(target_doc_id)
        if not toc_data or "toc_entries" not in toc_data:
            return MCPToolResult.error(f"Không có dữ liệu mục lục (toc.json) cho tài liệu {target_doc_id}.")

        entries = toc_data.get("toc_entries", [])
        matched_entries = []

        q_lower = query.lower().strip()
        sec_num_clean = section_number.strip().rstrip(".") if section_number else None

        hierarchy=[]
        for entry in entries:
            num = entry.get("number")
            title = entry.get("title", "")
            title_lower = title.lower()
            level=entry.get('level') or 1
            hierarchy=[parent for parent in hierarchy if parent[0]<level]
            hierarchy.append((level,title))

            is_match = False

            # Direct section number match (e.g. "2.4.3")
            if sec_num_clean and num and (num == sec_num_clean or num.startswith(sec_num_clean+'.')):
                is_match = True
            elif sec_num_clean and re.match(re.escape(sec_num_clean)+r'(?:\b|\.)',title):
                is_match = True
            elif q_lower and (q_lower in title_lower or (num and re.search(r'(?<!\w)'+re.escape(num.lower())+r'(?!\w)',q_lower))):
                is_match = True

            if is_match:
                matched_entries.append({
                    "entry_id": entry.get("entry_id"),
                    "number": entry.get("number"),
                    "title": entry.get("title"),
                    "section_path":entry.get('section_path') or [parent_title for _,parent_title in hierarchy],
                    "level": entry.get("level"),
                    "target_printed_page": entry.get("target_printed_page"),
                    "target_pdf_page": entry.get("target_pdf_page"),
                    "resolution_status": entry.get("resolution_status"),
                    "source_pdf_page": entry.get("source_pdf_page"),
                })

        # If user asked for all chapters / outline (e.g. "có những chương nào")
        if not matched_entries and any(k in q_lower for k in ["chương nào", "các chương", "tất cả mục", "toàn bộ mục lục", "mục lục"]):
            matched_entries = [
                {
                    "number": e.get("number"),
                    "title": e.get("title"),
                    "level": e.get("level"),
                    "target_printed_page": e.get("target_printed_page"),
                    "target_pdf_page": e.get("target_pdf_page"),
                }
                for e in entries if e.get("level") == 1
            ]

        result = {
            "document_id": target_doc_id,
            "total_matches": len(matched_entries),
            "matches": matched_entries,
            "source": toc_data.get("source", "structured_toc_json"),
        }
        from app.citations.provenance import record_source
        record_source('document_structure','Mục lục của tài liệu đã giải quyết',provider=result['source'],
            scope={'document_id':target_doc_id},state='derived',fields=[{'parameter':'matches','value':matched_entries}],
            limitations=['Mục từ Markdown chỉ xác minh tiêu đề; không tự suy ra số trang PDF còn thiếu.'])

        return MCPToolResult.json_result(result)

    except Exception as e:
        logger.error(f"TOC tool error: {e}", exc_info=True)
        return MCPToolResult.error(f"TOC query failed: {str(e)}")


def register_toc_tools() -> None:
    """Registers TOC navigation tools with MCP registry."""
    tool_registry.register(
        name="toc.query",
        description=(
            "Tra cứu vị trí chương, mục, tiểu mục và số trang trong Mục lục (Table of Contents) của tài liệu kỹ thuật. "
            "Sử dụng công cụ này khi người dùng hỏi các câu hỏi điều hướng cấu trúc tài liệu: 'Tài liệu có những chương nào?', "
            "'Mục 2.4.3 có nội dung về chủ đề gì?', 'Quy trình chứng nhận VietGAP nằm ở mục nào?', 'Phần truy xuất nguồn gốc bắt đầu từ trang nào?'."
        ),
        handler=query_document_toc,
        input_schema=ToolInputSchema(
            properties={
                "query": {"type": "string", "description": "Tên chương, mục hoặc nội dung cần tra trong mục lục."},
                "doc_id": {"type": "string", "format":"uuid", "x-entity-collection":"documents", "description": "ID tài liệu (tùy chọn)."},
                "section_number": {"type": "string", "description": "Số hiệu mục cần tìm (ví dụ: '2.4.3', 'II', 'Chương III')."},
            },
            required=["query"],
        ),
        operation_kind="document_toc",
        required_permission="kb.view",
    )
