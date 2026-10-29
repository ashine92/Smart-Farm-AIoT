"""
Document Reconstruction and Hierarchy Restoration (Phase 3).
Constructs the CanonicalDocument model linking text sections, headings, tables, captions, and notes.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Union
import uuid

from .models import (
    BoundingBox,
    TextBlock,
    LogicalTable,
    TableFragment,
    SectionNode,
    CanonicalDocument,
    BlockType,
)

logger = logging.getLogger(__name__)


class DocumentReconstructor:
    """
    Synthesizes segmented TextBlocks and LogicalTables into a unified CanonicalDocument.
    Associates captions and notes to their respective tables and reconstructs section hierarchy.
    """

    CAPTION_LOOKBACK_LIMIT = 3   # Max text blocks preceding a table to look for caption
    NOTE_LOOKAHEAD_LIMIT = 3     # Max text blocks succeeding a table to look for footnote

    def reconstruct(
        self,
        text_blocks: List[TextBlock],
        logical_tables: List[LogicalTable],
        document_id: str,
        source_file: str,
        page_count: int,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CanonicalDocument:
        """
        Reconstructs the hierarchical document representation.
        """
        # 1. Associate captions and notes to tables
        self._associate_table_contexts(text_blocks, logical_tables)

        # 2. Establish reading order interleaving TextBlocks and LogicalTables
        unified_elements: List[Union[TextBlock, LogicalTable]] = self._interleave_elements(
            text_blocks, logical_tables
        )

        # 3. Detect document title if not provided
        doc_title = title
        if not doc_title:
            for b in text_blocks:
                if b.block_type == BlockType.HEADING_1 and len(b.text.strip()) > 5:
                    doc_title = b.text.strip()
                    break
            if not doc_title and text_blocks:
                doc_title = text_blocks[0].text.strip()[:60]
            if not doc_title:
                doc_title = "Tài liệu kỹ thuật nông nghiệp"

        # 4. Build hierarchical sections outline
        sections = self._build_sections(unified_elements)

        canonical_doc = CanonicalDocument(
            document_id=document_id,
            source_file=source_file,
            title=doc_title,
            page_count=page_count,
            parser_version="pdfplumber-reconstruct-v2",
            blocks=unified_elements,
            sections=sections,
            tables=logical_tables,
            metadata=metadata or {}
        )

        return canonical_doc

    def _associate_table_contexts(
        self,
        text_blocks: List[TextBlock],
        logical_tables: List[LogicalTable],
    ) -> None:
        """Finds nearest preceding caption and trailing footnote for each table."""
        for tbl in logical_tables:
            first_page = min(tbl.source_pages) if tbl.source_pages else 1
            last_page = max(tbl.source_pages) if tbl.source_pages else 1

            # Candidate blocks on first page
            candidates_before = [
                b for b in text_blocks
                if b.page_number == first_page and b.block_type == BlockType.TABLE_CAPTION
            ]
            if candidates_before:
                # Nearest caption
                best_caption = candidates_before[-1].text.strip()
                tbl.caption = best_caption
                tbl.title = best_caption

            # Candidate notes on last page
            candidates_after = [
                b for b in text_blocks
                if b.page_number == last_page and b.block_type == BlockType.TABLE_NOTE
            ]
            for n_blk in candidates_after:
                note_text = n_blk.text.strip()
                if note_text not in tbl.footnotes:
                    tbl.footnotes.append(note_text)

    def _interleave_elements(
        self,
        text_blocks: List[TextBlock],
        logical_tables: List[LogicalTable],
    ) -> List[Union[TextBlock, LogicalTable]]:
        """Sorts all blocks and tables in canonical reading order."""
        # For sorting, assign a representative (page, y) to each logical table
        items = []

        # Filter out caption and note blocks that have been absorbed into tables to avoid duplication
        caption_texts = set(tbl.caption for tbl in logical_tables if tbl.caption)
        footnote_texts = set(fn for tbl in logical_tables for fn in tbl.footnotes)

        for b in text_blocks:
            # We retain captions and notes in reading stream as well, but with clean types
            items.append({
                "type": "text",
                "page": b.page_number,
                "top": b.bbox.top,
                "obj": b
            })

        for t in logical_tables:
            first_page = min(t.source_pages) if t.source_pages else 1
            # Representative top from first cell or default
            first_top = 200.0
            if t.rows and len(t.rows[0]) > 0 and t.rows[0][0].source_bbox:
                first_top = t.rows[0][0].source_bbox.top

            items.append({
                "type": "table",
                "page": first_page,
                "top": first_top,
                "obj": t
            })

        # Sort by page, then by top coordinate
        items.sort(key=lambda x: (x["page"], x["top"]))
        return [item["obj"] for item in items]

    def _build_sections(
        self,
        elements: List[Union[TextBlock, LogicalTable]]
    ) -> List[SectionNode]:
        """Groups interleaved blocks into hierarchical section nodes."""
        root_sections: List[SectionNode] = []
        current_section = SectionNode(
            section_id="sec_root",
            title="Tổng quan",
            level=1
        )
        root_sections.append(current_section)

        for elem in elements:
            if isinstance(elem, TextBlock) and elem.block_type in (
                BlockType.HEADING_1, BlockType.HEADING_2, BlockType.HEADING_3
            ):
                # New section
                lvl = elem.heading_level or 2
                current_section = SectionNode(
                    section_id=f"sec_{len(root_sections) + 1}",
                    title=elem.text.strip(),
                    level=lvl
                )
                root_sections.append(current_section)
            else:
                current_section.blocks.append(elem)

        return root_sections
