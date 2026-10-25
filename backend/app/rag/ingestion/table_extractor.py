"""
Table-Aware Extraction, Canonical Representation, and Chunking Pipeline (WS-03).
Preserves complex multi-column structures, merged headers, units, and footnotes for
agricultural documents (FAO-56, MD2 Pineapple Agronomy, Fertilizer Standards).
"""

import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from app.rag.models import ChunkType
from app.rag.ingestion.chunking import BaseChunker, ChunkResult


@dataclass
class StructuredTable:
    """Canonical representation of an extracted technical table."""
    document_id: str
    table_id: str
    title: str
    page_number: int
    column_headers: List[str]
    rows: List[List[str]]
    units: Dict[str, str] = field(default_factory=dict)
    footnotes: List[str] = field(default_factory=list)
    source_location: str = ""
    extraction_method: str = "markdown_grid"
    confidence: float = 1.0

    def to_canonical_dict(self) -> Dict[str, Any]:
        """Serializes table to standard JSON dictionary."""
        return {
            "document_id": self.document_id,
            "table_id": self.table_id,
            "title": self.title,
            "page_number": self.page_number,
            "column_headers": self.column_headers,
            "num_columns": len(self.column_headers),
            "num_rows": len(self.rows),
            "units": self.units,
            "footnotes": self.footnotes,
            "source_location": self.source_location,
            "extraction_method": self.extraction_method,
            "rows": [
                {self.column_headers[i]: row[i] if i < len(row) else "" for i in range(len(self.column_headers))}
                for row in self.rows
            ],
        }

    def to_markdown(self, row_subset: Optional[List[List[str]]] = None) -> str:
        """Renders canonical table or row subset to standard GitHub Flavored Markdown."""
        active_rows = row_subset if row_subset is not None else self.rows
        if not self.column_headers:
            return ""

        col_count = len(self.column_headers)
        header_line = "| " + " | ".join(self.column_headers) + " |"
        separator_line = "| " + " | ".join([":---"] * col_count) + " |"

        lines = [header_line, separator_line]
        for row in active_rows:
            padded_row = [str(row[i]) if i < len(row) else "" for i in range(col_count)]
            lines.append("| " + " | ".join(padded_row) + " |")

        md_table = "\n".join(lines)
        if self.footnotes:
            md_table += "\n\n*Chú thích:* " + "; ".join(self.footnotes)
        return md_table


class TableExtractor:
    """Robust extractor for markdown tables and technical document tabulations."""

    TABLE_ROW_REGEX = re.compile(r"^\s*\|(.+)\|\s*$")
    SEPARATOR_ROW_REGEX = re.compile(r"^\s*\|(\s*[:\-]+[\s\-:]*\|)+\s*$")
    UNIT_EXTRACT_REGEX = re.compile(r"[\(\[\{]([^\)\]\}]+)[\)\]\}]")

    def extract_tables_from_markdown(
        self,
        text: str,
        document_id: str = "doc_unknown",
        default_title: str = "Bảng Kỹ Thuật",
        page_number: int = 1,
    ) -> List[StructuredTable]:
        """Parses Markdown text and isolates all table structures into StructuredTable objects."""
        lines = text.split("\n")
        extracted_tables: List[StructuredTable] = []

        in_table = False
        table_lines: List[str] = []
        last_heading = default_title
        footnotes: List[str] = []

        for line in lines:
            stripped = line.strip()

            # Track latest preceding heading as table title
            if stripped.startswith("#"):
                heading_match = re.match(r"^#{1,6}\s+(.+)$", stripped)
                if heading_match:
                    last_heading = heading_match.group(1).strip()
                continue

            # Track footnote notes
            if stripped.lower().startswith(("chú thích:", "ghi chú:", "nguồn:", "source:", "note:")):
                footnotes.append(stripped)

            is_row = bool(self.TABLE_ROW_REGEX.match(stripped))

            if is_row:
                in_table = True
                table_lines.append(stripped)
            else:
                if in_table:
                    # Table completed, parse collected lines
                    table_obj = self._parse_table_block(
                        table_lines,
                        document_id=document_id,
                        title=last_heading,
                        page_number=page_number,
                        footnotes=list(footnotes),
                    )
                    if table_obj:
                        extracted_tables.append(table_obj)
                    table_lines = []
                    in_table = False
                    footnotes = []

        # Flush trailing table
        if in_table and table_lines:
            table_obj = self._parse_table_block(
                table_lines,
                document_id=document_id,
                title=last_heading,
                page_number=page_number,
                footnotes=list(footnotes),
            )
            if table_obj:
                extracted_tables.append(table_obj)

        return extracted_tables

    def _parse_table_block(
        self,
        lines: List[str],
        document_id: str,
        title: str,
        page_number: int,
        footnotes: List[str],
    ) -> Optional[StructuredTable]:
        """Parses a contiguous list of markdown table lines into headers and clean rows."""
        if len(lines) < 2:
            return None

        clean_rows: List[List[str]] = []
        headers: List[str] = []

        for line in lines:
            if self.SEPARATOR_ROW_REGEX.match(line):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if not headers:
                headers = cells
            else:
                clean_rows.append(cells)

        if not headers or not clean_rows:
            return None

        # Extract units from headers (e.g., "Nhu cầu nước (mm/ngày)" -> unit="mm/ngày")
        units: Dict[str, str] = {}
        for h in headers:
            unit_match = self.UNIT_EXTRACT_REGEX.search(h)
            if unit_match:
                units[h] = unit_match.group(1).strip()

        # Check if there is a dedicated unit column (e.g., "Đơn vị đo", "Đơn vị", "Unit")
        unit_col_idx = None
        for i, h in enumerate(headers):
            if "đơn vị" in h.lower() or "unit" in h.lower():
                unit_col_idx = i
                break
        if unit_col_idx is not None:
            for r in clean_rows:
                if len(r) > unit_col_idx and len(r) > 0:
                    metric_name = r[0]
                    unit_val = r[unit_col_idx]
                    if unit_val and unit_val != "-":
                        units[metric_name] = unit_val

        table_id = f"tbl_{uuid.uuid4().hex[:10]}"
        return StructuredTable(
            document_id=document_id,
            table_id=table_id,
            title=title,
            page_number=page_number,
            column_headers=headers,
            rows=clean_rows,
            units=units,
            footnotes=footnotes,
            source_location=f"Page {page_number}",
            extraction_method="markdown_grid",
        )


class TableAwareChunker(BaseChunker):
    """
    Table-aware chunking strategy that prevents header detachment and maintains row-column associations.
    Slices large tables into small row batches (default 2-4 rows) while repeating full column headers,
    title context, and unit declarations on each chunk.
    """

    def __init__(self, max_rows_per_chunk: int = 3):
        self.max_rows_per_chunk = max_rows_per_chunk
        self.extractor = TableExtractor()

    def chunk(self, text: str, doc_metadata: Optional[Dict[str, Any]] = None) -> List[ChunkResult]:
        """Chunks a document containing tables, ensuring tables are sliced with intact headers."""
        doc_id = str((doc_metadata or {}).get("doc_id", "doc_default"))
        doc_title = str((doc_metadata or {}).get("title", "Tài liệu kỹ thuật"))
        page_num = int((doc_metadata or {}).get("page_number", 1))

        tables = self.extractor.extract_tables_from_markdown(
            text=text,
            document_id=doc_id,
            default_title=doc_title,
            page_number=page_num,
        )

        chunks: List[ChunkResult] = []
        for table in tables:
            table_chunks = self.chunk_structured_table(table, doc_metadata)
            chunks.extend(table_chunks)

        return chunks

    def chunk_structured_table(
        self,
        table: StructuredTable,
        doc_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[ChunkResult]:
        """Slices a StructuredTable into row-grouped ChunkResult objects."""
        chunks: List[ChunkResult] = []
        total_rows = len(table.rows)

        if total_rows == 0:
            return []

        # If table is compact enough, keep as single atomic chunk
        if total_rows <= self.max_rows_per_chunk:
            md_content = f"### [BẢNG] {table.title} (Trang {table.page_number})\n\n{table.to_markdown()}"
            meta = dict(doc_metadata or {})
            meta.update({
                "table_id": table.table_id,
                "document_id": table.document_id,
                "page_number": table.page_number,
                "row_start": 0,
                "row_end": total_rows - 1,
                "total_rows": total_rows,
                "column_headers": table.column_headers,
                "units": table.units,
                "canonical_table": table.to_canonical_dict(),
            })
            return [ChunkResult(
                text=md_content,
                chunk_type=ChunkType.TABLE.value,
                heading=table.title,
                metadata=meta,
            )]

        # Multi-slice chunking: Repeat headers for every slice
        for start_idx in range(0, total_rows, self.max_rows_per_chunk):
            end_idx = min(start_idx + self.max_rows_per_chunk, total_rows)
            row_slice = table.rows[start_idx:end_idx]

            slice_md = table.to_markdown(row_subset=row_slice)
            chunk_text = (
                f"### [BẢNG] {table.title} (Trang {table.page_number}, Dòng {start_idx + 1}-{end_idx}/{total_rows})\n\n"
                f"{slice_md}"
            )

            meta = dict(doc_metadata or {})
            meta.update({
                "table_id": table.table_id,
                "document_id": table.document_id,
                "page_number": table.page_number,
                "row_start": start_idx,
                "row_end": end_idx - 1,
                "total_rows": total_rows,
                "column_headers": table.column_headers,
                "units": table.units,
                "is_table_slice": True,
            })

            chunks.append(ChunkResult(
                text=chunk_text,
                chunk_type=ChunkType.TABLE_ROW.value,
                heading=f"{table.title} (Dòng {start_idx + 1}-{end_idx})",
                metadata=meta,
            ))

        return chunks


class DeterministicTableLookup:
    """
    Deterministic calculation and lookup tool for exact cell values, column comparisons, and unit queries.
    Prevents LLM hallucination on quantitative agricultural lookups.
    """

    @staticmethod
    def lookup_cell(
        table: StructuredTable,
        row_query: str,
        target_column: str,
        match_col_index: int = 0,
    ) -> Optional[Dict[str, Any]]:
        """Exact or normalized match for a cell value given a row identifier and column name."""
        norm_row_q = row_query.strip().lower()
        norm_col_q = target_column.strip().lower()

        # Find column index
        col_idx = None
        target_col_name = None
        for i, h in enumerate(table.column_headers):
            if norm_col_q in h.lower():
                col_idx = i
                target_col_name = h
                break

        if col_idx is None:
            return None

        # Find matching row
        for row_idx, row in enumerate(table.rows):
            if len(row) > match_col_index:
                row_key = row[match_col_index].strip().lower()
                if norm_row_q in row_key or row_key in norm_row_q:
                    val = row[col_idx] if col_idx < len(row) else ""
                    return {
                        "value": val,
                        "column": target_col_name,
                        "row": row[match_col_index],
                        "row_index": row_idx,
                        "unit": table.units.get(target_col_name, ""),
                        "table_id": table.table_id,
                        "table_title": table.title,
                        "source": f"{table.document_id} (Page {table.page_number})",
                    }
        return None

    @staticmethod
    def compare_rows(
        table: StructuredTable,
        row_query_1: str,
        row_query_2: str,
        target_column: str,
    ) -> Optional[Dict[str, Any]]:
        """Compares values between two rows for a specific metric."""
        cell1 = DeterministicTableLookup.lookup_cell(table, row_query_1, target_column)
        cell2 = DeterministicTableLookup.lookup_cell(table, row_query_2, target_column)

        if not cell1 or not cell2:
            return None

        # Try numeric subtraction
        v1_clean = re.sub(r"[^\d.-]", "", str(cell1["value"]))
        v2_clean = re.sub(r"[^\d.-]", "", str(cell2["value"]))

        diff = None
        try:
            num1 = float(v1_clean)
            num2 = float(v2_clean)
            diff = num1 - num2
        except (ValueError, TypeError):
            pass

        return {
            "entity_1": cell1,
            "entity_2": cell2,
            "difference": diff,
            "unit": cell1.get("unit") or cell2.get("unit"),
            "table_title": table.title,
        }
