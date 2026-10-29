"""
Text/Table Segmentation and Content Deduplication (Phase 2).
Categorizes elements into semantic blocks and strictly filters out words inside table bboxes.
"""

import logging
import re
from typing import Any, Dict, List, Optional, Set, Tuple
import uuid

from .models import (
    BoundingBox,
    TextBlock,
    TableFragment,
    BlockType,
)

logger = logging.getLogger(__name__)


class TextTableSegmenter:
    """
    Segments PDF page stream into TextBlocks and associates TableFragments.
    Enforces strict zero-duplication between table cells and text paragraphs.
    """

    CAPTION_REGEX = re.compile(
        r"^\s*(bảng|table|b\s*[\d\.]+)\s*(\d+|[ivx]+|[a-z0-9\.\-_]+)?\s*[:\-\.]?\s*(.*)$",
        re.IGNORECASE
    )

    NOTE_REGEX = re.compile(
        r"^\s*(ghi chú|chú thích|nguồn|note|source)\s*[:\-\.]?\s*(.*)$",
        re.IGNORECASE
    )

    HEADING_NUMBERING_REGEX = re.compile(
        r"^\s*(?:[IVXLCDM]+\.|\d+\.(?:\d+\.)*|[A-Z]\.|\d+\))\s+.+$"
    )

    def __init__(
        self,
        table_bbox_padding: float = 2.0,
        heading_font_size_min: float = 12.5,
        title_font_size_min: float = 15.0,
    ):
        self.table_bbox_padding = table_bbox_padding
        self.heading_font_size_min = heading_font_size_min
        self.title_font_size_min = title_font_size_min

    def segment_page(
        self,
        page_dict: Dict[str, Any],
        page_tables: List[TableFragment],
        document_id: str,
    ) -> List[TextBlock]:
        """
        Segments words on a single page into non-tabular TextBlocks.
        Filters out any words that fall within any table's bounding box.
        """
        page_number = page_dict["page_number"]
        words = page_dict.get("words", [])

        if not words:
            return []

        # 1. Filter out words falling inside any table bounding box on this page
        table_boxes = [t.bbox for t in page_tables]
        free_words = []

        for w in words:
            w_x0 = float(w["x0"])
            w_top = float(w["top"])
            w_x1 = float(w["x1"])
            w_bottom = float(w["bottom"])

            w_center_x = (w_x0 + w_x1) / 2.0
            w_center_y = (w_top + w_bottom) / 2.0

            # Check if word center falls inside any table box
            inside_table = False
            for tbox in table_boxes:
                if tbox.contains_point(w_center_x, w_center_y, tolerance=self.table_bbox_padding):
                    inside_table = True
                    break

            if not inside_table:
                free_words.append(w)

        if not free_words:
            return []

        # 2. Group free words into logical text lines
        lines = self._group_words_into_lines(free_words, page_number)

        # 3. Classify and group lines into TextBlocks
        text_blocks = self._group_lines_into_blocks(lines, document_id, page_number)
        return text_blocks

    def _group_words_into_lines(
        self,
        words: List[Dict[str, Any]],
        page_number: int,
        y_tolerance: float = 3.0,
    ) -> List[Dict[str, Any]]:
        """Groups words sharing similar vertical baseline into continuous lines."""
        if not words:
            return []

        # Sort words primarily by top (Y), secondarily by x0 (X)
        sorted_words = sorted(words, key=lambda w: (round(float(w["top"]) / y_tolerance), float(w["x0"])))

        lines = []
        current_line_words = [sorted_words[0]]

        for w in sorted_words[1:]:
            prev_w = current_line_words[-1]
            # Same line if vertical difference is small
            if abs(float(w["top"]) - float(prev_w["top"])) <= y_tolerance:
                current_line_words.append(w)
            else:
                # Flush line
                lines.append(self._build_line_record(current_line_words, page_number))
                current_line_words = [w]

        if current_line_words:
            lines.append(self._build_line_record(current_line_words, page_number))

        return lines

    def _build_line_record(self, words: List[Dict[str, Any]], page_number: int) -> Dict[str, Any]:
        """Constructs aggregated line structure from words."""
        # Sort words left-to-right
        words_sorted = sorted(words, key=lambda w: float(w["x0"]))
        text = " ".join(w["text"] for w in words_sorted)

        x0 = min(float(w["x0"]) for w in words_sorted)
        top = min(float(w["top"]) for w in words_sorted)
        x1 = max(float(w["x1"]) for w in words_sorted)
        bottom = max(float(w["bottom"]) for w in words_sorted)

        # Calculate average font size & boldness
        font_sizes = [float(w.get("size", 10.0)) for w in words_sorted]
        avg_size = sum(font_sizes) / len(font_sizes) if font_sizes else 10.0

        is_bold = any("bold" in str(w.get("fontname", "")).lower() for w in words_sorted)

        return {
            "text": text,
            "bbox": BoundingBox(x0=x0, top=top, x1=x1, bottom=bottom, page_number=page_number),
            "font_size": avg_size,
            "is_bold": is_bold,
        }

    def _group_lines_into_blocks(
        self,
        lines: List[Dict[str, Any]],
        document_id: str,
        page_number: int,
    ) -> List[TextBlock]:
        """Groups lines into coherent paragraphs or headings based on vertical gap and type."""
        blocks: List[TextBlock] = []
        if not lines:
            return []

        reading_order = 0

        for line in lines:
            text = line["text"].strip()
            if not text:
                continue

            bbox: BoundingBox = line["bbox"]
            font_size: float = line["font_size"]
            is_bold: bool = line["is_bold"]

            # Classify block type
            block_type = BlockType.PARAGRAPH
            heading_level = None

            # Caption check
            if self.CAPTION_REGEX.match(text):
                block_type = BlockType.TABLE_CAPTION
            # Note check
            elif self.NOTE_REGEX.match(text):
                block_type = BlockType.TABLE_NOTE
            # Heading check by font size / bold / numbering
            elif font_size >= self.title_font_size_min or (is_bold and font_size >= self.heading_font_size_min):
                block_type = BlockType.HEADING_1
                heading_level = 1
            elif self.HEADING_NUMBERING_REGEX.match(text) and (is_bold or font_size >= 11.0):
                block_type = BlockType.HEADING_2
                heading_level = 2
            elif text.startswith(("-", "•", "+", "*")) or re.match(r"^\d+\.\s+", text):
                block_type = BlockType.LIST_ITEM

            block_id = f"blk_{document_id}_p{page_number}_{reading_order}"
            reading_order += 1

            blocks.append(
                TextBlock(
                    block_id=block_id,
                    document_id=document_id,
                    page_number=page_number,
                    bbox=bbox,
                    text=text,
                    reading_order=reading_order,
                    block_type=block_type,
                    font_size=font_size,
                    is_bold=is_bold,
                    heading_level=heading_level,
                    source_parser="pdfplumber_segmented"
                )
            )

        return blocks
