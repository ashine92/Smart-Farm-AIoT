"""
TOC-Aware Document Intelligence Module.
Handles Table of Contents detection, entry reconstruction, hierarchical grouping,
and target page resolution across single and multi-page PDF documents.
"""

from __future__ import annotations
import re
import unicodedata
from typing import Any, Dict, List, Optional, Set, Tuple

from app.rag.document_intelligence.models import (
    BoundingBox,
    BlockType,
    TextBlock,
    TOCEntry,
    TableOfContents,
)


class TOCDetector:
    """
    Detects Table of Contents regions in PDF pages using layout, text content,
    dot leader patterns, and page number alignment signals.
    """

    TOC_TITLE_PATTERNS = [
        re.compile(r"^\s*MỤC\s+LỤC\b", re.IGNORECASE),
        re.compile(r"^\s*TABLE\s+OF\s+CONTENTS\b", re.IGNORECASE),
        re.compile(r"^\s*CONTENTS\b", re.IGNORECASE),
        re.compile(r"^\s*NỘI\s+DUNG\s+TÀI\s+LIỆU\b", re.IGNORECASE),
    ]

    # Exclusions for catalog/list pages that are NOT the document TOC
    NON_DOCUMENT_TOC_TITLES = [
        re.compile(r"^\s*DANH\s+MỤC\s+CÁC\s+HÌNH\b", re.IGNORECASE),
        re.compile(r"^\s*DANH\s+MỤC\s+HÌNH\b", re.IGNORECASE),
        re.compile(r"^\s*DANH\s+MỤC\s+CÁC\s+BẢNG\b", re.IGNORECASE),
        re.compile(r"^\s*DANH\s+MỤC\s+BẢNG\b", re.IGNORECASE),
        re.compile(r"^\s*LIST\s+OF\s+FIGURES\b", re.IGNORECASE),
        re.compile(r"^\s*LIST\s+OF\s+TABLES\b", re.IGNORECASE),
        re.compile(r"^\s*DANH\s+MỤC\s+TỪ\s+VIẾT\s+TẮT\b", re.IGNORECASE),
    ]

    DOT_LEADER_PATTERN = re.compile(r"(?:\.{3,}|(?:\.\s*){3,}|…{2,}|_{4,})\s*([0-9]+|[ivxlcdm]+)\s*$", re.IGNORECASE)
    TOC_LINE_ENTRY_PATTERN = re.compile(
        r"(?:Chương\s+[IVXLCDM0-9]+|\b\d+(?:\.\d+)*\.?)\s+.+?(?:\.{2,}|(?:\.\s*){2,}|…+|\s{3,})\s*([0-9]+|[ivxlcdm]+)\s*$",
        re.IGNORECASE
    )

    def is_toc_title(self, text: str) -> bool:
        norm = self._normalize_ws(text)
        for excl in self.NON_DOCUMENT_TOC_TITLES:
            if excl.search(norm):
                return False
        return any(pat.search(norm) for pat in self.TOC_TITLE_PATTERNS)

    def is_catalog_title(self, text: str) -> bool:
        norm = self._normalize_ws(text)
        return any(pat.search(norm) for pat in self.NON_DOCUMENT_TOC_TITLES)

    def _get_page_lines(self, page: Dict[str, Any]) -> List[Dict[str, Any]]:
        lines = page.get("lines")
        if lines:
            return lines
        words = page.get("words", [])
        if not words:
            return []
        y_tol = 3.0
        sorted_words = sorted(words, key=lambda w: (round(float(w["top"]) / y_tol), float(w["x0"])))
        grouped_lines = []
        current = [sorted_words[0]]
        for w in sorted_words[1:]:
            if abs(float(w["top"]) - float(current[-1]["top"])) <= y_tol:
                current.append(w)
            else:
                grouped_lines.append(self._make_line_dict(current, page.get("page_number", 1)))
                current = [w]
        if current:
            grouped_lines.append(self._make_line_dict(current, page.get("page_number", 1)))
        return grouped_lines

    def _make_line_dict(self, words: List[Dict[str, Any]], page_num: int) -> Dict[str, Any]:
        ws = sorted(words, key=lambda w: float(w["x0"]))
        text = " ".join(w.get("text", "") for w in ws).strip()
        spans = [
            {
                "page": page_num,
                "bbox": [float(w["x0"]), float(w["top"]), float(w["x1"]), float(w["bottom"])],
                "text": w.get("text", "")
            }
            for w in ws
        ]
        return {"text": text, "spans": spans, "page_number": page_num}

    CATALOG_ENTRY_PATTERN = re.compile(r"^\s*(?:Hình|Bảng|Figure|Table)\s+\d+", re.IGNORECASE)

    def analyze_page_density(self, lines: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Calculates dot leaders and TOC numbering density on a single page."""
        total_lines = len(lines)
        if total_lines == 0:
            return {
                "dot_leader_count": 0,
                "toc_entry_count": 0,
                "catalog_entry_count": 0,
                "ratio": 0.0,
                "has_toc_title": False,
                "has_catalog_title": False,
                "is_catalog_page": False,
                "total_lines": 0,
            }

        has_title = False
        has_catalog_title = False
        dot_leader_count = 0
        toc_entry_count = 0
        catalog_entry_count = 0

        for line in lines:
            t = self._normalize_ws(line.get("text", ""))
            if self.is_toc_title(t):
                has_title = True
            if self.is_catalog_title(t):
                has_catalog_title = True
            if self.CATALOG_ENTRY_PATTERN.search(t):
                catalog_entry_count += 1
            if self.DOT_LEADER_PATTERN.search(t):
                dot_leader_count += 1
            if self.TOC_LINE_ENTRY_PATTERN.search(t):
                toc_entry_count += 1

        is_catalog_page = has_catalog_title or (catalog_entry_count >= 2 and catalog_entry_count >= toc_entry_count)
        ratio = (dot_leader_count + toc_entry_count) / max(1, total_lines)
        return {
            "dot_leader_count": dot_leader_count,
            "toc_entry_count": toc_entry_count,
            "catalog_entry_count": catalog_entry_count,
            "ratio": ratio,
            "has_toc_title": has_title,
            "has_catalog_title": has_catalog_title,
            "is_catalog_page": is_catalog_page,
            "total_lines": total_lines,
        }

    def detect_toc_pages(self, pages_data: List[Dict[str, Any]]) -> Set[int]:
        """
        Scans document pages and returns 1-indexed page numbers identified as TOC.
        Supports single-page and multi-page continuation while stopping at catalogs or body text.
        """
        toc_pages: Set[int] = set()
        in_toc_sequence = False

        for page in pages_data:
            p_num = page.get("page_number", 1)
            lines = self._get_page_lines(page)
            stats = self.analyze_page_density(lines)

            # Check if this page is a catalog page (Figures/Tables)
            if stats["is_catalog_page"] or stats["has_catalog_title"]:
                in_toc_sequence = False
                continue

            # Case 1: Explicit TOC Title on the page
            if stats["has_toc_title"]:
                # High confidence start of TOC
                toc_pages.add(p_num)
                in_toc_sequence = True
                continue

            # Case 2: Multi-page continuation
            if in_toc_sequence:
                # Page immediately following a TOC page
                if (stats["dot_leader_count"] >= 3 or stats["toc_entry_count"] >= 3) and stats["ratio"] >= 0.15:
                    toc_pages.add(p_num)
                    continue
                else:
                    # Sequence broken
                    in_toc_sequence = False

            # Case 3: TOC without explicit title, but overwhelming dot-leader density
            if not in_toc_sequence:
                if stats["dot_leader_count"] >= 5 and stats["ratio"] >= 0.35:
                    toc_pages.add(p_num)
                    in_toc_sequence = True
                    continue

        return toc_pages

    @staticmethod
    def _normalize_ws(s: str) -> str:
        return " ".join((s or "").split()).strip()


class TOCEntryReconstructor:
    """
    Parses physical text lines from TOC pages into structured TOCEntry candidates.
    Handles multi-line entry merging, single-line multi-entry splitting, dot-leader
    stripping, and target printed page extraction.
    """

    # Multi-entry pattern on a single line: "LỜI GIỚI THIỆU....7 CĂN CỨ....8"
    MULTI_ENTRY_PATTERN = re.compile(
        r"(?:^|(?<=\d)\s+)(.+?)(?:\.{3,}|(?:\.\s*){3,}|…{2,}|_{4,})\s*([0-9]+|[ivxlcdm]+)",
        re.IGNORECASE
    )

    # Standard end-of-line page number with dot leaders
    DOT_LEADER_END_PATTERN = re.compile(
        r"^(.*?)(?:\.{3,}|(?:\.\s*){3,}|…{2,}|_{4,})\s*([0-9]+|[ivxlcdm]+)\s*$",
        re.IGNORECASE
    )

    # Numbering patterns
    CHAPTER_NUM_PATTERN = re.compile(r"^(Chương\s+[IVXLCDM0-9]+|[Cc]hapter\s+[0-9]+)\s*[:.]?\s*(.*)$", re.IGNORECASE)
    SECTION_NUM_PATTERN = re.compile(r"^(\d+(?:\.\d+)*\.?)\s+(.*)$")
    APPENDIX_NUM_PATTERN = re.compile(r"^(Phụ\s+lục\s+[0-9IVXLCDM]+|[Aa]ppendix\s+[A-Za-z0-9]+)\s*[:.]?\s*(.*)$", re.IGNORECASE)

    def reconstruct_entries(
        self,
        toc_pages_data: List[Dict[str, Any]],
        detector: Optional[TOCDetector] = None
    ) -> List[TOCEntry]:
        """
        Takes raw lines from detected TOC pages and produces ordered TOCEntry objects.
        """
        if not detector:
            detector = TOCDetector()

        raw_entries: List[Dict[str, Any]] = []

        for page in toc_pages_data:
            p_num = page.get("page_number", 1)
            lines = detector._get_page_lines(page)

            pending_prefix: Optional[Dict[str, Any]] = None

            for line in lines:
                text = line.get("text", "").strip()
                if not text:
                    continue

                # Skip standalone TOC Title on the page
                if detector.is_toc_title(text):
                    continue

                # Skip running headers and footers in marginal zones of the TOC page
                spans = line.get("spans", [])
                page_h = float(page.get("height", 842.0))
                is_marginal = False
                if spans:
                    top_y = min((s["bbox"][1] for s in spans), default=0.0)
                    bottom_y = max((s["bbox"][3] for s in spans), default=0.0)
                    is_marginal = (top_y <= 60.0) or (bottom_y >= page_h - 60.0) or (top_y >= page_h - 60.0)

                is_running_artifact = (
                    bool(re.search(r"\bSỔ\s+TAY\s+HƯỚNG\s+DẪN\s+KỸ\s+THUẬT\b", text, re.IGNORECASE))
                    or bool(re.match(r"^\s*\d+\s*$", text))
                    or (is_marginal and not detector.DOT_LEADER_PATTERN.search(text) and not detector.TOC_LINE_ENTRY_PATTERN.search(text))
                )
                if is_running_artifact:
                    continue

                # Check if multiple entries exist on a single line
                multi_matches = list(self.MULTI_ENTRY_PATTERN.finditer(text))
                if len(multi_matches) > 1:
                    # Flush pending prefix if exists
                    if pending_prefix:
                        self._process_single_segment(
                            pending_prefix["text"],
                            p_num,
                            pending_prefix.get("spans", []),
                            raw_entries
                        )
                        pending_prefix = None

                    for match in multi_matches:
                        t_seg = match.group(1).strip()
                        p_seg = match.group(2).strip()
                        raw_entries.append({
                            "title_raw": t_seg,
                            "page_str": p_seg,
                            "source_page": p_num,
                            "spans": line.get("spans", []),
                            "raw_line": match.group(0).strip(),
                        })
                    continue

                # Check for single line entry ending with dot leaders + page
                dot_match = self.DOT_LEADER_END_PATTERN.match(text)
                if dot_match:
                    title_part = dot_match.group(1).strip()
                    page_part = dot_match.group(2).strip()

                    if pending_prefix:
                        # Combine multi-line wrapped prefix with this line
                        full_title = f"{pending_prefix['text']} {title_part}".strip()
                        merged_spans = pending_prefix.get("spans", []) + line.get("spans", [])
                        raw_entries.append({
                            "title_raw": full_title,
                            "page_str": page_part,
                            "source_page": p_num,
                            "spans": merged_spans,
                            "raw_line": f"{pending_prefix['text']} {text}",
                        })
                        pending_prefix = None
                    else:
                        raw_entries.append({
                            "title_raw": title_part,
                            "page_str": page_part,
                            "source_page": p_num,
                            "spans": line.get("spans", []),
                            "raw_line": text,
                        })
                    continue

                # Check if this line is an entry prefix (e.g. Chapter title or long section without page number yet)
                is_chapter_start = bool(self.CHAPTER_NUM_PATTERN.match(text))
                is_section_start = bool(self.SECTION_NUM_PATTERN.match(text))
                is_appendix_start = bool(self.APPENDIX_NUM_PATTERN.match(text))

                if is_chapter_start or is_section_start or is_appendix_start:
                    if pending_prefix:
                        # Flush previous un-paged line as an entry without page
                        raw_entries.append({
                            "title_raw": pending_prefix["text"],
                            "page_str": None,
                            "source_page": p_num,
                            "spans": pending_prefix.get("spans", []),
                            "raw_line": pending_prefix["text"],
                        })
                    pending_prefix = {
                        "text": text,
                        "spans": line.get("spans", []),
                    }
                    continue

                # Line doesn't have dot leader and doesn't start with chapter/section:
                # Might be continuation of previous pending prefix
                if pending_prefix:
                    pending_prefix["text"] = f"{pending_prefix['text']} {text}".strip()
                    pending_prefix["spans"] = pending_prefix.get("spans", []) + line.get("spans", [])
                else:
                    # Standalone line without dot leaders or known numbering:
                    # If it ends with a space and number (e.g. "Lời mở đầu 5")
                    trailing_num_match = re.match(r"^(.*?)\s+([0-9]+|[ivxlcdm]+)$", text, re.IGNORECASE)
                    if trailing_num_match and len(trailing_num_match.group(1).strip()) > 3:
                        raw_entries.append({
                            "title_raw": trailing_num_match.group(1).strip(),
                            "page_str": trailing_num_match.group(2).strip(),
                            "source_page": p_num,
                            "spans": line.get("spans", []),
                            "raw_line": text,
                        })
                    else:
                        # Unnumbered text line or minor note
                        pending_prefix = {
                            "text": text,
                            "spans": line.get("spans", []),
                        }

            # Flush any leftover prefix on page end
            if pending_prefix:
                raw_entries.append({
                    "title_raw": pending_prefix["text"],
                    "page_str": None,
                    "source_page": p_num,
                    "spans": pending_prefix.get("spans", []),
                    "raw_line": pending_prefix["text"],
                })

        # Convert raw_entries into TOCEntry list
        return self._build_entries_from_raw(raw_entries)

    def _process_single_segment(
        self,
        text: str,
        page_num: int,
        spans: List[Dict[str, Any]],
        out_list: List[Dict[str, Any]]
    ) -> None:
        dot_match = self.DOT_LEADER_END_PATTERN.match(text)
        if dot_match:
            out_list.append({
                "title_raw": dot_match.group(1).strip(),
                "page_str": dot_match.group(2).strip(),
                "source_page": page_num,
                "spans": spans,
                "raw_line": text,
            })
        else:
            out_list.append({
                "title_raw": text.strip(),
                "page_str": None,
                "source_page": page_num,
                "spans": spans,
                "raw_line": text,
            })

    def _build_entries_from_raw(self, raw_entries: List[Dict[str, Any]]) -> List[TOCEntry]:
        entries: List[TOCEntry] = []

        for idx, item in enumerate(raw_entries, start=1):
            title_raw = item["title_raw"]
            page_str = item.get("page_str")
            source_page = item.get("source_page", 1)
            spans = item.get("spans", [])
            raw_line = item.get("raw_line", title_raw)

            # Parse target printed page number
            target_printed: Optional[int] = None
            if page_str:
                try:
                    target_printed = int(page_str)
                except ValueError:
                    # Roman numeral or text
                    target_printed = None

            # Extract number & normalized title
            number, norm_title = self._extract_number_and_title(title_raw)

            entry = TOCEntry(
                entry_id=f"toc_{idx:03d}",
                number=number,
                title=norm_title,
                level=1,  # HierarchyBuilder will assign actual level
                parent_id=None,
                order=idx,
                source_pdf_page=source_page,
                target_printed_page=target_printed,
                target_pdf_page=None,
                target_section_id=None,
                source_spans=spans,
                resolution_status="unresolved",
                raw_text=raw_line,
            )
            entries.append(entry)

        return entries

    def _extract_number_and_title(self, text: str) -> Tuple[Optional[str], str]:
        """Separates section/chapter number from title text."""
        cleaned = re.sub(r"[\s\.]+$", "", text).strip()

        # Chapter match: "Chương II: CÁC BỘ TIÊU CHUẨN..."
        ch_m = self.CHAPTER_NUM_PATTERN.match(cleaned)
        if ch_m:
            ch_num = ch_m.group(1).strip()
            rest = ch_m.group(2).strip()
            # If rest has leading colon/dot
            rest = re.sub(r"^[:.]\s*", "", rest)
            full_title = f"{ch_num}: {rest}" if rest else ch_num
            # Number part only e.g. "II" or "Chương II"
            num_clean = re.sub(r"^(Chương|Chapter)\s+", "", ch_num, flags=re.IGNORECASE).strip()
            return num_clean, full_title

        # Section match: "2.4.1. Các yêu cầu cụ thể..."
        sec_m = self.SECTION_NUM_PATTERN.match(cleaned)
        if sec_m:
            sec_num = sec_m.group(1).rstrip(".").strip()
            rest = sec_m.group(2).strip()
            return sec_num, rest

        # Appendix match: "Phụ lục 1: ..."
        app_m = self.APPENDIX_NUM_PATTERN.match(cleaned)
        if app_m:
            app_num = app_m.group(1).strip()
            rest = app_m.group(2).strip()
            rest = re.sub(r"^[:.]\s*", "", rest)
            full_title = f"{app_num}: {rest}" if rest else app_num
            num_clean = re.sub(r"^(Phụ\s+lục|Appendix)\s+", "", app_num, flags=re.IGNORECASE).strip()
            return num_clean, full_title

        # Unnumbered
        return None, cleaned


class TOCHierarchyBuilder:
    """
    Builds tree hierarchy (parent_id, level) for a linear list of TOCEntry items.
    Handles chapters (level 1), sections (level 2), subsections (level 3+),
    and unnumbered elements (e.g. 'Lời mở đầu', 'Tài liệu tham khảo').
    """

    MAJOR_UNNUMBERED_PATTERNS = [
        re.compile(r"^\s*LỜI\s+(GIỚI\s+THIỆU|MỞ\s+ĐẦU|NÓI\s+ĐẦU)\b", re.IGNORECASE),
        re.compile(r"^\s*TÀI\s+LIỆU\s+THAM\s+KHẢO\b", re.IGNORECASE),
        re.compile(r"^\s*PHỤ\s+LỤC\b", re.IGNORECASE),
        re.compile(r"^\s*KẾT\s+LUẬN\b", re.IGNORECASE),
        re.compile(r"^\s*CĂN\s+CỨ\b", re.IGNORECASE),
        re.compile(r"^\s*THUẬT\s+NGỮ\b", re.IGNORECASE),
    ]

    def build_hierarchy(self, entries: List[TOCEntry]) -> List[TOCEntry]:
        if not entries:
            return []

        # Check if the document has chapter-level divisions ("Chương ...")
        has_chapters = any(
            re.search(r"\bChương\b", e.title, re.IGNORECASE) or (e.number and re.match(r"^[IVXLCDM]+$", e.number))
            for e in entries
        )

        # Level stack: stores (level, entry_id)
        stack: List[Tuple[int, str]] = []

        for entry in entries:
            level = self._compute_level(entry, has_chapters)
            entry.level = level

            # Pop from stack until top of stack has level < current level
            while stack and stack[-1][0] >= level:
                stack.pop()

            if stack:
                entry.parent_id = stack[-1][1]
            else:
                entry.parent_id = None

            stack.append((level, entry.entry_id))

        return entries

    def _compute_level(self, entry: TOCEntry, has_chapters: bool) -> int:
        title = entry.title
        num = entry.number

        # Check major unnumbered headings (always level 1)
        for pat in self.MAJOR_UNNUMBERED_PATTERNS:
            if pat.search(title):
                return 1

        # Check Chapter or Roman numeral
        if re.search(r"^\s*Chương\s+[IVXLCDM0-9]+", title, re.IGNORECASE):
            return 1

        if num:
            # Roman numerals (I, II, III, IV...)
            if re.match(r"^[IVXLCDM]+$", num, re.IGNORECASE):
                return 1

            # Numeric dotted strings like "2.1", "2.4.1", "2.4.2.1"
            parts = [p for p in num.split(".") if p.strip()]
            if parts:
                count = len(parts)
                if has_chapters:
                    # In a chaptered document:
                    # "2.1" -> 2 parts -> level 2
                    # "2.4.1" -> 3 parts -> level 3
                    # "2.4.2.1" -> 4 parts -> level 4
                    # "1" or "2" alone without chapter -> level 2 under current chapter
                    return max(2, count + 1 if count == 1 and not re.match(r"^[IVXLCDM]+$", parts[0]) else count)
                else:
                    # Non-chaptered document:
                    # "1" -> 1 part -> level 1
                    # "1.1" -> 2 parts -> level 2
                    # "1.1.1" -> 3 parts -> level 3
                    return count

        # Fallback level
        return 1


class TOCPageResolver:
    """
    Resolves TOC printed page numbers against actual physical PDF pages
    by inspecting body headings, detecting dominant page offset, and
    handling Roman numeral prefixes / cover pages.
    """

    def resolve_pages(
        self,
        toc_entries: List[TOCEntry],
        body_headings: List[Dict[str, Any]]
    ) -> List[TOCEntry]:
        """
        body_headings is a list of dicts:
        [
            {"text": "...", "number": "...", "page_number": 16, "block_id": "blk_..."},
            ...
        ]
        """
        if not toc_entries or not body_headings:
            return toc_entries

        # Step 1: Find candidate matches to calculate the dominant offset (target_pdf_page - target_printed_page)
        offset_votes: Dict[int, int] = {}
        candidate_matches: Dict[str, Dict[str, Any]] = {}

        for entry in toc_entries:
            if entry.target_printed_page is None:
                continue

            best_match = self._find_matching_heading(entry, body_headings)
            if best_match:
                candidate_matches[entry.entry_id] = best_match
                offset = best_match["page_number"] - entry.target_printed_page
                offset_votes[offset] = offset_votes.get(offset, 0) + 1

        dominant_offset: Optional[int] = None
        if offset_votes:
            dominant_offset = max(offset_votes.items(), key=lambda x: x[1])[0]

        # Step 2: Apply resolution with offset validation
        for entry in toc_entries:
            if entry.target_printed_page is None:
                entry.resolution_status = "unresolved"
                continue

            match = candidate_matches.get(entry.entry_id)
            if match:
                offset = match["page_number"] - entry.target_printed_page
                if dominant_offset is not None and offset == dominant_offset:
                    entry.target_pdf_page = match["page_number"]
                    entry.target_section_id = match.get("block_id")
                    entry.resolution_status = "resolved"
                    continue
                elif dominant_offset is None or offset_votes.get(offset, 0) >= 2:
                    entry.target_pdf_page = match["page_number"]
                    entry.target_section_id = match.get("block_id")
                    entry.resolution_status = "resolved"
                    continue
                else:
                    entry.resolution_status = "ambiguous"
                    continue

            # If no direct heading match, but dominant offset exists and a heading exists on projected page
            if dominant_offset is not None:
                projected_page = entry.target_printed_page + dominant_offset
                nearby_matches = [
                    h for h in body_headings
                    if h["page_number"] == projected_page and self._title_similarity(entry.title, h["text"]) > 0.6
                ]
                if len(nearby_matches) == 1:
                    m = nearby_matches[0]
                    entry.target_pdf_page = m["page_number"]
                    entry.target_section_id = m.get("block_id")
                    entry.resolution_status = "resolved"
                    continue

            # Unresolved
            entry.resolution_status = "unresolved"

        return toc_entries

    def _find_matching_heading(
        self,
        entry: TOCEntry,
        body_headings: List[Dict[str, Any]]
    ) -> Optional[Dict[str, Any]]:
        """Matches a TOC entry against body headings by chapter/section number and title similarity."""
        entry_title_norm = self._normalize_title(entry.title)
        entry_num = entry.number.strip() if entry.number else None

        candidates = []

        # Case A: Chapter match (e.g. "Chương II" -> check \bChương\s+II\b)
        ch_m = re.search(r"\bChương\s+([IVXLCDM0-9]+)\b", entry.title, re.IGNORECASE)
        if ch_m:
            ch_val = ch_m.group(1).upper()
            ch_pattern = re.compile(rf"\bChương\s+{re.escape(ch_val)}\b", re.IGNORECASE)
            for h in body_headings:
                if ch_pattern.search(h.get("text", "")):
                    candidates.append(h)
            if len(candidates) == 1:
                return candidates[0]
            elif len(candidates) > 1:
                # Disambiguate by title similarity
                return max(candidates, key=lambda c: self._title_similarity(entry_title_norm, self._normalize_title(c.get("text", ""))))

        # Case B: Dotted section number match (e.g. "2.4.1")
        if entry_num and re.match(r"^\d+(?:\.\d+)+$", entry_num):
            num_pattern = re.compile(rf"^\s*{re.escape(entry_num)}\b")
            for h in body_headings:
                h_text = h.get("text", "").strip()
                if num_pattern.match(h_text):
                    candidates.append(h)
            if len(candidates) == 1:
                return candidates[0]
            elif len(candidates) > 1:
                return max(candidates, key=lambda c: self._title_similarity(entry_title_norm, self._normalize_title(c.get("text", ""))))

        # Case C: Title similarity matching
        for h in body_headings:
            sim = self._title_similarity(entry_title_norm, self._normalize_title(h.get("text", "")))
            if sim >= 0.8:
                candidates.append((sim, h))

        if candidates:
            candidates.sort(key=lambda x: x[0], reverse=True)
            return candidates[0][1]

        return None

    @staticmethod
    def _normalize_title(text: str) -> str:
        s = unicodedata.normalize("NFC", text or "").lower()
        s = re.sub(r"[\.:\-_,\(\)\[\]]", " ", s)
        return " ".join(s.split()).strip()

    @staticmethod
    def _title_similarity(s1: str, s2: str) -> float:
        if not s1 or not s2:
            return 0.0
        words1 = set(s1.split())
        words2 = set(s2.split())
        if not words1 or not words2:
            return 0.0
        intersection = len(words1.intersection(words2))
        union = len(words1.union(words2))
        return intersection / union if union > 0 else 0.0


class TOCPipeline:
    """
    High-level orchestrator that coordinates TOC detection, entry reconstruction,
    hierarchy building, and target page resolution.
    """

    def __init__(self):
        self.detector = TOCDetector()
        self.reconstructor = TOCEntryReconstructor()
        self.hierarchy_builder = TOCHierarchyBuilder()
        self.resolver = TOCPageResolver()

    def process(
        self,
        document_id: str,
        pages_data: List[Dict[str, Any]],
        body_headings: Optional[List[Dict[str, Any]]] = None
    ) -> Optional[TableOfContents]:
        """
        Runs the full TOC pipeline on document pages.
        Returns TableOfContents if a TOC region is detected and parsed, else None.
        """
        # Step 1: Detect TOC pages
        toc_page_numbers = self.detector.detect_toc_pages(pages_data)
        if not toc_page_numbers:
            return None

        # Filter pages data for detected TOC pages
        toc_pages_data = [p for p in pages_data if p.get("page_number") in toc_page_numbers]
        toc_pages_data.sort(key=lambda p: p.get("page_number", 0))

        # Step 2: Reconstruct entries
        entries = self.reconstructor.reconstruct_entries(toc_pages_data, detector=self.detector)
        if not entries:
            return None

        # Step 3: Build hierarchy
        entries = self.hierarchy_builder.build_hierarchy(entries)

        # Step 4: Page Resolution if body headings provided
        if body_headings:
            entries = self.resolver.resolve_pages(entries, body_headings)

        # Step 5: Build final TableOfContents container
        sorted_pages = sorted(list(toc_page_numbers))
        resolved_count = sum(1 for e in entries if e.resolution_status == "resolved")

        toc = TableOfContents(
            toc_id=f"toc_{document_id}",
            document_id=document_id,
            title="Mục lục",
            source_pages=sorted_pages,
            entries=entries,
            toc_version="1.0",
            diagnostics={
                "detected_pages": sorted_pages,
                "total_entries": len(entries),
                "resolved_entries": resolved_count,
                "resolution_rate": round(resolved_count / max(1, len(entries)), 2),
            }
        )

        return toc
