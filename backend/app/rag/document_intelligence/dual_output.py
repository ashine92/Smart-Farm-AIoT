"""
Dual Output Generator (Phase 5 & Phase 6).
Generates Extended Markdown for RAG and Structured Table JSON for Table QA
from the SINGLE Canonical Document Model source of truth.
"""

import json
import logging
import re
from typing import Any, Dict, List, Optional, Tuple


from .models import (
    CanonicalDocument,
    LogicalTable,
    LogicalFigure,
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

    def generate_toc_json(self, doc: CanonicalDocument) -> Optional[Dict[str, Any]]:
        """Serializes Table of Contents into standard Structured TOC JSON format."""
        if doc.table_of_contents:
            return doc.table_of_contents.to_canonical_dict()
        return None

    def generate_figures_json(self, doc: CanonicalDocument) -> Dict[str, Any]:
        """Serializes all logical figures into standard Structured Figure JSON format."""
        return {
            "schema_version": "2.0",
            "document_id": doc.document_id,
            "title": doc.title,
            "source_file": doc.source_file,
            "page_count": doc.page_count,
            "figure_count": len(doc.figures),
            "figures": [fig.to_canonical_dict() for fig in doc.figures]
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

        # Table of Contents Placement Configuration
        toc_rendered = False
        first_toc_page = 999999
        if doc.table_of_contents and doc.table_of_contents.entries:
            first_toc_page = min(doc.table_of_contents.source_pages) if doc.table_of_contents.source_pages else 999999

        def render_toc():
            nonlocal toc_rendered
            if toc_rendered or not (doc.table_of_contents and doc.table_of_contents.entries):
                return
            toc_pages_str = ",".join(str(p) for p in sorted(list(set(doc.table_of_contents.source_pages))))
            lines.append(f"<!-- toc_id: {doc.table_of_contents.toc_id}; pages: {toc_pages_str}; entries: {len(doc.table_of_contents.entries)} -->")
            lines.append("## Mục lục\n")

            for entry in doc.table_of_contents.entries:
                indent = "  " * max(0, entry.level - 1)

                # Format page suffix
                if entry.target_printed_page is not None:
                    if entry.resolution_status == "resolved" and entry.target_pdf_page is not None:
                        page_ref = f"[Trang {entry.target_printed_page}](#page={entry.target_pdf_page})"
                    else:
                        page_ref = f"Trang {entry.target_printed_page}"
                    page_suffix = f" — {page_ref}"
                else:
                    page_suffix = ""

                # Format entry text
                if entry.level == 1:
                    # Chapter or top-level major heading in bold
                    lines.append(f"{indent}- **{entry.title}**{page_suffix}")
                else:
                    if entry.number and not entry.title.startswith(f"{entry.number}.") and not entry.title.startswith(f"{entry.number} "):
                        display_title = f"{entry.number}. {entry.title}"
                    else:
                        display_title = entry.title
                    lines.append(f"{indent}- {display_title}{page_suffix}")

            lines.append("\n")
            toc_rendered = True

        last_block_type: Optional[BlockType] = None

        # Iterate through interleaved blocks
        for elem in doc.blocks:
            # Trigger TOC rendering when reaching the physical TOC page location
            elem_page = elem.page_number if hasattr(elem, "page_number") else (min(elem.source_pages) if elem.source_pages else 1)
            if not toc_rendered and elem_page >= first_toc_page:
                render_toc()

            if isinstance(elem, TextBlock):
                if elem.block_type in (
                    BlockType.HEADER_FOOTER,
                    BlockType.PAGE_NUMBER,
                    BlockType.TOC,
                    BlockType.TOC_ENTRY,
                    BlockType.TOC_TITLE,
                    BlockType.DECORATIVE_TEXT,
                ):
                    # Presentation layout artifacts and raw TOC spans are excluded from body
                    continue
                elif elem.block_type == BlockType.DOCUMENT_TITLE:
                    # Title already rendered as top document heading
                    continue
                elif elem.block_type in (BlockType.COVER_SUBTITLE, BlockType.COVER_METADATA):
                    lines.append(f"{elem.text}\n")
                elif elem.block_type == BlockType.HEADING_1:
                    lines.append(f"\n# {elem.text}\n")
                elif elem.block_type == BlockType.HEADING_2:
                    lines.append(f"\n## {elem.text}\n")
                elif elem.block_type == BlockType.HEADING_3:
                    lines.append(f"\n### {elem.text}\n")
                elif elem.block_type == BlockType.HEADING_4:
                    lines.append(f"\n#### {elem.text}\n")
                elif elem.block_type == BlockType.ORDERED_LIST_ITEM:
                    lines.append(f"{elem.text}")
                elif elem.block_type == BlockType.LIST_ITEM:
                    clean_text = re.sub(r"^[-•+*–]\s*", "", elem.text.strip())
                    lines.append(f"- {clean_text}")
                elif elem.block_type == BlockType.TABLE_CAPTION:
                    lines.append(f"\n**{elem.text}**\n")
                elif elem.block_type == BlockType.TABLE_NOTE:
                    lines.append(f"\n*{elem.text}*\n")
                elif elem.block_type == BlockType.FIGURE_CAPTION:
                    lines.append(f"\n*{elem.text}*\n")
                else:
                    if last_block_type in (BlockType.ORDERED_LIST_ITEM, BlockType.LIST_ITEM):
                        lines.append(f"\n{elem.text}\n")
                    else:
                        lines.append(f"{elem.text}\n")

                last_block_type = elem.block_type

            elif isinstance(elem, LogicalFigure):
                meta_tag = f"<!-- figure_id: {elem.figure_id}; page: {elem.page_number}; format: {elem.format} -->"
                lines.append("\n" + meta_tag)
                lines.append(elem.to_markdown())
                lines.append("\n")

            elif isinstance(elem, LogicalTable):
                pages_str = ",".join(str(p) for p in sorted(list(set(elem.source_pages))))
                meta_tag = f"<!-- table_id: {elem.table_id}; pages: {pages_str}; multipage: {str(elem.is_multipage).lower()} -->"

                lines.append("\n" + meta_tag)
                if elem.caption:
                    lines.append(f"### {elem.caption}\n")
                elif elem.title and not elem.title.startswith(("Bảng ", "1.", "2.", "3.", "4.", "5.", "6.", "7.", "8.", "9.", "I.", "II.", "III.", "IV.", "V.", "VI.")):
                    lines.append(f"### {elem.title}\n")
                lines.append(elem.to_markdown())
                lines.append("\n")

        # Fallback if TOC was not triggered by any preceding blocks
        if not toc_rendered and doc.table_of_contents and doc.table_of_contents.entries:
            render_toc()

        raw_md = "\n".join(lines)
        cleaned_md = re.sub(r"\n{3,}", "\n\n", raw_md).strip() + "\n"
        return cleaned_md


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

        heading_title = table.caption if table.caption else f"[BẢNG] {table.title} (Trang {pages_str})"
        header_prefix = f"### {table.caption}\n\n" if table.caption else f"### [BẢNG] {table.title} (Trang {pages_str})\n\n"

        if total_rows <= self.max_table_rows_per_chunk:
            # Atomic single chunk
            md = f"{header_prefix}{table.to_markdown()}"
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
                "heading": heading_title,
                "metadata": meta,
            })
            return chunks

        # Multi-slice chunking with header repetition
        for start_idx in range(0, total_rows, self.max_table_rows_per_chunk):
            end_idx = min(start_idx + self.max_table_rows_per_chunk, total_rows)
            row_slice = table.rows[start_idx:end_idx]

            slice_md = table.to_markdown(row_subset=row_slice)
            base_caption = table.caption or f"{table.title} (Trang {pages_str})"
            chunk_heading = f"{base_caption} (Dòng {start_idx + 1}-{end_idx}/{total_rows})"
            chunk_text = f"### {chunk_heading}\n\n{slice_md}"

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

    def generate_figure_chunks(
        self,
        figure: LogicalFigure,
        doc_metadata: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Generates multimodal-ready RAG chunks for a LogicalFigure.
        Embeds verified figure text, caption, dimensions, and image asset reference.
        """
        base_meta = dict(doc_metadata or {})
        base_meta.update({
            "figure_id": figure.figure_id,
            "document_id": figure.document_id,
            "page_number": figure.page_number,
            "bbox": figure.bbox.to_list() if figure.bbox else None,
            "caption": figure.caption,
            "caption_bbox": figure.caption_bbox.to_list() if figure.caption_bbox else None,
            "image_path": figure.image_path,
            "asset_id": figure.asset_id,
            "format": figure.format,
            "figure_type": figure.figure_type,
            "extraction_method": figure.extraction_method,
            "verified_figure_text": figure.figure_text,
            "source_spans": figure.source_spans,
        })

        heading_title = figure.caption if figure.caption else f"[HÌNH] Hình ảnh trang {figure.page_number}"
        content_lines = [f"### {heading_title}\n\n", figure.to_markdown()]

        if figure.figure_text:
            verified_text_str = ", ".join(figure.figure_text[:30])
            content_lines.append(f"\n\n*Nội dung văn bản nhận diện trong sơ đồ:* {verified_text_str}")

        return [{
            "text": "".join(content_lines),
            "chunk_type": "figure",
            "heading": heading_title,
            "metadata": base_meta,
        }]
