"""
Dual Output Generator (Phase 5 & Phase 6).
Generates Extended Markdown for RAG and Structured Table JSON for Table QA
from the SINGLE Canonical Document Model source of truth.
"""

import json
import logging
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    CanonicalDocument,
    LogicalTable,
    TextBlock,
    BlockType,
    DataType,
)

logger = logging.getLogger(__name__)


class DualOutputGenerator:
    """
    Renders CanonicalDocument into both:
    1. Extended Markdown (for Vector RAG, semantic retrieval, and preview)
    2. Structured Table JSON (for deterministic Table QA and cell evidence lookups)
    """

    def __init__(self, max_table_rows_per_chunk: int = 4):
        self.max_table_rows_per_chunk = max_table_rows_per_chunk

    def generate(self, doc: CanonicalDocument) -> Tuple[str, Dict[str, Any]]:
        """
        Produces (extended_markdown_string, structured_tables_dict).
        """
        # 1. Generate Structured Table JSON
        tables_json = self.generate_tables_json(doc)

        # 2. Generate Extended Markdown
        markdown_str = self.generate_extended_markdown(doc)

        return markdown_str, tables_json

    def generate_tables_json(self, doc: CanonicalDocument) -> Dict[str, Any]:
        """Serializes all logical tables into standard Structured Table JSON format."""
        return {
            "schema_version": "2.0",
            "document_id": doc.document_id,
            "title": doc.title,
            "source_file": doc.source_file,
            "page_count": doc.page_count,
            "table_count": len(doc.tables),
            "tables": [tbl.to_canonical_dict() for tbl in doc.tables]
        }

    def generate_extended_markdown(self, doc: CanonicalDocument) -> str:
        """
        Renders CanonicalDocument into clean GitHub Flavored Markdown
        with embedded structural metadata comments.
        """
        lines = []

        # Document Header
        lines.append(f"# {doc.title}")
        lines.append(f"<!-- document_id: {doc.document_id}; pages: {doc.page_count}; parser: {doc.parser_version} -->\n")

        # Iterate through interleaved blocks
        for elem in doc.blocks:
            if isinstance(elem, TextBlock):
                if elem.block_type == BlockType.HEADING_1:
                    lines.append(f"\n# {elem.text}\n")
                elif elem.block_type == BlockType.HEADING_2:
                    lines.append(f"\n## {elem.text}\n")
                elif elem.block_type == BlockType.HEADING_3:
                    lines.append(f"\n### {elem.text}\n")
                elif elem.block_type == BlockType.HEADING_4:
                    lines.append(f"\n#### {elem.text}\n")
                elif elem.block_type == BlockType.LIST_ITEM:
                    prefix = "" if elem.text.startswith(("-", "•", "+", "*")) else "- "
                    lines.append(f"{prefix}{elem.text}")
                elif elem.block_type == BlockType.TABLE_CAPTION:
                    # Rendered alongside table, but keep bold in text
                    lines.append(f"\n**{elem.text}**\n")
                elif elem.block_type == BlockType.TABLE_NOTE:
                    lines.append(f"\n*{elem.text}*\n")
                else:
                    lines.append(f"{elem.text}\n")

            elif isinstance(elem, LogicalTable):
                pages_str = ",".join(str(p) for p in sorted(list(set(elem.source_pages))))
                meta_tag = f"<!-- table_id: {elem.table_id}; pages: {pages_str}; multipage: {str(elem.is_multipage).lower()} -->"

                lines.append("\n" + meta_tag)
                lines.append(f"### [BẢNG] {elem.title} (Trang {pages_str})\n")
                lines.append(elem.to_markdown())
                lines.append("\n")

        return "\n".join(lines)

    def generate_table_chunks(
        self,
        table: LogicalTable,
        doc_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Table-aware slicing for RAG chunking:
        Slices rows into manageable batches while repeating complete headers,
        units, table metadata, and cell provenances on each chunk.
        """
        chunks: List[Dict[str, Any]] = []
        total_rows = len(table.rows)

        if total_rows == 0:
            return []

        pages_str = ", ".join(str(p) for p in sorted(list(set(table.source_pages))))
        base_meta = dict(doc_metadata or {})
        base_meta.update({
            "table_id": table.table_id,
            "document_id": table.document_id,
            "source_pages": table.source_pages,
            "is_multipage": table.is_multipage,
            "total_rows": total_rows,
            "column_headers": table.column_headers,
            "units": table.units,
        })

        if total_rows <= self.max_table_rows_per_chunk:
            # Atomic single chunk
            md = f"### [BẢNG] {table.title} (Trang {pages_str})\n\n{table.to_markdown()}"
            meta = dict(base_meta)
            meta.update({
                "row_start": 0,
                "row_end": total_rows - 1,
                "is_table_slice": False,
                "canonical_table": table.to_canonical_dict(),
            })
            chunks.append({
                "text": md,
                "chunk_type": "table",
                "heading": f"{table.title} (Trang {pages_str})",
                "metadata": meta,
            })
            return chunks

        # Multi-slice chunking with header repetition
        for start_idx in range(0, total_rows, self.max_table_rows_per_chunk):
            end_idx = min(start_idx + self.max_table_rows_per_chunk, total_rows)
            row_slice = table.rows[start_idx:end_idx]

            slice_md = table.to_markdown(row_subset=row_slice)
            chunk_heading = f"{table.title} (Dòng {start_idx + 1}-{end_idx}/{total_rows}, Trang {pages_str})"
            chunk_text = f"### [BẢNG] {chunk_heading}\n\n{slice_md}"

            meta = dict(base_meta)
            meta.update({
                "row_start": start_idx,
                "row_end": end_idx - 1,
                "is_table_slice": True,
            })

            chunks.append({
                "text": chunk_text,
                "chunk_type": "table_row",
                "heading": chunk_heading,
                "metadata": meta,
            })

        return chunks
