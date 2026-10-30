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
    LogicalFigure,
    TableFragment,
    SectionNode,
    CanonicalDocument,
    BlockType,
    DataType,
    TableOfContents,
)
from .numeric_parser import NumericParser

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
        table_of_contents: Optional[TableOfContents] = None,
        figures: Optional[List[LogicalFigure]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> CanonicalDocument:
        """
        Reconstructs the hierarchical document representation.
        """
        doc_figures = figures or []

        # 1. Associate captions and notes to tables
        self._associate_table_contexts(text_blocks, logical_tables)

        # 1b. Associate captions to figures
        self._associate_figure_contexts(text_blocks, doc_figures)

        # 2. Establish reading order interleaving TextBlocks, LogicalTables, and LogicalFigures
        unified_elements: List[Union[TextBlock, LogicalTable, LogicalFigure]] = self._interleave_elements(
            text_blocks, logical_tables, doc_figures
        )

        # 2b. Merge cross-page continuous paragraphs
        unified_elements = self._merge_cross_page_paragraphs(unified_elements)


        # 3. Detect document title if not provided
        doc_title = title
        if not doc_title:
            # First check for explicit DOCUMENT_TITLE reconstructed from cover page
            cover_titles = [
                b for b in text_blocks
                if b.block_type == BlockType.DOCUMENT_TITLE and len(b.text.strip()) > 5
            ]
            if cover_titles:
                doc_title = cover_titles[0].text.strip()
            else:
                # Look for prominent title candidate in early heading blocks
                candidates = [
                    b for b in text_blocks[:15]
                    if b.block_type == BlockType.HEADING_1
                    and len(b.text.strip()) >= 10
                    and not b.text.lower().startswith("mẫu")
                    and not b.text.strip().startswith("***")
                ]
                if candidates:
                    doc_title = candidates[0].text.strip()
                else:
                    for b in text_blocks:
                        if b.block_type == BlockType.HEADING_1 and len(b.text.strip()) > 5:
                            doc_title = b.text.strip()
                            break
            if not doc_title and text_blocks:
                doc_title = text_blocks[0].text.strip()[:60]
            if not doc_title:
                doc_title = "Tài liệu kỹ thuật nông nghiệp"

        # 3b. Attach cover metadata if cover page blocks exist
        doc_metadata = dict(metadata or {})
        cover_blocks = [
            b for b in text_blocks
            if b.block_type in (
                BlockType.DOCUMENT_TITLE,
                BlockType.COVER_SUBTITLE,
                BlockType.COVER_METADATA,
                BlockType.DECORATIVE_TEXT,
            )
        ]
        if cover_blocks:
            doc_metadata["cover"] = {
                "detected": True,
                "document_title": doc_title,
                "title_source_blocks": [b.block_id for b in cover_blocks if b.block_type == BlockType.DOCUMENT_TITLE],
                "subtitles": [b.text for b in cover_blocks if b.block_type == BlockType.COVER_SUBTITLE],
            }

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
            figures=doc_figures,
            table_of_contents=table_of_contents,
            metadata=doc_metadata,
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

            first_top = 200.0
            if tbl.rows and len(tbl.rows[0]) > 0 and tbl.rows[0][0].source_bbox:
                first_top = tbl.rows[0][0].source_bbox.top

            last_bottom = first_top + 100.0
            if tbl.rows and len(tbl.rows[-1]) > 0 and tbl.rows[-1][0].source_bbox:
                last_bottom = tbl.rows[-1][0].source_bbox.bottom

            # Candidate blocks on first page: must be strictly above table top and within 80pt proximity
            candidates_before = [
                b for b in text_blocks
                if b.page_number == first_page
                and b.block_type == BlockType.TABLE_CAPTION
                and b.bbox.bottom <= first_top + 15.0
                and (first_top - b.bbox.bottom) < 80.0
            ]
            if candidates_before:
                # Closest caption above the table
                closest_cap = max(candidates_before, key=lambda b: b.bbox.bottom)
                best_caption = closest_cap.text.strip()
                tbl.caption = best_caption
                tbl.title = best_caption

                # Extract unit from caption if available
                u = NumericParser.extract_unit_from_header(best_caption)
                if u and "__table__" not in tbl.units:
                    tbl.units["__table__"] = u
                    for col in tbl.columns:
                        if not col.unit and col.data_type == DataType.NUMBER:
                            col.unit = u
                    for row in tbl.rows:
                        for c_idx, cell in enumerate(row):
                            if c_idx < len(tbl.columns) and tbl.columns[c_idx].unit and not cell.unit:
                                cell.unit = tbl.columns[c_idx].unit

            # Candidate notes on last page: must be strictly below table bottom and within 60pt proximity
            candidates_after = [
                b for b in text_blocks
                if b.page_number == last_page
                and b.block_type == BlockType.TABLE_NOTE
                and b.bbox.top >= last_bottom - 15.0
                and (b.bbox.top - last_bottom) < 60.0
            ]
            for n_blk in candidates_after:
                note_text = n_blk.text.strip()
                if note_text not in tbl.footnotes:
                    tbl.footnotes.append(note_text)

    def _associate_figure_contexts(
        self,
        text_blocks: List[TextBlock],
        figures: List[LogicalFigure],
    ) -> None:
        """Finds nearest caption block for each figure and associates block ID and bbox."""
        for fig in figures:
            p_num = fig.page_number
            f_bbox = fig.bbox

            # Look for FIGURE_CAPTION blocks on same page within 80pt above or below figure
            cap_candidates = [
                b for b in text_blocks
                if b.page_number == p_num
                and b.block_type == BlockType.FIGURE_CAPTION
                and (
                    # Caption below figure: 0 <= b.bbox.top - f_bbox.bottom <= 80
                    (0.0 <= (b.bbox.top - f_bbox.bottom) <= 80.0)
                    or
                    # Caption above figure: 0 <= f_bbox.top - b.bbox.bottom <= 60
                    (0.0 <= (f_bbox.top - b.bbox.bottom) <= 60.0)
                )
            ]
            if cap_candidates:
                # If fig already has caption text, prefer exact or closest match
                if fig.caption:
                    matching = [b for b in cap_candidates if b.text.strip() == fig.caption.strip()]
                    best = matching[0] if matching else min(cap_candidates, key=lambda b: abs(b.bbox.top - f_bbox.bottom))
                else:
                    best = min(cap_candidates, key=lambda b: abs(b.bbox.top - f_bbox.bottom))

                fig.caption = best.text.strip()
                fig.caption_block_id = best.block_id
                fig.caption_bbox = best.bbox

    def _interleave_elements(
        self,
        text_blocks: List[TextBlock],
        logical_tables: List[LogicalTable],
        figures: Optional[List[LogicalFigure]] = None,
    ) -> List[Union[TextBlock, LogicalTable, LogicalFigure]]:
        """Sorts all blocks, tables, and figures in canonical reading order."""
        items = []
        doc_figures = figures or []

        # Filter out caption and note blocks that have been absorbed into tables to avoid duplication
        caption_texts = set(tbl.caption for tbl in logical_tables if tbl.caption)
        footnote_texts = set(fn for tbl in logical_tables for fn in tbl.footnotes)

        # Filter out caption blocks that have been absorbed into figures to avoid duplication
        fig_caption_texts = set(fig.caption.strip() for fig in doc_figures if fig.caption)
        fig_caption_block_ids = set(fig.caption_block_id for fig in doc_figures if fig.caption_block_id)

        for b in text_blocks:
            # If this block was absorbed as a table caption or table note, do not duplicate in reading stream
            if b.block_type == BlockType.TABLE_CAPTION and b.text.strip() in caption_texts:
                continue
            if b.block_type == BlockType.TABLE_NOTE and b.text.strip() in footnote_texts:
                continue
            # If this block was absorbed as a figure caption, do not duplicate in reading stream
            if b.block_type == BlockType.FIGURE_CAPTION and (
                b.block_id in fig_caption_block_ids or b.text.strip() in fig_caption_texts
            ):
                continue

            items.append({
                "type": "text",
                "page": b.page_number,
                "top": b.bbox.top,
                "obj": b
            })

        for t in logical_tables:
            first_page = min(t.source_pages) if t.source_pages else 1
            first_top = 200.0
            if t.rows and len(t.rows[0]) > 0 and t.rows[0][0].source_bbox:
                first_top = t.rows[0][0].source_bbox.top

            # Position table at absorbed caption location if exists
            matching_cap_blocks = [
                b for b in text_blocks
                if b.page_number == first_page
                and b.block_type == BlockType.TABLE_CAPTION
                and b.text.strip() == t.caption
            ]
            if matching_cap_blocks:
                first_top = matching_cap_blocks[0].bbox.top

            items.append({
                "type": "table",
                "page": first_page,
                "top": first_top,
                "obj": t
            })

        for f in doc_figures:
            first_top = f.bbox.top
            # If caption was above the figure, reading order starts at caption top
            if f.caption_bbox and f.caption_bbox.bottom <= f.bbox.top:
                first_top = f.caption_bbox.top

            items.append({
                "type": "figure",
                "page": f.page_number,
                "top": first_top,
                "obj": f
            })

        # Sort by page, then by top coordinate
        items.sort(key=lambda x: (x["page"], x["top"]))
        return [item["obj"] for item in items]

    def _merge_cross_page_paragraphs(
        self,
        elements: List[Union[TextBlock, LogicalTable]]
    ) -> List[Union[TextBlock, LogicalTable]]:
        """
        Merges consecutive paragraphs that span across page boundaries when
        there is clear evidence of continuation (e.g. no terminal punctuation,
        continuation syntax, no intervening heading/table), safely skipping
        intervening page layout artifacts (page numbers, headers/footers).
        """
        if not elements:
            return []

        merged: List[Union[TextBlock, LogicalTable]] = []

        for curr in elements:
            if not merged:
                merged.append(curr)
                continue

            # If curr is a body paragraph or list item continuation, check if it continues across pages
            if isinstance(curr, TextBlock) and curr.block_type in (
                BlockType.PARAGRAPH, BlockType.ORDERED_LIST_ITEM, BlockType.LIST_ITEM
            ):
                # Find the most recent non-artifact block in merged
                prev_content_idx = None
                for idx in range(len(merged) - 1, -1, -1):
                    item = merged[idx]
                    if isinstance(item, TextBlock) and item.block_type in (
                        BlockType.PAGE_NUMBER, BlockType.HEADER_FOOTER
                    ):
                        continue
                    prev_content_idx = idx
                    break

                if prev_content_idx is not None:
                    prev = merged[prev_content_idx]
                    if (
                        isinstance(prev, TextBlock)
                        and prev.page_number != curr.page_number
                    ):
                        can_continue = False
                        if prev.block_type == BlockType.PARAGRAPH and curr.block_type == BlockType.PARAGRAPH:
                            can_continue = True
                        elif prev.block_type in (BlockType.ORDERED_LIST_ITEM, BlockType.LIST_ITEM) and curr.block_type == BlockType.PARAGRAPH:
                            can_continue = True

                        if can_continue:
                            prev_text = prev.text.rstrip()
                            curr_text = curr.text.lstrip()

                            not_terminal = not prev_text.endswith((".", "!", "?", ":"))
                            ends_with_comma_or_hyphen = prev_text.endswith((",", ";", "-"))
                            starts_lowercase = curr_text and curr_text[0].islower()

                            if (not_terminal or ends_with_comma_or_hyphen) and (starts_lowercase or not_terminal):
                                # Merge curr into prev
                                if prev_text.endswith("-"):
                                    prev.text = prev_text[:-1] + " " + curr_text
                                else:
                                    prev.text = prev_text + " " + curr_text

                                prev.source_spans.extend(curr.source_spans)
                                continue

            merged.append(curr)

        return merged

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
                BlockType.HEADING_1, BlockType.HEADING_2, BlockType.HEADING_3, BlockType.HEADING_4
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
                # Omit presentation layout artifacts from section blocks
                if isinstance(elem, TextBlock) and elem.block_type in (
                    BlockType.PAGE_NUMBER, BlockType.HEADER_FOOTER
                ):
                    continue
                current_section.blocks.append(elem)

        return root_sections

