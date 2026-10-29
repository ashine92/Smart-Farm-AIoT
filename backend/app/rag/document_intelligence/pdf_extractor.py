"""
PDFPlumber Extraction Adapter (Phase 1).
Extracts text words, characters, geometry, and table structures with precise bounding boxes.
"""

import logging
from pathlib import Path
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

    MAX_FILE_SIZE_BYTES = 50 * 1024 * 1024  # 50 MB safety cap
    MAX_PAGE_COUNT = 300                     # Safety limit against denial-of-service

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

                # 1. Extract words with bounding boxes
                words = page.extract_words(
                    x_tolerance=3,
                    y_tolerance=3,
                    keep_blank_chars=False,
                    use_text_flow=True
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

    def _extract_page_tables(
        self,
        page: Page,
        page_number: int,
        document_id: str,
    ) -> List[TableFragment]:
        """Finds tables on page using pdfplumber table finder."""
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

        try:
            detected_tables = page.find_tables(table_settings)
        except Exception as e:
            logger.warning(f"Error executing find_tables on page {page_number}: {e}")
            detected_tables = []

        # Fallback to text strategy if lines strategy found 0 tables
        if not detected_tables and self.table_strategy != "text":
            try:
                fallback_settings = dict(table_settings)
                fallback_settings["vertical_strategy"] = "text"
                fallback_settings["horizontal_strategy"] = "text"
                detected_tables = page.find_tables(fallback_settings)
            except Exception:
                detected_tables = []

        # Helper to process a list of detected tables into fragments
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

                header_row = clean_matrix[0]
                normalized_headers = [
                    h if h else f"Cột {c_i + 1}"
                    for c_i, h in enumerate(header_row)
                ]

                # Filter out single-column decorative text borders / sidebars
                if len(normalized_headers) < 2:
                    continue

                fragment_id = f"frag_{document_id}_{page_number}_{t_idx}"
                table_cells: List[List[TableCell]] = []

                # Check if pdfplumber provided exact cell rows
                has_row_objects = hasattr(found_table, "rows") and bool(found_table.rows)

                for r_idx, row_values in enumerate(clean_matrix):
                    row_cells: List[TableCell] = []
                    is_header = (r_idx == 0)
                    row_obj = found_table.rows[r_idx] if has_row_objects and r_idx < len(found_table.rows) else None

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
                            is_header=is_header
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
                    confidence=1.0
                )
                page_frags.append(frag)

            return page_frags

        fragments = _process_detected(detected_tables)

        # Fallback to text strategy if no valid multi-column tables found
        if not fragments and self.table_strategy != "text":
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
