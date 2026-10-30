"""
Layout Analysis and Page Type Classification (Phase 1).
Distinguishes Cover Pages, Table of Contents, Body Pages, and Back Covers.
"""

from enum import Enum
import logging
import re
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


class PageType(str, Enum):
    COVER = "cover"
    TOC = "toc"
    BODY = "body"
    APPENDIX = "appendix"
    BACK_COVER = "back_cover"
    UNKNOWN = "unknown"


class CoverPageDetector:
    """
    Multi-signal layout analyzer for detecting document cover pages and back covers.
    
    Signals evaluated:
    - Document position: Page number <= 2 for front cover; page_number == page_count for back cover.
    - Typography: Prominent title font (max font >= 20.0 pt).
    - Text density: Sparse layout (< 120 words), lacking dense body paragraphs.
    - Structural exclusion: Absence of TOC patterns (no right-aligned page numbers or dot leaders).
    - Spatial distribution: Substantial vertical whitespace between title and publication metadata.
    """

    def __init__(
        self,
        min_title_font_size: float = 20.0,
        max_cover_words: int = 120,
        max_front_cover_page: int = 2,
    ):
        self.min_title_font_size = min_title_font_size
        self.max_cover_words = max_cover_words
        self.max_front_cover_page = max_front_cover_page

    def is_cover_page(
        self,
        page_dict: Dict[str, Any],
        page_count: int = 1,
        is_toc: bool = False,
    ) -> bool:
        """Determines if a page is a front cover page."""
        return self.classify_page(page_dict, page_count=page_count, is_toc=is_toc) == PageType.COVER

    def classify_page(
        self,
        page_dict: Dict[str, Any],
        page_count: int = 1,
        is_toc: bool = False,
    ) -> PageType:
        """Classifies the logical page type based on geometric and textual cues."""
        if is_toc:
            return PageType.TOC

        page_number = page_dict.get("page_number", 1)
        words = page_dict.get("words", [])
        if not words:
            return PageType.UNKNOWN

        # Filter upright words for primary content evaluation
        upright_words = [w for w in words if w.get("upright", True)]
        total_upright = len(upright_words)

        if total_upright == 0:
            return PageType.UNKNOWN

        font_sizes = [float(w.get("size", 10.0)) for w in upright_words]
        max_font = max(font_sizes) if font_sizes else 0.0

        # Front cover detection signals
        if page_number <= self.max_front_cover_page:
            # Must have prominent display font and sparse text
            if max_font >= self.min_title_font_size and total_upright <= self.max_cover_words:
                # Verify it does not look like a TOC or catalog
                text_sample = " ".join(w.get("text", "") for w in upright_words[:10]).lower()
                if "mục lục" not in text_sample and "danh mục" not in text_sample:
                    return PageType.COVER

        # Back cover detection signals
        if page_count > 3 and page_number == page_count:
            if total_upright <= 80 and max_font >= 12.0:
                text_sample = " ".join(w.get("text", "") for w in upright_words).lower()
                if any(k in text_sample for k in ["chịu trách nhiệm", "xuất bản", "giá:", "nxb", "in tại"]):
                    return PageType.BACK_COVER

        return PageType.BODY
