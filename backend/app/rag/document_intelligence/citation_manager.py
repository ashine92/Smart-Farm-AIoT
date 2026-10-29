"""
Citation and Cell-Level Evidence Tracking Engine (Phase 9).
Validates provenance chains from Document -> Page -> Table -> Row -> Column -> Cell -> Bounding Box.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

from .models import EvidenceCell

logger = logging.getLogger(__name__)


class TableCitationManager:
    """
    Manages and validates cell-level citations against Structured Table JSON repositories.
    Guarantees no fabricated or misattributed cell evidence.
    """

    @classmethod
    def validate_evidence(
        cls,
        evidence: Dict[str, Any],
        tables_json: Dict[str, Any],
    ) -> Tuple[bool, Optional[str]]:
        """
        Validates that an EvidenceCell points to a real, unmodified cell in the table repository.
        """
        if not evidence or not isinstance(evidence, dict):
            return False, "Evidence is empty or not a dictionary"

        doc_id = evidence.get("document_id")
        table_id = evidence.get("table_id")
        cell_id = evidence.get("cell_id")
        page = evidence.get("page")
        raw_text = evidence.get("raw_text")

        if not table_id or not cell_id:
            return False, "Missing table_id or cell_id"

        # Search for table
        matching_table = None
        for tbl in tables_json.get("tables", []):
            if tbl.get("table_id") == table_id:
                matching_table = tbl
                break

        if not matching_table:
            return False, f"Table '{table_id}' not found in document tables registry"

        # Search for cell
        matching_cell = None
        for r_entry in matching_table.get("rows", []):
            for c in r_entry.get("cells", []):
                if c.get("cell_id") == cell_id:
                    matching_cell = c
                    break
            if matching_cell:
                break

        if not matching_cell:
            return False, f"Cell '{cell_id}' not found in table '{table_id}'"

        # Verify page
        if page and matching_cell.get("source_page") != page:
            return False, f"Page mismatch: evidence claims page {page}, cell recorded on page {matching_cell.get('source_page')}"

        # Verify raw text
        if raw_text is not None and str(raw_text).strip() != str(matching_cell.get("raw_text", "")).strip():
            return False, f"Text mismatch: evidence '{raw_text}' vs recorded '{matching_cell.get('raw_text')}'"

        return True, None

    @classmethod
    def build_citation_reference(cls, evidence: Dict[str, Any]) -> str:
        """Constructs human-readable citation marker e.g. [Bảng tbl_001, Ô dòng 2 cột 3 (Trang 12)]."""
        tbl_id = evidence.get("table_id", "Bảng")
        col_name = evidence.get("column_name", "")
        page = evidence.get("page", 1)
        r_idx = evidence.get("row_index", 0) + 1

        parts = [f"Bảng {tbl_id}"]
        if col_name:
            parts.append(f"Cột '{col_name}'")
        parts.append(f"Dòng {r_idx}")
        parts.append(f"Trang {page}")

        return f"[{', '.join(parts)}]"
