"""
PDFPlumber Extraction Adapter (Phase 1).
Extracts text words, characters, geometry, and table structures with precise bounding boxes.
"""

import logging
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple, Union
import uuid


import pdfplumber
from pdfplumber.page import Page

from .models import (
    BoundingBox,
    TableCell,
    TableFragment,
    TextBlock,
    BlockType,
    DataType,
    RowType,
)
from .numeric_parser import NumericParser

logger = logging.getLogger(__name__)


class PDFValidationError(Exception):
    """Raised when PDF file is invalid, corrupt, or exceeds safety thresholds."""
    pass


class PDFPlumberExtractor:
    """
    Primary extractor for PDFs with text layers.
    Extracts words, lines, tables, and bounding boxes without executing embedded scripts.
    """

    MAX_FILE_SIZE_BYTES = int(os.getenv("PDF_MAX_FILE_SIZE_BYTES", str(500 * 1024 * 1024)))  # 500 MB safety cap
    MAX_PAGE_COUNT = int(os.getenv("PDF_MAX_PAGE_COUNT", "1500"))                     # Safety limit against denial-of-service

    def __init__(
        self,
        table_strategy: str = "lines",
        min_words_for_text_layer: int = 5,
    ):
        self.table_strategy = table_strategy
        self.min_words_for_text_layer = min_words_for_text_layer

    def validate_pdf(self, file_path: Path) -> Dict[str, Any]:
        """
        Validates file existence, magic bytes, size limit, and opening capability.
        """
        if not file_path.exists():
            raise PDFValidationError(f"Tập tin PDF không tồn tại: {file_path}")

        file_size = file_path.stat().st_size
        if file_size == 0:
            raise PDFValidationError(f"Tập tin PDF rỗng (0 bytes): {file_path}")
        if file_size > self.MAX_FILE_SIZE_BYTES:
            raise PDFValidationError(f"Dung lượng PDF vượt quá giới hạn ({file_size} > {self.MAX_FILE_SIZE_BYTES}): {file_path}")

        # Magic bytes verification
        with open(file_path, "rb") as f:
            header = f.read(5)
            if not header.startswith(b"%PDF-"):
                raise PDFValidationError(f"Tập tin không phải định dạng PDF hợp lệ (magic header mismatch): {file_path}")

        try:
            with pdfplumber.open(file_path) as pdf:
                page_count = len(pdf.pages)
                if page_count == 0:
                    raise PDFValidationError(f"Tài liệu PDF không chứa trang nào: {file_path}")
                if page_count > self.MAX_PAGE_COUNT:
                    raise PDFValidationError(f"Số trang PDF vượt quá giới hạn ({page_count} > {self.MAX_PAGE_COUNT}): {file_path}")

                return {
                    "valid": True,
                    "page_count": page_count,
                    "file_size": file_size,
                    "metadata": pdf.metadata or {}
                }
        except Exception as e:
            if isinstance(e, PDFValidationError):
                raise
            raise PDFValidationError(f"Lỗi giải mã/mở PDF: {str(e)}") from e

    def extract_document(
        self,
        file_path: Path,
        document_id: Optional[str] = None,
    ) -> Tuple[List[Dict[str, Any]], List[TableFragment], Dict[str, Any]]:
        """
        Processes all pages in PDF.
        Returns:
            - page_data_list: per-page words, text, dimensions, and text-layer diagnostics.
            - table_fragments: all raw TableFragment objects detected across all pages.
            - extraction_metadata: summary diagnostics.
        """
        validation = self.validate_pdf(file_path)
        doc_id = document_id or f"doc_{uuid.uuid4().hex[:12]}"

        page_data_list = []
        table_fragments = []
        pages_without_text = []

        with pdfplumber.open(file_path) as pdf:
            for page_idx, page in enumerate(pdf.pages, start=1):
                page_w = float(page.width)
                page_h = float(page.height)

                # 1. Extract words with bounding boxes and font metadata
                words = page.extract_words(
                    x_tolerance=3,
                    y_tolerance=3,
                    keep_blank_chars=False,
                    use_text_flow=True,
                    extra_attrs=["fontname", "size", "upright"]
                )


                has_text = len(words) >= self.min_words_for_text_layer
                if not has_text:
                    pages_without_text.append(page_idx)

                # 2. Extract tables on this page
                page_fragments = self._extract_page_tables(page, page_idx, doc_id)
                table_fragments.extend(page_fragments)

                page_data_list.append({
                    "page_number": page_idx,
                    "width": page_w,
                    "height": page_h,
                    "words": words,
                    "has_text_layer": has_text,
                    "table_count": len(page_fragments),
                })

        summary = {
            "document_id": doc_id,
            "page_count": validation["page_count"],
            "total_tables_detected": len(table_fragments),
            "pages_without_text_layer": pages_without_text,
            "is_scanned_pdf": len(pages_without_text) == validation["page_count"]
        }

        if summary["is_scanned_pdf"]:
            logger.warning(
                "Tài liệu PDF '%s' không chứa text layer (scanned). Cần OCR nếu muốn trích xuất đầy đủ.",
                file_path.name
            )

        return page_data_list, table_fragments, summary

    @staticmethod
    def _clean_header_text(text: str) -> str:
        """Cleans multi-line headers, whitespace, and agricultural chemical formulas."""
        clean = " ".join((text or "").split())
        # Normalize chemical formulas (e.g. P2O5, K2O, K2SO4, CaC2)
        clean = re.sub(r"\(?\s*P\s*O\s*\)?\s*2\s*5", "(P₂O₅)", clean, flags=re.IGNORECASE)
        clean = re.sub(r"P\s*2\s*O\s*5", "P₂O₅", clean, flags=re.IGNORECASE)
        clean = re.sub(r"K\s*O\s*2", "K₂O", clean, flags=re.IGNORECASE)
        clean = re.sub(r"K\s*2\s*O", "K₂O", clean, flags=re.IGNORECASE)
        clean = re.sub(r"K\s*SO\s*2\s*4", "K₂SO₄", clean, flags=re.IGNORECASE)
        clean = re.sub(r"K\s*2\s*SO\s*4", "K₂SO₄", clean, flags=re.IGNORECASE)
        clean = re.sub(r"CaC\s*2", "CaC₂", clean, flags=re.IGNORECASE)
        return clean

    @staticmethod
    def _filter_page_for_tables(page: Page) -> Page:
        """
        Filters page vector objects before table detection to avoid treating
        shaded paragraph background rectangles as table border lines.
        Retains native lines, curves, stroked rects, and thin line-like rects (w <= 3.0 or h <= 3.0).
        """
        try:
            return page.filter(
                lambda obj: obj.get("object_type") != "rect"
                or (
                    obj.get("width", 0.0) <= 3.0
                    or obj.get("height", 0.0) <= 3.0
                    or obj.get("stroke") is True
                )
            )
        except Exception:
            return page

    @staticmethod
    def _validate_table_candidate(
        clean_matrix: List[List[str]],
        t_bbox: BoundingBox,
        page_number: int,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """
        Validates table candidate against false-positive indicators:
        1. Dimension constraints (min 2 rows, min 2 columns)
        2. Column occupancy distribution (prevent single-column text with phantom empty cols)
        3. Narrative text / section heading detection in headers and cells
        4. Overall empty cell ratio
        """
        num_rows = len(clean_matrix)
        num_cols = len(clean_matrix[0]) if clean_matrix else 0

        if num_rows < 2 or num_cols < 2:
            return False, "Insufficient dimensions: less than 2 rows or 2 columns", {}

        # 1. Section Heading false positive check in row 0
        header_row = clean_matrix[0]
        first_cell = header_row[0].strip()
        remaining_header_cells = [c.strip() for c in header_row[1:]]

        # Check if first cell matches document section heading pattern
        is_heading_pattern = bool(
            re.match(r"^\s*(?:\d+(?:\.\d+)*|[A-ZIVXLCDM]+\.|\bCHƯƠNG\b|[a-z]\))\s+[A-ZÀ-Ỹa-zà-ỹ]", first_cell)
        )
        if is_heading_pattern and not any(remaining_header_cells):
            return False, f"First cell is section heading '{first_cell[:40]}' with empty subsequent header columns", {
                "signal": "section_heading_in_header"
            }

        # 2. Column occupancy across data rows (rows 1..N-1)
        data_rows = clean_matrix[1:]
        col_populated_counts = [
            sum(1 for r in data_rows if len(r) > c_i and bool(r[c_i].strip()))
            for c_i in range(num_cols)
        ]

        meaningful_cols = sum(1 for cnt in col_populated_counts if cnt > 0)
        empty_cols = sum(1 for cnt in col_populated_counts if cnt == 0)

        # Require at least 2 columns with actual data in the body
        if meaningful_cols < 2:
            return False, f"Only {meaningful_cols} column with data in body; {empty_cols} columns are completely blank", {
                "meaningful_cols": meaningful_cols,
                "empty_cols": empty_cols,
            }

        # If >= 3 columns and >= 50% are completely empty
        if num_cols >= 3 and (empty_cols / num_cols) >= 0.5:
            return False, f"High empty column ratio: {empty_cols}/{num_cols} columns have 0 data cells", {
                "empty_col_ratio": empty_cols / num_cols
            }

        # Overall empty data cell ratio
        total_data_cells = len(data_rows) * num_cols
        total_empty_cells = sum(
            1 for r in data_rows for c_i in range(num_cols) if c_i >= len(r) or not r[c_i].strip()
        )
        empty_ratio = total_empty_cells / total_data_cells if total_data_cells > 0 else 1.0

        if num_cols >= 3 and empty_ratio >= 0.70:
            return False, f"Overall empty cell ratio ({empty_ratio:.1%}) exceeds 70% threshold", {
                "empty_ratio": empty_ratio
            }

        # 3. Narrative bullet list check in Column 0
        bullet_rows_in_col0 = sum(
            1 for r in data_rows if len(r) > 0 and r[0].strip().startswith(("-", "+", "*", "•", "–"))
        )
        if bullet_rows_in_col0 >= 2 and col_populated_counts[0] > 0:
            other_col_max_populated = max(col_populated_counts[1:]) if len(col_populated_counts) > 1 else 0
            if other_col_max_populated <= 2 and col_populated_counts[0] >= 4:
                return False, f"Column 0 contains narrative bullet list items ({bullet_rows_in_col0} items)", {
                    "signal": "narrative_bullet_list"
                }

        # 4. Long narrative sentence check in Column 0
        populated_col0_lens = [len(r[0].strip()) for r in data_rows if len(r) > 0 and r[0].strip()]
        avg_col0_len = sum(populated_col0_lens) / len(populated_col0_lens) if populated_col0_lens else 0
        if avg_col0_len > 55 and meaningful_cols < 3 and empty_cols >= 1:
            return False, f"Column 0 has average length of {avg_col0_len:.1f} chars (narrative prose)", {
                "avg_col0_len": avg_col0_len
            }

        return True, "Valid table candidate", {
            "meaningful_cols": meaningful_cols,
            "num_cols": num_cols,
            "num_rows": num_rows,
            "empty_ratio": empty_ratio,
        }

    @classmethod
    def _detect_and_merge_multilevel_headers(
        cls,
        matrix: List[List[str]]
    ) -> Tuple[List[str], List[List[str]]]:
        """
        Detects if matrix[0] and matrix[1] represent a multi-level / merged header hierarchy.
        E.g.:
        row 0: ['Năm bón', 'Giống dứa', 'Lượng phân nguyên chất', '', '', 'Quy ra phân thương phẩm', '', '']
        row 1: ['', '', 'N', 'P O 2 5', 'K O 2', 'Urê', 'Lân supe...', 'K SO 2 4']
        Returns: (merged_headers, remaining_data_rows)
        """
        if len(matrix) < 3:
            headers = [cls._clean_header_text(h) if h.strip() else f"Col_{i+1}" for i, h in enumerate(matrix[0])]
            return headers, matrix[1:]

        row0 = matrix[0]
        row1 = matrix[1]
        num_cols = len(row0)

        # Conditions for row 0 & row 1 being multi-level headers:
        # 1. row 0 has some empty cells
        empty_in_row0 = any(not c.strip() for c in row0)
        # 2. row 1 has non-empty cells where row 0 is empty
        fills_row0 = any(not row0[i].strip() and bool(row1[i].strip()) for i in range(min(num_cols, len(row1))))

        # 3. row 1 cells are NOT pure numbers (data row)
        is_row1_labels = False
        if fills_row0:
            non_empty_r1 = [row1[i].strip() for i in range(min(num_cols, len(row1))) if row1[i].strip()]
            num_data_cells = sum(1 for c in non_empty_r1 if re.match(r"^[+-]?\d+(?:[.,]\d+)?$", c))
            if len(non_empty_r1) > 0 and (num_data_cells / len(non_empty_r1)) < 0.5:
                is_row1_labels = True

        if not (empty_in_row0 and fills_row0 and is_row1_labels):
            headers = [cls._clean_header_text(h) if h.strip() else f"Col_{i+1}" for i, h in enumerate(row0)]
            return headers, matrix[1:]

        # Forward-fill super-headers across columns
        super_headers: List[str] = []
        current_super = ""
        for c in row0:
            c_clean = cls._clean_header_text(c)
            if c_clean:
                current_super = c_clean
            super_headers.append(current_super)

        merged_headers: List[str] = []
        for i in range(num_cols):
            sup = super_headers[i] if i < len(super_headers) else ""
            sub = cls._clean_header_text(row1[i]) if i < len(row1) else ""

            if sup and sub and sup != sub:
                if re.search(r"[\(\[\{]", sub) or len(sub) <= 10:
                    combined = f"{sup} ({sub})" if not sub.startswith("(") else f"{sup} {sub}"
                else:
                    combined = f"{sup} - {sub}"
            elif sup:
                combined = sup
            elif sub:
                combined = sub
            else:
                combined = f"Col_{i+1}"

            combined = re.sub(r"\s+", " ", combined).strip()
            merged_headers.append(combined)

        return merged_headers, matrix[2:]

    def _extract_page_tables(
        self,
        page: Page,
        page_number: int,
        document_id: str,
    ) -> List[TableFragment]:
        """Finds tables on page using pdfplumber table finder with validation."""
        fragments: List[TableFragment] = []

        # Find tables with explicit settings
        table_settings = {
            "vertical_strategy": self.table_strategy,
            "horizontal_strategy": self.table_strategy,
            "snap_tolerance": 3,
            "join_tolerance": 3,
            "edge_min_length": 3,
            "min_words_vertical": 2,
            "min_words_horizontal": 1,
            "intersection_tolerance": 3,
            "text_settings": {
                "x_tolerance": 3,
                "y_tolerance": 3,
            }
        }

        # Use filtered page for line-based detection to discard shaded paragraph background rects
        table_search_page = self._filter_page_for_tables(page) if self.table_strategy in ("lines", "lines_strict") else page

        try:
            detected_tables = table_search_page.find_tables(table_settings)
        except Exception as e:
            logger.warning(f"Error executing find_tables on page {page_number}: {e}")
            detected_tables = []

        # Helper to process a list of detected tables into validated fragments
        def _process_detected(tables_list: list) -> List[TableFragment]:
            page_frags: List[TableFragment] = []
            for t_idx, found_table in enumerate(tables_list, start=1):
                bbox_coords = found_table.bbox
                t_bbox = BoundingBox(
                    x0=float(bbox_coords[0]),
                    top=float(bbox_coords[1]),
                    x1=float(bbox_coords[2]),
                    bottom=float(bbox_coords[3]),
                    page_number=page_number
                )

                raw_matrix = found_table.extract()
                if not raw_matrix or len(raw_matrix) < 2:
                    continue

                clean_matrix: List[List[str]] = []
                for r in raw_matrix:
                    clean_r = [(c or "").strip() for c in r]
                    if any(clean_r):
                        clean_matrix.append(clean_r)

                if len(clean_matrix) < 2:
                    continue

                # Run quality gate validation
                is_valid, reason, signals = PDFPlumberExtractor._validate_table_candidate(
                    clean_matrix=clean_matrix,
                    t_bbox=t_bbox,
                    page_number=page_number,
                )
                if not is_valid:
                    logger.info(
                        "Rejected false-positive table candidate on page %d (bbox=%s): %s",
                        page_number, t_bbox.to_list(), reason
                    )
                    continue

                # Detect and consolidate multi-level headers if present
                normalized_headers, data_matrix = self._detect_and_merge_multilevel_headers(clean_matrix)
                clean_matrix = [normalized_headers] + data_matrix

                # Filter out single-column decorative text borders / sidebars
                if len(normalized_headers) < 2:
                    continue

                fragment_id = f"frag_{document_id}_{page_number}_{t_idx}"
                table_cells: List[List[TableCell]] = []
                frag_row_types: List[RowType] = []

                # Check if pdfplumber provided exact cell rows
                has_row_objects = hasattr(found_table, "rows") and bool(found_table.rows)

                for r_idx, row_values in enumerate(clean_matrix):
                    row_cells: List[TableCell] = []
                    is_header = (r_idx == 0)
                    row_obj = found_table.rows[r_idx] if has_row_objects and r_idx < len(found_table.rows) else None

                    # Deduce row type
                    if is_header:
                        r_type = RowType.HEADER
                    else:
                        first_val = row_values[0].strip() if row_values else ""
                        second_val = row_values[1].strip() if len(row_values) > 1 else ""
                        if first_val in ("I", "II", "III", "IV", "V", "VI") or any(kw in second_val.lower() for kw in ("tổng", "đánh giá", "lợi nhuận", "khoản")):
                            r_type = RowType.SUBTOTAL
                        else:
                            r_type = RowType.DATA
                    frag_row_types.append(r_type)

                    for c_idx, val in enumerate(row_values):
                        cell_id = f"{fragment_id}_r{r_idx}_c{c_idx}"
                        col_header = normalized_headers[c_idx] if c_idx < len(normalized_headers) else f"Col_{c_idx}"
                        col_unit = NumericParser.extract_unit_from_header(col_header)

                        dtype, norm_val, num_val, unit = NumericParser.parse_cell(val, column_unit=col_unit)

                        # Check for exact cell bounding box from pdfplumber
                        cell_bbox = None
                        if row_obj and hasattr(row_obj, "cells") and c_idx < len(row_obj.cells):
                            c_box = row_obj.cells[c_idx]
                            if c_box and len(c_box) == 4:
                                cell_bbox = BoundingBox(
                                    x0=float(c_box[0]),
                                    top=float(c_box[1]),
                                    x1=float(c_box[2]),
                                    bottom=float(c_box[3]),
                                    page_number=page_number
                                )

                        if cell_bbox is None:
                            num_rows = len(clean_matrix)
                            num_cols = len(normalized_headers)
                            cell_h = t_bbox.height / max(1, num_rows)
                            cell_w = t_bbox.width / max(1, num_cols)
                            cell_bbox = BoundingBox(
                                x0=t_bbox.x0 + (c_idx * cell_w),
                                top=t_bbox.top + (r_idx * cell_h),
                                x1=t_bbox.x0 + ((c_idx + 1) * cell_w),
                                bottom=t_bbox.top + ((r_idx + 1) * cell_h),
                                page_number=page_number
                            )

                        cell_obj = TableCell(
                            cell_id=cell_id,
                            logical_row=r_idx,
                            logical_col=c_idx,
                            raw_text=val,
                            normalized_value=norm_val,
                            numeric_value=num_val,
                            data_type=dtype,
                            unit=unit,
                            source_page=page_number,
                            source_bbox=cell_bbox,
                            source_fragment_id=fragment_id,
                            is_header=is_header,
                            row_type=r_type
                        )
                        row_cells.append(cell_obj)
                    table_cells.append(row_cells)

                frag = TableFragment(
                    fragment_id=fragment_id,
                    document_id=document_id,
                    page_number=page_number,
                    bbox=t_bbox,
                    raw_rows=clean_matrix,
                    cells=table_cells,
                    column_headers=normalized_headers,
                    column_widths=[],
                    extraction_method=f"pdfplumber_{self.table_strategy}",
                    confidence=1.0,
                    row_types=frag_row_types
                )
                page_frags.append(frag)

            return page_frags

        # Profile A: Fully ruled table detection
        fragments = _process_detected(detected_tables)

        # Profile B: Layout-Aware Horizontal-Ruled Table Detection
        existing_boxes = [f.bbox for f in fragments]
        h_fragments = self._extract_horizontal_ruled_tables(
            page=page,
            page_number=page_number,
            document_id=document_id,
            existing_bboxes=existing_boxes
        )
        if h_fragments:
            fragments.extend(h_fragments)

        # Profile C: Controlled fallback to text strategy only when explicitly requested
        if not fragments and self.table_strategy == "text":
            try:
                fallback_settings = {
                    "vertical_strategy": "text",
                    "horizontal_strategy": "text",
                    "snap_tolerance": 3,
                    "join_tolerance": 3,
                    "edge_min_length": 3,
                    "min_words_vertical": 2,
                    "min_words_horizontal": 1,
                    "intersection_tolerance": 3,
                    "text_settings": {
                        "x_tolerance": 3,
                        "y_tolerance": 3,
                    }
                }
                text_tables = page.find_tables(fallback_settings)
                fragments = _process_detected(text_tables)
            except Exception as fe:
                logger.debug("Fallback to text table strategy failed on page %d: %s", page_number, fe)

        return fragments

    def _extract_horizontal_ruled_tables(
        self,
        page: Page,
        page_number: int,
        document_id: str,
        existing_bboxes: List[BoundingBox],
    ) -> List[TableFragment]:
        """
        Adaptive Layout-Aware Grid Reconstruction for Horizontal-Ruled Tables (Profile B).
        Detects tables bounded by horizontal rules without explicit vertical borders.
        Dynamically infers column boundaries and splits multi-row bands without hardcoding.
        """
        h_segments = []
        for r in page.rects:
            h = r.get("height", 0.0)
            w = r.get("width", 0.0)
            if h <= 2.5 and w >= 15.0:
                h_segments.append((float(r["top"]), float(r["x0"]), float(r["x1"])))
        for l in page.lines:
            if abs(l["top"] - l["bottom"]) <= 2.0 and (l["x1"] - l["x0"]) >= 15.0:
                h_segments.append((float(l["top"]), float(l["x0"]), float(l["x1"])))

        if not h_segments:
            return []

        # Group collinear segments into continuous horizontal lines
        grouped: Dict[float, List[Tuple[float, float]]] = {}
        for top, x0, x1 in h_segments:
            found_key = None
            for k in grouped:
                if abs(k - top) <= 1.5:
                    found_key = k
                    break
            if found_key is None:
                grouped[top] = [(x0, x1)]
            else:
                grouped[found_key].append((x0, x1))

        merged_lines: List[Tuple[float, float, float, float]] = []
        for top in sorted(grouped.keys()):
            segments = sorted(grouped[top], key=lambda s: s[0])
            curr_x0, curr_x1 = segments[0]
            for s_x0, s_x1 in segments[1:]:
                if s_x0 <= curr_x1 + 12.0:
                    curr_x1 = max(curr_x1, s_x1)
                else:
                    if curr_x1 - curr_x0 >= 100.0:
                        merged_lines.append((top, curr_x0, curr_x1, curr_x1 - curr_x0))
                    curr_x0, curr_x1 = s_x0, s_x1
            if curr_x1 - curr_x0 >= 100.0:
                merged_lines.append((top, curr_x0, curr_x1, curr_x1 - curr_x0))

        if len(merged_lines) < 2:
            return []

        # Cluster consecutive horizontal lines
        clusters: List[List[Tuple[float, float, float, float]]] = []
        curr_c = [merged_lines[0]]
        for next_l in merged_lines[1:]:
            prev_l = curr_c[-1]
            v_gap = next_l[0] - prev_l[0]
            x0_diff = abs(next_l[1] - prev_l[1])
            x1_diff = abs(next_l[2] - prev_l[2])
            if 8.0 <= v_gap <= 130.0 and x0_diff <= 35.0 and x1_diff <= 35.0:
                curr_c.append(next_l)
            else:
                if len(curr_c) >= 3 or (len(curr_c) >= 2 and curr_c[0][3] >= 200.0):
                    clusters.append(curr_c)
                curr_c = [next_l]
        if len(curr_c) >= 3 or (len(curr_c) >= 2 and curr_c[0][3] >= 200.0):
            clusters.append(curr_c)

        if not clusters:
            return []

        reconstructed_frags: List[TableFragment] = []

        for c_idx, cluster in enumerate(clusters, start=1):
            rx0 = min(l[1] for l in cluster)
            rx1 = max(l[2] for l in cluster)
            rtop = cluster[0][0]
            rbottom = cluster[-1][0]

            t_bbox = BoundingBox(
                x0=rx0,
                top=rtop,
                x1=rx1,
                bottom=rbottom,
                page_number=page_number
            )

            # Check overlap with existing accepted tables
            overlaps_existing = False
            for ex_box in existing_bboxes:
                if ex_box.page_number == page_number:
                    overlap_top = max(rtop, ex_box.top)
                    overlap_bot = min(rbottom, ex_box.bottom)
                    if overlap_bot > overlap_top + 10.0:
                        overlaps_existing = True
                        break
            if overlaps_existing:
                continue

            # Infer column boundaries from rect endpoints
            rect_endpoints = []
            for r in page.rects:
                h = r.get("height", 0.0)
                if h <= 2.5 and rx0 - 2.0 <= r["x0"] and r["x1"] <= rx1 + 2.0 and rtop - 2.0 <= r["top"] <= rbottom + 2.0:
                    rect_endpoints.append(float(r["x0"]))
                    rect_endpoints.append(float(r["x1"]))

            sorted_pts = sorted(rect_endpoints)
            clustered_breaks: List[float] = []
            if sorted_pts:
                curr_cluster = [sorted_pts[0]]
                for pt in sorted_pts[1:]:
                    if pt - curr_cluster[-1] <= 2.5:
                        curr_cluster.append(pt)
                    else:
                        avg_pt = sum(curr_cluster) / len(curr_cluster)
                        if rx0 + 10.0 < avg_pt < rx1 - 10.0 and len(curr_cluster) >= 2:
                            clustered_breaks.append(avg_pt)
                        curr_cluster = [pt]
                if curr_cluster:
                    avg_pt = sum(curr_cluster) / len(curr_cluster)
                    if rx0 + 10.0 < avg_pt < rx1 - 10.0 and len(curr_cluster) >= 2:
                        clustered_breaks.append(avg_pt)

            tbl_crop = page.crop((rx0, rtop + 0.5, rx1, rbottom - 0.5))
            words = tbl_crop.extract_words(x_tolerance=2, y_tolerance=2)
            if not words:
                continue

            valid_dividers = [rx0]
            for pt in clustered_breaks:
                straddling = [w for w in words if w["x0"] < pt - 1.5 and w["x1"] > pt + 1.5]
                if not straddling:
                    valid_dividers.append(pt)

            if len(valid_dividers) < 2:
                w_divs = self._find_whitespace_corridors(words, rx0, rx1)
                for wd in w_divs:
                    if not any(abs(wd - vd) <= 10.0 for vd in valid_dividers):
                        valid_dividers.append(wd)

            valid_dividers.append(rx1)
            col_divs = sorted(list(set(valid_dividers)))

            if len(col_divs) < 3:
                continue

            # Reconstruct rows by bands
            h_ys = [l[0] for l in cluster]
            raw_matrix: List[List[str]] = []
            matrix_row_types: List[RowType] = []
            matrix_cell_bboxes: List[List[BoundingBox]] = []

            # Band 0: Header
            h_words = [w for w in words if h_ys[0] - 0.5 <= (w["top"] + w["bottom"]) / 2.0 <= h_ys[1] + 0.5]
            header_cells: List[str] = []
            header_boxes: List[BoundingBox] = []
            for c_i in range(len(col_divs) - 1):
                cx0, cx1 = col_divs[c_i], col_divs[c_i + 1]
                c_w = [w for w in h_words if cx0 - 2.0 <= (w["x0"] + w["x1"]) / 2.0 <= cx1 + 2.0]
                text = " ".join(w["text"] for w in sorted(c_w, key=lambda w: (round(w["top"], 1), w["x0"]))).strip()
                header_cells.append(text)
                header_boxes.append(BoundingBox(cx0, h_ys[0], cx1, h_ys[1], page_number))

            raw_matrix.append(header_cells)
            matrix_row_types.append(RowType.HEADER)
            matrix_cell_bboxes.append(header_boxes)

            # Subsequent bands
            for b_idx in range(1, len(h_ys) - 1):
                yt, yb = h_ys[b_idx], h_ys[b_idx + 1]
                b_w = [w for w in words if yt - 0.5 <= (w["top"] + w["bottom"]) / 2.0 <= yb + 0.5]
                if not b_w:
                    continue

                c0_w = [w for w in b_w if col_divs[0] - 2.0 <= (w["x0"] + w["x1"]) / 2.0 <= col_divs[1] + 2.0]
                c0_w = sorted(c0_w, key=lambda w: w["top"])

                # Check if band has multiple sub-rows
                if len(c0_w) > 1 and all(w["text"].isdigit() for w in c0_w):
                    split_ys = [yt]
                    for i in range(len(c0_w) - 1):
                        mid_y = (c0_w[i]["bottom"] + c0_w[i + 1]["top"]) / 2.0
                        split_ys.append(mid_y)
                    split_ys.append(yb)

                    for r_i in range(len(split_ys) - 1):
                        r_yt, r_yb = split_ys[r_i], split_ys[r_i + 1]
                        r_cells = []
                        r_boxes = []
                        for c_i in range(len(col_divs) - 1):
                            cx0, cx1 = col_divs[c_i], col_divs[c_i + 1]
                            cell_w = [
                                w for w in b_w
                                if r_yt - 0.5 <= (w["top"] + w["bottom"]) / 2.0 <= r_yb + 0.5
                                and cx0 - 2.0 <= (w["x0"] + w["x1"]) / 2.0 <= cx1 + 2.0
                            ]
                            r_cells.append(" ".join(w["text"] for w in sorted(cell_w, key=lambda w: (round(w["top"], 1), w["x0"]))).strip())
                            r_boxes.append(BoundingBox(cx0, r_yt, cx1, r_yb, page_number))
                        raw_matrix.append(r_cells)
                        matrix_row_types.append(RowType.DATA)
                        matrix_cell_bboxes.append(r_boxes)
                else:
                    r_cells = []
                    r_boxes = []
                    for c_i in range(len(col_divs) - 1):
                        cx0, cx1 = col_divs[c_i], col_divs[c_i + 1]
                        cell_w = [w for w in b_w if cx0 - 2.0 <= (w["x0"] + w["x1"]) / 2.0 <= cx1 + 2.0]
                        r_cells.append(" ".join(w["text"] for w in sorted(cell_w, key=lambda w: (round(w["top"], 1), w["x0"]))).strip())
                        r_boxes.append(BoundingBox(cx0, yt, cx1, yb, page_number))

                    first_cell = r_cells[0].strip()
                    second_cell = r_cells[1].strip() if len(r_cells) > 1 else ""
                    is_subtotal = (
                        first_cell in ("I", "II", "III", "IV", "V", "VI")
                        or any(kw in second_cell.lower() for kw in ("tổng", "đánh giá", "lợi nhuận", "khoản"))
                    )
                    raw_matrix.append(r_cells)
                    matrix_row_types.append(RowType.SUBTOTAL if is_subtotal else RowType.DATA)
                    matrix_cell_bboxes.append(r_boxes)

            if len(raw_matrix) < 2:
                continue

            is_valid, reason, signals = self._validate_table_candidate(raw_matrix, t_bbox, page_number)
            if not is_valid:
                logger.info("Rejected horizontal-ruled table candidate on page %d: %s", page_number, reason)
                continue

            frag_id = f"frag_{document_id}_{page_number}_h{c_idx}"
            col_headers = raw_matrix[0]
            normalized_headers = [
                self._clean_header_text(h) if h.strip() else f"Col_{i+1}"
                for i, h in enumerate(col_headers)
            ]

            frag_cells: List[List[TableCell]] = []
            for r_idx, row_values in enumerate(raw_matrix):
                row_cells: List[TableCell] = []
                r_type = matrix_row_types[r_idx]
                is_header = (r_idx == 0)

                for c_idx_inner, val in enumerate(row_values):
                    cell_id = f"{frag_id}_r{r_idx}_c{c_idx_inner}"
                    col_header = normalized_headers[c_idx_inner]
                    col_unit = NumericParser.extract_unit_from_header(col_header)

                    dtype, norm_val, num_val, unit = NumericParser.parse_cell(val, column_unit=col_unit)
                    c_bbox = matrix_cell_bboxes[r_idx][c_idx_inner]

                    cell_obj = TableCell(
                        cell_id=cell_id,
                        logical_row=r_idx,
                        logical_col=c_idx_inner,
                        raw_text=val,
                        normalized_value=norm_val,
                        numeric_value=num_val,
                        data_type=dtype,
                        unit=unit,
                        source_page=page_number,
                        source_bbox=c_bbox,
                        source_fragment_id=frag_id,
                        is_header=is_header,
                        row_type=r_type,
                    )
                    row_cells.append(cell_obj)
                frag_cells.append(row_cells)

            frag = TableFragment(
                fragment_id=frag_id,
                document_id=document_id,
                page_number=page_number,
                bbox=t_bbox,
                raw_rows=raw_matrix,
                cells=frag_cells,
                column_headers=normalized_headers,
                column_widths=[],
                extraction_method="layout_aware_horizontal_ruled",
                confidence=1.0,
                row_types=matrix_row_types,
            )
            reconstructed_frags.append(frag)

        return reconstructed_frags

    @staticmethod
    def _find_whitespace_corridors(words: List[Dict[str, Any]], rx0: float, rx1: float) -> List[float]:
        """Finds vertical whitespace corridors where words do not occupy horizontal space."""
        width = int(rx1 - rx0) + 2
        occupancy = [0] * width
        for w in words:
            s_b = max(0, int(w["x0"] - rx0))
            e_b = min(width - 1, int(w["x1"] - rx0))
            for b in range(s_b, e_b + 1):
                occupancy[b] += 1
        divs = []
        in_gap = False
        gap_start = 0
        for b in range(width):
            if occupancy[b] == 0:
                if not in_gap:
                    in_gap = True
                    gap_start = b
            else:
                if in_gap:
                    in_gap = False
                    if b - gap_start >= 8:
                        mid_x = rx0 + (gap_start + b) / 2.0
                        if rx0 + 15.0 < mid_x < rx1 - 15.0:
                            divs.append(mid_x)
        return divs

