"""
Deterministic Table QA Engine (Phase 7).
Executes verified structured queries (LOOKUP, FILTER, COUNT, SUM, AVG, MIN, MAX, ARGMIN, ARGMAX, COMPARE)
on Structured Table JSON without LLM hallucination.
"""

from decimal import Decimal
import logging
import re
from typing import Any, Dict, List, Optional, Tuple, Union

from .models import (
    EvidenceCell,
    LogicalTable,
    TableCell,
    DataType,
)

logger = logging.getLogger(__name__)


class TableQAEngine:
    """
    Deterministic Query and Calculation Engine for Structured Table JSON.
    Guarantees mathematical correctness and full cell-level provenance tracking.
    """

    OPERATIONS = {
        "lookup", "filter", "count", "sum", "avg", "min", "max",
        "argmin", "argmax", "compare", "cross_page_lookup", "cross_page_aggregation"
    }

    @classmethod
    def execute_query(
        cls,
        table: Union[LogicalTable, Dict[str, Any]],
        operation: str,
        target_column: Optional[str] = None,
        row_query: Optional[str] = None,
        row_query_2: Optional[str] = None,
        filters: Optional[List[Dict[str, Any]]] = None,
        match_col_index: int = 0,
    ) -> Dict[str, Any]:
        """
        Executes a deterministic table query with schema validation.
        """
        op = operation.lower().strip()
        if op not in cls.OPERATIONS:
            return {
                "status": "error",
                "message": f"Toán tử không hợp lệ: '{operation}'. Cho phép: {list(cls.OPERATIONS)}",
                "result": None,
                "evidence": []
            }

        # Normalize table input to uniform dict structure
        table_dict = table.to_canonical_dict() if isinstance(table, LogicalTable) else table

        if op in ("lookup", "cross_page_lookup"):
            return cls._op_lookup(table_dict, row_query, target_column, filters, match_col_index)
        elif op == "filter":
            return cls._op_filter(table_dict, filters)
        elif op == "count":
            return cls._op_count(table_dict, filters)
        elif op in ("sum", "cross_page_aggregation") and (target_column or not filters):
            return cls._op_sum(table_dict, target_column, filters)
        elif op == "avg":
            return cls._op_avg(table_dict, target_column, filters)
        elif op == "min":
            return cls._op_min_max(table_dict, target_column, is_min=True, filters=filters)
        elif op == "max":
            return cls._op_min_max(table_dict, target_column, is_min=False, filters=filters)
        elif op == "argmin":
            return cls._op_argmin_argmax(table_dict, target_column, is_min=True, filters=filters, match_col_index=match_col_index)
        elif op == "argmax":
            return cls._op_argmin_argmax(table_dict, target_column, is_min=False, filters=filters, match_col_index=match_col_index)
        elif op == "compare":
            return cls._op_compare(table_dict, row_query, row_query_2, target_column, match_col_index)

        return {"status": "error", "message": "Unhandled operation", "result": None, "evidence": []}

    @classmethod
    def _find_column_index(cls, table_dict: Dict[str, Any], col_name: str) -> Optional[Tuple[int, str, Optional[str]]]:
        """Finds column index, exact name, and unit by case-insensitive matching."""
        if not col_name:
            return None
        norm_q = col_name.strip().lower()

        columns = table_dict.get("columns", [])
        for idx, col in enumerate(columns):
            name = col.get("name", "")
            col_id = col.get("column_id", "")
            if norm_q == name.lower() or norm_q == col_id or norm_q in name.lower():
                return idx, name, col.get("unit")

        return None

    @classmethod
    def _extract_evidence_cell(cls, table_dict: Dict[str, Any], cell_dict: Dict[str, Any], col_name: str) -> Dict[str, Any]:
        """Creates standard EvidenceCell dict from cell dict."""
        return {
            "evidence_type": "table_cell",
            "document_id": table_dict.get("document_id", "doc_unknown"),
            "table_id": table_dict.get("table_id", "tbl_unknown"),
            "cell_id": cell_dict.get("cell_id", ""),
            "page": cell_dict.get("source_page", 1),
            "bbox": cell_dict.get("source_bbox"),
            "raw_text": cell_dict.get("raw_text", ""),
            "row_index": cell_dict.get("logical_row", 0),
            "column_index": cell_dict.get("logical_col", 0),
            "column_name": col_name,
            "numeric_value": cell_dict.get("numeric_value"),
            "unit": cell_dict.get("unit"),
        }

    @classmethod
    def _op_lookup(
        cls,
        table_dict: Dict[str, Any],
        row_query: Optional[str],
        target_column: Optional[str],
        filters: Optional[List[Dict[str, Any]]],
        match_col_index: int,
    ) -> Dict[str, Any]:
        """Single cell lookup by row entity and column."""
        if not target_column:
            return {"status": "error", "message": "Thiếu thông tin cột cần tra cứu (target_column)", "result": None, "evidence": []}

        col_info = cls._find_column_index(table_dict, target_column)
        if not col_info:
            return {
                "status": "not_found",
                "message": f"Không tìm thấy cột '{target_column}' trong bảng '{table_dict.get('title')}'",
                "result": None,
                "evidence": []
            }
        col_idx, col_name, col_unit = col_info

        rows = table_dict.get("rows", [])
        matched_row = None
        matched_cells = None

        norm_row_q = (row_query or "").strip().lower()

        for r_entry in rows:
            cells = r_entry.get("cells", [])
            # Match by row query
            if norm_row_q and len(cells) > match_col_index:
                key_text = str(cells[match_col_index].get("raw_text", "")).strip().lower()
                if norm_row_q in key_text or key_text in norm_row_q:
                    matched_row = r_entry
                    matched_cells = cells
                    break

        if not matched_cells and filters:
            # Match by filter
            for r_entry in rows:
                cells = r_entry.get("cells", [])
                if cls._row_matches_filters(cells, table_dict, filters):
                    matched_row = r_entry
                    matched_cells = cells
                    break

        if not matched_cells:
            return {
                "status": "not_found",
                "message": f"Không tìm thấy dòng khớp với '{row_query}' trong bảng '{table_dict.get('title')}'",
                "result": None,
                "evidence": []
            }

        target_cell = matched_cells[col_idx] if col_idx < len(matched_cells) else {}
        evidence = [cls._extract_evidence_cell(table_dict, target_cell, col_name)]

        return {
            "status": "success",
            "operation": "lookup",
            "table_id": table_dict.get("table_id"),
            "table_title": table_dict.get("title"),
            "column": col_name,
            "unit": target_cell.get("unit") or col_unit,
            "raw_value": target_cell.get("raw_text"),
            "result": target_cell.get("normalized_value") if target_cell.get("normalized_value") is not None else (target_cell.get("numeric_value") if target_cell.get("numeric_value") is not None else target_cell.get("raw_text")),
            "numeric_value": target_cell.get("numeric_value"),
            "source_page": target_cell.get("source_page"),
            "evidence": evidence
        }

    @classmethod
    def _op_filter(cls, table_dict: Dict[str, Any], filters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
        """Filters table rows matching criteria."""
        if not filters:
            return {"status": "error", "message": "Yêu cầu cung cấp bộ lọc (filters)", "result": None, "evidence": []}

        rows = table_dict.get("rows", [])
        matched_rows = []
        evidence = []

        for r_entry in rows:
            cells = r_entry.get("cells", [])
            if cls._row_matches_filters(cells, table_dict, filters):
                matched_rows.append(r_entry)
                for c in cells:
                    col_idx = c.get("logical_col", 0)
                    col_name = table_dict.get("columns", [])[col_idx].get("name", "") if col_idx < len(table_dict.get("columns", [])) else ""
                    evidence.append(cls._extract_evidence_cell(table_dict, c, col_name))

        return {
            "status": "success",
            "operation": "filter",
            "table_id": table_dict.get("table_id"),
            "match_count": len(matched_rows),
            "result": [
                {c.get("raw_text"): c.get("normalized_value") for c in r.get("cells", [])}
                for r in matched_rows
            ],
            "evidence": evidence
        }

    @classmethod
    def _op_count(cls, table_dict: Dict[str, Any], filters: Optional[List[Dict[str, Any]]]) -> Dict[str, Any]:
        """Counts rows matching filters or total rows."""
        rows = table_dict.get("rows", [])
        if not filters:
            return {
                "status": "success",
                "operation": "count",
                "table_id": table_dict.get("table_id"),
                "result": len(rows),
                "evidence": []
            }

        matched = [r for r in rows if cls._row_matches_filters(r.get("cells", []), table_dict, filters)]
        return {
            "status": "success",
            "operation": "count",
            "table_id": table_dict.get("table_id"),
            "result": len(matched),
            "evidence": []
        }

    @classmethod
    def _op_sum(
        cls,
        table_dict: Dict[str, Any],
        target_column: Optional[str],
        filters: Optional[List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        """Deterministic SUM across column cells with Decimal precision."""
        if not target_column:
            return {"status": "error", "message": "Thiếu cột cần tính tổng (target_column)", "result": None, "evidence": []}

        col_info = cls._find_column_index(table_dict, target_column)
        if not col_info:
            return {"status": "not_found", "message": f"Không tìm thấy cột '{target_column}'", "result": None, "evidence": []}
        col_idx, col_name, col_unit = col_info

        rows = table_dict.get("rows", [])
        total = Decimal(0)
        evidence = []
        valid_count = 0

        for r_entry in rows:
            cells = r_entry.get("cells", [])
            if filters and not cls._row_matches_filters(cells, table_dict, filters):
                continue

            if col_idx < len(cells):
                cell = cells[col_idx]
                num_val = cell.get("numeric_value")
                if num_val is not None:
                    total += Decimal(str(num_val))
                    evidence.append(cls._extract_evidence_cell(table_dict, cell, col_name))
                    valid_count += 1

        if valid_count == 0:
            return {
                "status": "empty_set",
                "message": f"Không có giá trị số hợp lệ để tính tổng cho cột '{col_name}'",
                "result": None,
                "evidence": []
            }

        return {
            "status": "success",
            "operation": "sum",
            "table_id": table_dict.get("table_id"),
            "table_title": table_dict.get("title"),
            "column": col_name,
            "unit": col_unit,
            "cell_count": valid_count,
            "result": float(total),
            "formatted_result": f"{total} {col_unit}".strip() if col_unit else str(total),
            "evidence": evidence
        }

    @classmethod
    def _op_avg(
        cls,
        table_dict: Dict[str, Any],
        target_column: Optional[str],
        filters: Optional[List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        """Deterministic AVG across column cells."""
        sum_res = cls._op_sum(table_dict, target_column, filters)
        if sum_res["status"] != "success":
            return sum_res

        total = Decimal(str(sum_res["result"]))
        count = Decimal(sum_res["cell_count"])
        avg = round(total / count, 4)

        return {
            "status": "success",
            "operation": "avg",
            "table_id": table_dict.get("table_id"),
            "table_title": table_dict.get("title"),
            "column": sum_res["column"],
            "unit": sum_res["unit"],
            "cell_count": sum_res["cell_count"],
            "result": float(avg),
            "formatted_result": f"{avg} {sum_res['unit']}".strip() if sum_res["unit"] else str(avg),
            "evidence": sum_res["evidence"]
        }

    @classmethod
    def _op_min_max(
        cls,
        table_dict: Dict[str, Any],
        target_column: Optional[str],
        is_min: bool,
        filters: Optional[List[Dict[str, Any]]],
    ) -> Dict[str, Any]:
        """Finds MIN or MAX value in column."""
        if not target_column:
            return {"status": "error", "message": "Thiếu cột cần tìm min/max", "result": None, "evidence": []}

        col_info = cls._find_column_index(table_dict, target_column)
        if not col_info:
            return {"status": "not_found", "message": f"Không tìm thấy cột '{target_column}'", "result": None, "evidence": []}
        col_idx, col_name, col_unit = col_info

        rows = table_dict.get("rows", [])
        best_val: Optional[Decimal] = None
        best_cell: Optional[Dict[str, Any]] = None

        for r_entry in rows:
            cells = r_entry.get("cells", [])
            if filters and not cls._row_matches_filters(cells, table_dict, filters):
                continue

            if col_idx < len(cells):
                cell = cells[col_idx]
                num_val = cell.get("numeric_value")
                if num_val is not None:
                    d = Decimal(str(num_val))
                    if best_val is None or (d < best_val if is_min else d > best_val):
                        best_val = d
                        best_cell = cell

        if best_val is None or not best_cell:
            return {"status": "not_found", "message": "Không có giá trị số hợp lệ", "result": None, "evidence": []}

        evidence = [cls._extract_evidence_cell(table_dict, best_cell, col_name)]
        op_name = "min" if is_min else "max"

        return {
            "status": "success",
            "operation": op_name,
            "table_id": table_dict.get("table_id"),
            "table_title": table_dict.get("title"),
            "column": col_name,
            "unit": best_cell.get("unit") or col_unit,
            "result": float(best_val),
            "source_page": best_cell.get("source_page"),
            "evidence": evidence
        }

    @classmethod
    def _op_argmin_argmax(
        cls,
        table_dict: Dict[str, Any],
        target_column: Optional[str],
        is_min: bool,
        filters: Optional[List[Dict[str, Any]]],
        match_col_index: int,
    ) -> Dict[str, Any]:
        """Returns entity corresponding to min or max value."""
        min_max_res = cls._op_min_max(table_dict, target_column, is_min, filters)
        if min_max_res["status"] != "success":
            return min_max_res

        evidence_cell = min_max_res["evidence"][0]
        row_idx = evidence_cell["row_index"]

        rows = table_dict.get("rows", [])
        entity_name = "Unknown"
        if row_idx < len(rows):
            row_cells = rows[row_idx].get("cells", [])
            if len(row_cells) > match_col_index:
                entity_name = row_cells[match_col_index].get("raw_text", "")

        min_max_res["operation"] = "argmin" if is_min else "argmax"
        min_max_res["entity"] = entity_name
        return min_max_res

    @classmethod
    def _op_compare(
        cls,
        table_dict: Dict[str, Any],
        row_query_1: Optional[str],
        row_query_2: Optional[str],
        target_column: Optional[str],
        match_col_index: int,
    ) -> Dict[str, Any]:
        """Compares two entities on target column."""
        if not row_query_1 or not row_query_2 or not target_column:
            return {"status": "error", "message": "Thiếu row_query_1, row_query_2 hoặc target_column để so sánh", "result": None, "evidence": []}

        res1 = cls._op_lookup(table_dict, row_query_1, target_column, None, match_col_index)
        res2 = cls._op_lookup(table_dict, row_query_2, target_column, None, match_col_index)

        if res1["status"] != "success" or res2["status"] != "success":
            return {
                "status": "partial_failure",
                "message": f"Không thể tra cứu cả hai đối tượng để so sánh: ({res1.get('message')}; {res2.get('message')})",
                "result": None,
                "evidence": res1.get("evidence", []) + res2.get("evidence", [])
            }

        num1 = res1.get("numeric_value")
        num2 = res2.get("numeric_value")

        diff = None
        ratio = None
        if num1 is not None and num2 is not None:
            d1 = Decimal(str(num1))
            d2 = Decimal(str(num2))
            diff = float(d1 - d2)
            if d2 != Decimal(0):
                ratio = round(float(d1 / d2), 4)

        return {
            "status": "success",
            "operation": "compare",
            "table_id": table_dict.get("table_id"),
            "table_title": table_dict.get("title"),
            "column": res1["column"],
            "unit": res1["unit"] or res2["unit"],
            "entity_1": {"name": row_query_1, "value": res1["result"], "numeric": num1},
            "entity_2": {"name": row_query_2, "value": res2["result"], "numeric": num2},
            "difference": diff,
            "ratio": ratio,
            "evidence": res1["evidence"] + res2["evidence"]
        }

    @classmethod
    def _row_matches_filters(
        cls,
        row_cells: List[Dict[str, Any]],
        table_dict: Dict[str, Any],
        filters: List[Dict[str, Any]]
    ) -> bool:
        """Evaluates whether row cells satisfy all filter conditions."""
        columns = table_dict.get("columns", [])

        for flt in filters:
            col_target = flt.get("column", "")
            op = flt.get("operator", "eq").lower()
            val = flt.get("value")

            # Find cell matching filter column
            col_info = cls._find_column_index(table_dict, col_target)
            if not col_info:
                return False
            col_idx = col_info[0]

            if col_idx >= len(row_cells):
                return False

            cell = row_cells[col_idx]
            cell_raw = str(cell.get("raw_text", "")).strip().lower()
            cell_num = cell.get("numeric_value")

            if op == "eq":
                if str(val).lower() != cell_raw:
                    return False
            elif op == "contains":
                if str(val).lower() not in cell_raw:
                    return False
            elif op in ("gt", "gte", "lt", "lte"):
                if cell_num is None:
                    return False
                try:
                    target_dec = Decimal(str(val))
                    curr_dec = Decimal(str(cell_num))
                    if op == "gt" and not (curr_dec > target_dec):
                        return False
                    elif op == "gte" and not (curr_dec >= target_dec):
                        return False
                    elif op == "lt" and not (curr_dec < target_dec):
                        return False
                    elif op == "lte" and not (curr_dec <= target_dec):
                        return False
                except Exception:
                    return False

        return True
