"""
Standardized Table QA Tool for Farm AI Agent.
Interfaces with MCP table.query tool and provides structured evidence cells and citations.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from app.mcp.core.tool_registry import tool_registry
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus

logger = logging.getLogger(__name__)


class TableQATool:
    """Standardized deterministic table calculation and lookup tool for Agent Orchestrator."""

    @staticmethod
    async def query_table(
        query: str,
        operation: str = "lookup",
        target_column: Optional[str] = None,
        row_query: Optional[str] = None,
        row_query_2: Optional[str] = None,
        table_id: Optional[str] = None,
        doc_ids: Optional[List[str]] = None,
        timeout: float = 30.0,
    ) -> StandardizedToolResult:
        """
        Executes deterministic table lookup or calculation.
        """
        try:
            args: Dict[str, Any] = {
                "query": query,
                "operation": operation,
            }
            if target_column:
                args["target_column"] = target_column
            if row_query:
                args["row_query"] = row_query
            if row_query_2:
                args["row_query_2"] = row_query_2
            if table_id:
                args["table_id"] = table_id
            if doc_ids:
                args["doc_ids"] = doc_ids

            raw_res = await tool_registry.execute("table.query", args, timeout=timeout)
            if raw_res.isError:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.EXECUTION_ERROR,
                    error_message=f"Lỗi truy vấn bảng kỹ thuật: {raw_res.content[0]['text']}",
                    source="table_qa_engine",
                )

            text = raw_res.content[0]["text"] if raw_res.content else "{}"
            try:
                data = json.loads(text) if isinstance(text, str) else text
            except Exception:
                data = {}

            status = data.get("status")
            if status == "success":
                evidence = data.get("evidence", [])
                return StandardizedToolResult.success(
                    data=data,
                    source="table_qa_engine",
                    quality=DataQuality.VALIDATED,
                    notes=f"Kết quả được tính toán và kiểm chứng từ bảng '{data.get('table_title')}'. "
                          f"Trích dẫn: {data.get('citation_reference', '')}",
                )
            elif status in ("not_found", "table_not_found"):
                return StandardizedToolResult.error_result(
                    status=ToolStatus.MISSING_DATA,
                    error_message=data.get("message", "Không tìm thấy dữ liệu bảng phù hợp."),
                    source="table_qa_engine",
                    partial_data=data,
                )
            else:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.EXECUTION_ERROR,
                    error_message=data.get("message", "Lỗi xử lý bảng."),
                    source="table_qa_engine",
                    partial_data=data,
                )

        except Exception as e:
            logger.error(f"TableQATool failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi hệ thống Table QA: {str(e)}",
                source="table_qa_engine",
            )
