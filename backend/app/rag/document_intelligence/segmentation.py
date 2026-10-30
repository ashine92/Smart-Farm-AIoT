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

    FIGURE_CAPTION_REGEX = re.compile(
        r"^\s*(hình|figure|fig\.|sơ đồ|biểu đồ)\s+(\d+(?:\.\d+)*)[\.:\-–—]?\s*(.*)$",
        re.IGNORECASE
    )

    NOTE_REGEX = re.compile(
        r"^\s*(ghi chú|chú thích|nguồn|note|source)\s*[:\-\.]?\s*(.*)$",
        re.IGNORECASE
    )

    ROMAN_HEADING_REGEX = re.compile(
        r"^\s*([IVXLCDM]+)\.\s+([^\n\r]+)$"
    )

    NUMBERED_HEADING_REGEX = re.compile(
        r"^\s*(\d+(?:\.\d+)*)[\.\)]\s+([^\n\r]+)$"
    )


    CHAPTER_HEADING_REGEX = re.compile(
        r"^\s*(?:CHƯƠNG|PHẦN|MỤC|BÀI)\s+([0-9IVXLCDM]+)\b",
        re.IGNORECASE
    )

    ORDERED_MARKER_REGEX = re.compile(
        r"^\s*(\d+)[\.\)]\s+(.*)$"
    )

    BULLET_MARKER_REGEX = re.compile(
        r"^\s*[-•+*–]\s+(.*)$"
    )

    PAGE_NUMBER_REGEX = re.compile(
        r"^\s*(?:(?:trang|page)\s+)?(?:[-–—~\[\(]\s*)?([0-9]+|[ivxlcdm]+)(?:\s*(?:[/|]|of|trên)\s*([0-9]+|[ivxlcdm]+))?(?:\s*[-–—~\]\)])?\s*$",
        re.IGNORECASE
    )

    def __init__(
        self,
        table_bbox_padding: float = 2.0,
        heading_font_size_min: float = 12.5,
        title_font_size_min: float = 15.0,
        header_margin_pt: float = 55.0,
        footer_margin_pt: float = 55.0,
    ):
        self.table_bbox_padding = table_bbox_padding
        self.heading_font_size_min = heading_font_size_min
        self.title_font_size_min = title_font_size_min
        self.header_margin_pt = header_margin_pt
        self.footer_margin_pt = footer_margin_pt
        self.running_headers_footers: set = set()

    def pre_scan_document_headers_footers(self, page_data_list: List[Dict[str, Any]]) -> None:
        """
        Analyzes lines in header and footer marginal zones across all pages
        to discover document-level repeated running headers or footers.
        """
        self.running_headers_footers.clear()
        if len(page_data_list) < 2:
            return

        header_footer_candidates: Dict[str, set] = {}

        for page_data in page_data_list:
            page_num = page_data["page_number"]
            page_h = float(page_data.get("height", 842.0))
            words = page_data.get("words", [])
            if not words:
                continue

            header_max_y = max(self.header_margin_pt, page_h * 0.08)
            footer_min_y = min(page_h - self.footer_margin_pt, page_h * 0.92)

            marginal_words = [
                w for w in words
                if float(w["top"]) <= header_max_y or float(w["bottom"]) >= footer_min_y
            ]
            lines = self._group_words_into_lines(marginal_words, page_num)
            for line in lines:
                text = line["text"].strip()
                if not text or self.PAGE_NUMBER_REGEX.match(text):
                    continue
                norm_text = re.sub(r"\s+", " ", text).lower()
                norm_clean = re.sub(r"(^\d+\s*|\s*\d+$)", "", norm_text).strip()
                for cand in (norm_text, norm_clean):
                    if 4 <= len(cand) <= 90:
                        if cand not in header_footer_candidates:
                            header_footer_candidates[cand] = set()
                        header_footer_candidates[cand].add(page_num)

        for norm_text, pages in header_footer_candidates.items():
            if len(pages) >= 2:
                self.running_headers_footers.add(norm_text)

    def segment_page(
        self,
        page_dict: Dict[str, Any],
        page_tables: List[TableFragment],
        document_id: str,
        figure_bboxes: Optional[List[BoundingBox]] = None,
        is_toc_page: bool = False,
        is_cover_page: bool = False,
    ) -> List[TextBlock]:
        """
        Segments words on a single page into non-tabular TextBlocks.
        Filters out any words that fall within any table's or figure's bounding box.
        If is_toc_page is True, wraps words into a BlockType.TOC block to prevent
        fake body headings and body paragraphs.
        If is_cover_page is True, separates decorative/rotated spine words and reconstructs
        canonical document title and cover subtitle.
        """
        page_number = page_dict["page_number"]
        page_h = float(page_dict.get("height", 842.0))
        page_w = float(page_dict.get("width", 595.0))
        words = page_dict.get("words", [])

        if not words:
            return []

        # 1. Filter out words falling inside any table or figure bounding box on this page
        table_boxes = [t.bbox for t in page_tables]
        fig_boxes = [] if is_cover_page else (figure_bboxes or [])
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

            if inside_table:
                continue

            # Check if word center falls inside any confirmed figure box
            inside_fig = False
            for fbox in fig_boxes:
                if fbox.contains_point(w_center_x, w_center_y, tolerance=0.0):
                    inside_fig = True
                    break

            if not inside_fig:
                free_words.append(w)

        if not free_words:
            return []

        # If page is confirmed Cover Page, reconstruct canonical title, subtitle, and decorative text
        if is_cover_page:
            # 1. Segregate decorative / rotated words from horizontal title words
            horizontal_words = [
                w for w in free_words
                if w.get("upright", True) and float(w.get("x0", 0.0)) >= 15.0
            ]
            decorative_words = [
                w for w in free_words
                if (not w.get("upright", True)) or float(w.get("x1", 0.0)) <= 15.0
            ]

            cover_blocks: List[TextBlock] = []
            reading_order = 0

            # 2. Group horizontal words into lines
            if horizontal_words:
                lines = self._group_words_into_lines(horizontal_words, page_number)
                if lines:
                    max_font = max((l["font_size"] for l in lines), default=12.0)
                    title_threshold = max(18.0, max_font * 0.45)

                    title_lines = [l for l in lines if l["font_size"] >= title_threshold]
                    subtitle_lines = [l for l in lines if l["font_size"] < title_threshold]

                    # Document Title Block
                    if title_lines:
                        title_text = " ".join(l["text"] for l in title_lines)
                        title_spans = [
                            {"page": page_number, "bbox": l["bbox"].to_list(), "text": l["text"]}
                            for l in title_lines
                        ]
                        t_bbox = BoundingBox(
                            x0=min(l["bbox"].x0 for l in title_lines),
                            top=min(l["bbox"].top for l in title_lines),
                            x1=max(l["bbox"].x1 for l in title_lines),
                            bottom=max(l["bbox"].bottom for l in title_lines),
                            page_number=page_number,
                        )
                        cover_blocks.append(
                            TextBlock(
                                block_id=f"blk_{document_id}_p{page_number}_title",
                                document_id=document_id,
                                page_number=page_number,
                                bbox=t_bbox,
                                text=title_text,
                                reading_order=reading_order,
                                block_type=BlockType.DOCUMENT_TITLE,
                                font_size=max_font,
                                is_bold=True,
                                source_parser="pdfplumber_layout",
                                source_spans=title_spans,
                            )
                        )
                        reading_order += 1

                    # Subtitle / Publisher / Project Block
                    if subtitle_lines:
                        sub_text = " ".join(l["text"] for l in subtitle_lines)
                        sub_spans = [
                            {"page": page_number, "bbox": l["bbox"].to_list(), "text": l["text"]}
                            for l in subtitle_lines
                        ]
                        s_bbox = BoundingBox(
                            x0=min(l["bbox"].x0 for l in subtitle_lines),
                            top=min(l["bbox"].top for l in subtitle_lines),
                            x1=max(l["bbox"].x1 for l in subtitle_lines),
                            bottom=max(l["bbox"].bottom for l in subtitle_lines),
                            page_number=page_number,
                        )
                        cover_blocks.append(
                            TextBlock(
                                block_id=f"blk_{document_id}_p{page_number}_sub",
                                document_id=document_id,
                                page_number=page_number,
                                bbox=s_bbox,
                                text=sub_text,
                                reading_order=reading_order,
                                block_type=BlockType.COVER_SUBTITLE,
                                font_size=min(l["font_size"] for l in subtitle_lines),
                                is_bold=False,
                                source_parser="pdfplumber_layout",
                                source_spans=sub_spans,
                            )
                        )
                        reading_order += 1

            # 3. Create decorative text block if any
            if decorative_words:
                all_spans = [
                    {
                        "page": page_number,
                        "bbox": [float(w["x0"]), float(w["top"]), float(w["x1"]), float(w["bottom"])],
                        "text": w.get("text", ""),
                    }
                    for w in decorative_words
                ]
                dec_bbox = BoundingBox(
                    x0=min(float(w["x0"]) for w in decorative_words),
                    top=min(float(w["top"]) for w in decorative_words),
                    x1=max(float(w["x1"]) for w in decorative_words),
                    bottom=max(float(w["bottom"]) for w in decorative_words),
                    page_number=page_number,
                )
                cover_blocks.append(
                    TextBlock(
                        block_id=f"blk_{document_id}_p{page_number}_dec",
                        document_id=document_id,
                        page_number=page_number,
                        bbox=dec_bbox,
                        text=" ".join(w.get("text", "") for w in decorative_words),
                        reading_order=999,
                        block_type=BlockType.DECORATIVE_TEXT,
                        font_size=5.0,
                        is_bold=False,
                        source_parser="pdfplumber_layout",
                        source_spans=all_spans,
                    )
                )

            return cover_blocks

        # If page is confirmed Table of Contents, wrap as TOC block without emitting body headings/paragraphs
        if is_toc_page:
            all_spans = [
                {
                    "page": page_number,
                    "bbox": [float(w["x0"]), float(w["top"]), float(w["x1"]), float(w["bottom"])],
                    "text": w.get("text", ""),
                }
                for w in free_words
            ]
            full_text = " ".join(w.get("text", "") for w in free_words)
            bbox = BoundingBox(
                x0=min(float(w["x0"]) for w in free_words),
                top=min(float(w["top"]) for w in free_words),
                x1=max(float(w["x1"]) for w in free_words),
                bottom=max(float(w["bottom"]) for w in free_words),
                page_number=page_number,
            )
            return [
                TextBlock(
                    block_id=f"blk_{document_id}_p{page_number}_toc",
                    document_id=document_id,
                    page_number=page_number,
                    bbox=bbox,
                    text=full_text,
                    reading_order=0,
                    block_type=BlockType.TOC,
                    font_size=12.0,
                    is_bold=False,
                    source_parser="pdfplumber_toc",
                    source_spans=all_spans,
                )
            ]

        # 2. Group free words into logical text lines
        lines = self._group_words_into_lines(free_words, page_number)

        # 3. Classify and group lines into TextBlocks
        text_blocks = self._group_lines_into_blocks(
            lines, document_id, page_number, page_height=page_h, page_width=page_w
        )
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
            # Same line if vertical difference is small and orientation matches
            if (
                abs(float(w["top"]) - float(prev_w["top"])) <= y_tolerance
                and w.get("upright", True) == prev_w.get("upright", True)
            ):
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
        line_parts = []
        for i, w in enumerate(words_sorted):
            if i == 0:
                line_parts.append(w["text"])
            else:
                prev_w = words_sorted[i - 1]
                gap_x = float(w["x0"]) - float(prev_w["x1"])
                font_sz = float(w.get("size", 10.0))
                intra_word_gap = max(2.0, font_sz * 0.20)
                # If gap is narrower than font-relative intra-word threshold, characters belong to the same word
                if gap_x < intra_word_gap:
                    line_parts.append(w["text"])
                else:
                    line_parts.append(" " + w["text"])
        text = "".join(line_parts)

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
            "words": words_sorted,
        }

    @staticmethod
    def _join_lines_text(text_a: str, text_b: str) -> str:
        """Joins two lines of text cleanly, safely handling line-end hyphenation."""
        text_a = text_a.rstrip()
        text_b = text_b.lstrip()
        if not text_a:
            return text_b
        if not text_b:
            return text_a

        # Soft-hyphen handling
        if text_a.endswith("-"):
            # Check if numeric range like "1.200 -" or "20 -"
            if re.search(r"\d+\s*-$", text_a) or re.search(r"^-\s*\d+", text_b):
                return f"{text_a} {text_b}"
            # Word split across lines, e.g. "phát-" + "triển" -> "phát triển"
            prefix_match = re.search(r"([A-Za-zÀ-ỹ]+)-$", text_a)
            suffix_match = re.match(r"^([A-Za-zÀ-ỹ]+)", text_b)
            if prefix_match and suffix_match:
                return f"{text_a[:-1]} {text_b}"

        return f"{text_a} {text_b}"

    def _classify_line(
        self,
        line: Dict[str, Any],
        page_height: float = 842.0,
        page_width: float = 595.0,
        page_number: int = 1,
    ) -> Tuple[BlockType, Optional[int]]:
        """Classifies a physical line into a BlockType and optional heading level."""
        text = line["text"].strip()
        if not text:
            return BlockType.UNKNOWN, None

        font_size = line["font_size"]
        is_bold = line["is_bold"]
        bbox = line["bbox"]

        # 0. Check for Page Number and Running Header / Footer in marginal zones
        header_threshold = max(self.header_margin_pt, page_height * 0.08)
        footer_threshold = min(page_height - self.footer_margin_pt, page_height * 0.92)

        in_header_zone = bbox.top <= header_threshold
        in_footer_zone = bbox.bottom >= footer_threshold

        if in_header_zone or in_footer_zone:
            # Check for page numbers (e.g. "12", "- 12 -", "Trang 12", "Page 12 of 50", "iv")
            if self.PAGE_NUMBER_REGEX.match(text):
                return BlockType.PAGE_NUMBER, None

            # Check for running headers/footers repeated across document
            norm_line = re.sub(r"\s+", " ", text).lower()
            norm_clean = re.sub(r"(^\d+\s*|\s*\d+$)", "", norm_line).strip()
            if (
                norm_line in self.running_headers_footers
                or norm_clean in self.running_headers_footers
                or bool(re.search(r"sổ\s*tay\s*hướng\s*dẫn\s*kỹ\s*thuật", norm_line))
            ):
                return BlockType.HEADER_FOOTER, None

        # 1. Table Caption check
        if self.CAPTION_REGEX.match(text):
            return BlockType.TABLE_CAPTION, None

        # 1b. Figure Caption check
        if self.FIGURE_CAPTION_REGEX.match(text) and not ("...." in text or ". . ." in text):
            return BlockType.FIGURE_CAPTION, None

        # 2. Table Note check
        if self.NOTE_REGEX.match(text):
            return BlockType.TABLE_NOTE, None

        # 3. Chapter / Part heading
        if self.CHAPTER_HEADING_REGEX.match(text):
            return BlockType.HEADING_1, 1

        # 4. Major Document Title (e.g. TÀI LIỆU MÔ HÌNH NÔNG NGHIỆP, LỜI CẢM ƠN)
        is_major_title = (
            (font_size >= 22.0 and len(text) <= 90 and not text.endswith("."))
            or (is_bold and font_size >= self.heading_font_size_min and len(text) <= 80 and not text.endswith("."))
            or (text.isupper() and font_size >= self.title_font_size_min and len(text) <= 80 and not text.endswith("."))
        )
        if is_major_title:
            if not self.ROMAN_HEADING_REGEX.match(text) and not self.NUMBERED_HEADING_REGEX.match(text):
                return BlockType.HEADING_1, 1

        # 5. Roman numeral section heading (e.g. I. Giới thiệu tổng quan)
        roman_match = self.ROMAN_HEADING_REGEX.match(text)
        if roman_match:
            title_part = roman_match.group(2).strip()
            if len(title_part) <= 90 and not title_part.endswith((".", ",", ";")):
                return BlockType.HEADING_2, 2

        # 6. Numbered heading vs ordered list (e.g. 1. Phạm vi áp dụng)
        numbered_match = self.NUMBERED_HEADING_REGEX.match(text)
        if numbered_match:
            num_part = numbered_match.group(1)
            title_part = numbered_match.group(2).strip()
            depth = num_part.count(".") + 1 if "." in num_part else 1
            lvl = 3 if depth <= 2 else 4

            if depth >= 2:
                # Hierarchical section numbering (e.g. 2.3. Chuẩn bị đất, 3.1.1. Yêu cầu sinh thái)
                is_heading = is_bold or (len(title_part) <= 85 and not title_part.endswith((".", "!", "?", ";")))
                if is_heading:
                    return (BlockType.HEADING_3 if lvl == 3 else BlockType.HEADING_4), lvl
                else:
                    return BlockType.ORDERED_LIST_ITEM, None
            else:
                # depth == 1 (e.g. "1. Phạm vi áp dụng", "1. Luật số...", "4. QCVN...")
                # A single number is a HEADING only if it has explicit heading styling:
                # bold AND (larger font size >= heading_font_size_min OR all caps)
                # AND short title without terminal sentence punctuation
                is_heading = (
                    is_bold
                    and (font_size >= self.heading_font_size_min or title_part.isupper())
                    and len(title_part) <= 85
                    and not title_part.endswith((".", "!", "?", ";"))
                )
                if is_heading:
                    return BlockType.HEADING_3, 3
                else:
                    return BlockType.ORDERED_LIST_ITEM, None

        # 7. Unordered list item (bullets)
        if text.startswith(("-", "•", "+", "*", "–")):
            return BlockType.LIST_ITEM, None

        # 8. Default: Regular body paragraph line
        return BlockType.PARAGRAPH, None

    def _refine_list_sequences(self, lines: List[Dict[str, Any]]) -> None:
        """
        Scans lines on the page to identify ordered list item sequences.
        If multiple lines share a base left margin and form an ordered numerical
        sequence (e.g. 1, 2, 3... or continuation sequence 4, 5, 6...),
        ensures they are uniformly classified as BlockType.ORDERED_LIST_ITEM.
        """
        candidates = []
        for idx, line in enumerate(lines):
            text = line["text"].strip()
            m = self.ORDERED_MARKER_REGEX.match(text)
            if m:
                try:
                    num = int(m.group(1))
                    candidates.append({
                        "idx": idx,
                        "num": num,
                        "x0": line["bbox"].x0,
                        "line": line
                    })
                except ValueError:
                    continue

        if len(candidates) < 2:
            return

        # Group candidates by approximate margin (+/- 6pt)
        by_margin: Dict[int, List[Dict[str, Any]]] = {}
        for c in candidates:
            bucket = int(round(c["x0"] / 6.0) * 6)
            by_margin.setdefault(bucket, []).append(c)

        for bucket, items in by_margin.items():
            if len(items) < 2:
                continue
            # Check for monotonic sequence or step increases
            seq_pairs = 0
            for i in range(len(items) - 1):
                diff = items[i + 1]["num"] - items[i]["num"]
                if 1 <= diff <= 3:
                    seq_pairs += 1

            if seq_pairs >= 1:
                for item in items:
                    item["line"]["block_type"] = BlockType.ORDERED_LIST_ITEM
                    item["line"]["heading_level"] = None

    def _group_lines_into_blocks(
        self,
        lines: List[Dict[str, Any]],
        document_id: str,
        page_number: int,
        page_height: float = 842.0,
        page_width: float = 595.0,
    ) -> List[TextBlock]:
        """
        Reconstructs logical paragraphs and blocks from physical lines.
        Groups contiguous physical lines belonging to the same logical paragraph
        or multi-line list item while preserving classifications, layout geometry,
        hanging indentation, and source spans.
        """
        blocks: List[TextBlock] = []
        if not lines:
            return []

        # Classify each line
        classified_lines = []
        for line in lines:
            text = line["text"].strip()
            if not text:
                continue
            b_type, h_level = self._classify_line(
                line, page_height=page_height, page_width=page_width, page_number=page_number
            )
            classified_lines.append({
                **line,
                "block_type": b_type,
                "heading_level": h_level,
            })

        if not classified_lines:
            return []

        # List sequence awareness pre-pass
        self._refine_list_sequences(classified_lines)

        # Compute median line gap for body lines on this page
        body_gaps = []
        for i in range(len(classified_lines) - 1):
            g = classified_lines[i + 1]["bbox"].top - classified_lines[i]["bbox"].bottom
            if 0.0 <= g <= 25.0:
                body_gaps.append(g)
        median_gap = sorted(body_gaps)[len(body_gaps) // 2] if body_gaps else 3.0

        # Normal left margin for body lines
        body_x0s = [l["bbox"].x0 for l in classified_lines if l["block_type"] == BlockType.PARAGRAPH]
        normal_x0 = min(body_x0s) if body_x0s else 60.0

        reading_order = 0
        current_lines: List[Dict[str, Any]] = []
        current_type: Optional[BlockType] = None
        current_level: Optional[int] = None

        def flush_current():
            nonlocal reading_order
            if not current_lines:
                return

            # Aggregate text with soft-hyphen handling
            agg_text = current_lines[0]["text"]
            for nxt in current_lines[1:]:
                agg_text = self._join_lines_text(agg_text, nxt["text"])

            # Aggregate bbox enclosing all lines
            agg_bbox = BoundingBox(
                x0=min(l["bbox"].x0 for l in current_lines),
                top=min(l["bbox"].top for l in current_lines),
                x1=max(l["bbox"].x1 for l in current_lines),
                bottom=max(l["bbox"].bottom for l in current_lines),
                page_number=page_number,
            )

            # Source spans preserving provenance for each physical line
            source_spans = [
                {
                    "page": page_number,
                    "bbox": l["bbox"].to_list(),
                    "text": l["text"],
                }
                for l in current_lines
            ]

            avg_size = sum(l["font_size"] for l in current_lines) / len(current_lines)
            is_bold = any(l["is_bold"] for l in current_lines)

            block_id = f"blk_{document_id}_p{page_number}_{reading_order}"
            reading_order += 1

            blocks.append(
                TextBlock(
                    block_id=block_id,
                    document_id=document_id,
                    page_number=page_number,
                    bbox=agg_bbox,
                    text=agg_text,
                    reading_order=reading_order,
                    block_type=current_type or BlockType.PARAGRAPH,
                    font_size=avg_size,
                    is_bold=is_bold,
                    heading_level=current_level,
                    source_parser="pdfplumber_segmented",
                    source_spans=source_spans,
                )
            )

        for line in classified_lines:
            b_type = line["block_type"]
            h_level = line["heading_level"]

            # If currently accumulating an ORDERED_LIST_ITEM or LIST_ITEM
            if current_type in (BlockType.ORDERED_LIST_ITEM, BlockType.LIST_ITEM):
                prev = current_lines[-1]
                gap = line["bbox"].top - prev["bbox"].bottom

                # Check whether 'line' is a continuation of current list item:
                is_ordered_match = bool(self.ORDERED_MARKER_REGEX.match(line["text"]))
                is_bullet_match = bool(self.BULLET_MARKER_REGEX.match(line["text"]))

                is_new_ordered = is_ordered_match and abs(line["bbox"].x0 - current_lines[0]["bbox"].x0) <= 6.0

                if current_type == BlockType.LIST_ITEM:
                    is_new_bullet = is_bullet_match
                else:
                    is_new_bullet = is_bullet_match and (
                        prev["text"].rstrip().endswith((".", "!", "?"))
                        or abs(line["bbox"].x0 - current_lines[0]["bbox"].x0) <= 6.0
                    )

                is_new_list_marker = is_new_ordered or is_new_bullet

                is_artifact = b_type in (BlockType.HEADER_FOOTER, BlockType.PAGE_NUMBER)
                is_major_heading = b_type in (BlockType.HEADING_1, BlockType.HEADING_2) or (
                    b_type in (BlockType.HEADING_3, BlockType.HEADING_4)
                    and abs(line["bbox"].x0 - current_lines[0]["bbox"].x0) <= 4.0
                    and not (line["bbox"].x0 >= current_lines[0]["bbox"].x0 + 8.0)
                )
                is_table = b_type in (BlockType.TABLE, BlockType.TABLE_CAPTION, BlockType.TABLE_NOTE)

                # Hanging indent or continuation syntax
                has_hanging_indent = line["bbox"].x0 >= current_lines[0]["bbox"].x0 + 8.0
                prev_ends_without_terminal = not prev["text"].rstrip().endswith((".", "!", "?", ":"))
                curr_starts_continuation = bool(line["text"].strip()) and (line["text"].strip()[0].islower() or line["text"].strip()[0] in ",);-")

                is_continuation = (
                    not is_new_list_marker
                    and not is_artifact
                    and not is_major_heading
                    and not is_table
                    and gap <= max(2.5 * median_gap, 10.0)
                    and (has_hanging_indent or prev_ends_without_terminal or curr_starts_continuation)
                )

                if is_continuation:
                    current_lines.append(line)
                    continue
                else:
                    flush_current()
                    current_lines = []
                    current_type = None
                    current_level = None

            # If currently accumulating a FIGURE_CAPTION
            if current_type == BlockType.FIGURE_CAPTION:
                prev = current_lines[-1]
                gap = line["bbox"].top - prev["bbox"].bottom
                prev_text = prev["text"].rstrip()
                curr_text = line["text"].lstrip()
                not_terminal = not prev_text.endswith((".", "!", "?", ":"))
                has_hanging = line["bbox"].x0 >= current_lines[0]["bbox"].x0 + 4.0
                starts_lower = bool(curr_text) and curr_text[0].islower()
                is_cap_continuation = (
                    b_type == BlockType.PARAGRAPH
                    and gap <= max(2.0 * median_gap, 8.0)
                    and not_terminal
                    and (has_hanging or starts_lower)
                )
                if is_cap_continuation:
                    current_lines.append(line)
                    continue
                else:
                    flush_current()
                    current_lines = []
                    current_type = None
                    current_level = None

            if b_type != BlockType.PARAGRAPH:
                flush_current()
                current_lines = [line]
                current_type = b_type
                current_level = h_level
                if b_type not in (BlockType.ORDERED_LIST_ITEM, BlockType.LIST_ITEM, BlockType.FIGURE_CAPTION):
                    flush_current()
                    current_lines = []
                    current_type = None
                    current_level = None
            else:
                if not current_lines:
                    current_lines = [line]
                    current_type = BlockType.PARAGRAPH
                    current_level = None
                else:
                    prev = current_lines[-1]
                    prev_text = prev["text"].rstrip()
                    curr_text = line["text"].lstrip()
                    gap = line["bbox"].top - prev["bbox"].bottom

                    # Decide whether to merge with previous line in paragraph
                    should_merge = True

                    # 1. Colon at end of line indicates introduction to list/quote
                    if prev_text.endswith(":"):
                        should_merge = False
                    # 2. Large vertical gap: paragraph spacing
                    elif gap > max(2.0 * median_gap, 7.0):
                        if prev_text.endswith((".", "!", "?")) or (
                            line["bbox"].x0 > normal_x0 + 15.0 and curr_text and curr_text[0].isupper()
                        ):
                            should_merge = False

                    if should_merge:
                        current_lines.append(line)
                    else:
                        flush_current()
                        current_lines = [line]
                        current_type = BlockType.PARAGRAPH
                        current_level = None

        flush_current()
        return blocks

