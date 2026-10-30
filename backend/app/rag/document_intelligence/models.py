"""
Data contracts and Canonical Document Model for Document Intelligence.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple, Union
import uuid


class BlockType(str, Enum):
    HEADING_1 = "heading_1"
    HEADING_2 = "heading_2"
    HEADING_3 = "heading_3"
    HEADING_4 = "heading_4"
    PARAGRAPH = "paragraph"
    LIST_ITEM = "list_item"
    ORDERED_LIST_ITEM = "ordered_list_item"
    TABLE_CAPTION = "table_caption"
    TABLE_NOTE = "table_note"
    HEADER_FOOTER = "header_footer"
    PAGE_NUMBER = "page_number"
    TABLE = "table"
    FIGURE = "figure"
    FIGURE_CAPTION = "figure_caption"
    TOC = "toc"
    TOC_ENTRY = "toc_entry"
    TOC_TITLE = "toc_title"
    DOCUMENT_TITLE = "document_title"
    COVER_SUBTITLE = "cover_subtitle"
    COVER_METADATA = "cover_metadata"
    DECORATIVE_TEXT = "decorative_text"
    UNKNOWN = "unknown"



class DataType(str, Enum):
    STRING = "string"
    NUMBER = "number"
    PERCENTAGE = "percentage"
    DATE = "date"
    RANGE = "range"
    BOOLEAN = "boolean"
    UNKNOWN = "unknown"


class RowType(str, Enum):
    HEADER = "header"
    DATA = "data"
    SUBTOTAL = "subtotal"
    GROUP = "group"
    FOOTER = "footer"


@dataclass
class BoundingBox:
    """Bounding box coordinates [x0, top, x1, bottom] with page number."""
    x0: float
    top: float
    x1: float
    bottom: float
    page_number: int = 1

    @property
    def width(self) -> float:
        return max(0.0, self.x1 - self.x0)

    @property
    def height(self) -> float:
        return max(0.0, self.bottom - self.top)

    @property
    def area(self) -> float:
        return self.width * self.height

    def contains_point(self, x: float, y: float, tolerance: float = 1.0) -> bool:
        return (self.x0 - tolerance <= x <= self.x1 + tolerance and
                self.top - tolerance <= y <= self.bottom + tolerance)

    def intersects(self, other: "BoundingBox", tolerance: float = 0.5) -> bool:
        """Check if this bbox overlaps with another on the same page."""
        if self.page_number != other.page_number:
            return False
        return not (
            self.x1 < other.x0 - tolerance or
            self.x0 > other.x1 + tolerance or
            self.bottom < other.top - tolerance or
            self.top > other.bottom + tolerance
        )

    def overlap_ratio(self, other: "BoundingBox") -> float:
        """Computes intersection over union (IoU) with another box."""
        if self.page_number != other.page_number or self.area == 0:
            return 0.0
        x_left = max(self.x0, other.x0)
        y_top = max(self.top, other.top)
        x_right = min(self.x1, other.x1)
        y_bottom = min(self.bottom, other.bottom)

        if x_right <= x_left or y_bottom <= y_top:
            return 0.0

        intersection = (x_right - x_left) * (y_bottom - y_top)
        union = self.area + other.area - intersection
        return intersection / union if union > 0 else 0.0

    def to_list(self) -> List[float]:
        return [round(self.x0, 2), round(self.top, 2), round(self.x1, 2), round(self.bottom, 2)]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "x0": round(self.x0, 2),
            "top": round(self.top, 2),
            "x1": round(self.x1, 2),
            "bottom": round(self.bottom, 2),
            "page_number": self.page_number
        }


@dataclass
class TextBlock:
    """Non-tabular textual segment extracted with logical hierarchy."""
    block_id: str
    document_id: str
    page_number: int
    bbox: BoundingBox
    text: str
    reading_order: int = 0
    block_type: BlockType = BlockType.PARAGRAPH
    font_size: float = 12.0
    is_bold: bool = False
    source_parser: str = "pdfplumber"
    heading_level: Optional[int] = None
    source_spans: List[Dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "block_id": self.block_id,
            "document_id": self.document_id,
            "page_number": self.page_number,
            "bbox": self.bbox.to_dict(),
            "text": self.text,
            "reading_order": self.reading_order,
            "block_type": self.block_type.value,
            "font_size": self.font_size,
            "is_bold": self.is_bold,
            "heading_level": self.heading_level,
            "source_parser": self.source_parser,
            "source_spans": self.source_spans,
        }


@dataclass
class TableCell:
    """Atomic cell inside a table fragment or logical table preserving exact provenance."""
    cell_id: str
    logical_row: int
    logical_col: int
    raw_text: str
    normalized_value: Any = None
    numeric_value: Optional[Decimal] = None
    data_type: DataType = DataType.STRING
    unit: Optional[str] = None
    source_page: int = 1
    source_bbox: Optional[BoundingBox] = None
    source_fragment_id: Optional[str] = None
    is_header: bool = False
    rowspan: int = 1
    colspan: int = 1
    row_type: RowType = RowType.DATA

    def to_dict(self) -> Dict[str, Any]:
        num_val = float(self.numeric_value) if self.numeric_value is not None else None
        return {
            "cell_id": self.cell_id,
            "logical_row": self.logical_row,
            "logical_col": self.logical_col,
            "raw_text": self.raw_text,
            "normalized_value": self.normalized_value if self.normalized_value is not None else self.raw_text,
            "numeric_value": num_val,
            "data_type": self.data_type.value,
            "unit": self.unit,
            "source_page": self.source_page,
            "source_bbox": self.source_bbox.to_list() if self.source_bbox else None,
            "source_fragment_id": self.source_fragment_id,
            "is_header": self.is_header,
            "rowspan": self.rowspan,
            "colspan": self.colspan,
            "row_type": self.row_type.value if hasattr(self.row_type, "value") else str(self.row_type),
        }


@dataclass
class TableFragment:
    """Table segment as extracted directly from a single PDF page."""
    fragment_id: str
    document_id: str
    page_number: int
    bbox: BoundingBox
    raw_rows: List[List[str]]
    cells: List[List[TableCell]]
    column_headers: List[str]
    column_widths: List[float] = field(default_factory=list)
    caption: Optional[str] = None
    footnotes: List[str] = field(default_factory=list)
    extraction_method: str = "pdfplumber_explicit"
    confidence: float = 1.0
    row_types: List[RowType] = field(default_factory=list)


@dataclass
class TableColumnMeta:
    """Metadata describing a table column."""
    column_id: str
    name: str
    data_type: DataType = DataType.STRING
    unit: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.column_id,
            "column_id": self.column_id,
            "name": self.name,
            "type": self.data_type.value,
            "unit": self.unit
        }


@dataclass
class LogicalTable:
    """
    Canonical multi-page or single-page consolidated table.
    Bridges between the physical PDF geometry and the downstream Table QA / Extended Markdown.
    """
    table_id: str
    document_id: str
    title: str
    source_pages: List[int]
    is_multipage: bool
    column_headers: List[str]
    columns: List[TableColumnMeta]
    rows: List[List[TableCell]]
    units: Dict[str, str] = field(default_factory=dict)
    footnotes: List[str] = field(default_factory=list)
    caption: Optional[str] = None
    source_fragments: List[str] = field(default_factory=list)
    extraction_method: str = "reconstructed_pdfplumber"
    confidence: float = 1.0
    row_types: List[RowType] = field(default_factory=list)

    def to_canonical_dict(self) -> Dict[str, Any]:
        """Converts into standard Structured Table JSON format for Table QA."""
        primary_unit = self.units.get("__table__") or (list(self.units.values())[0] if self.units else None)
        return {
            "schema_version": "2.0",
            "document_id": self.document_id,
            "table_id": self.table_id,
            "title": self.title,
            "caption": self.caption,
            "unit": primary_unit,
            "column_count": len(self.column_headers),
            "source_pages": sorted(list(set(self.source_pages))),
            "is_multipage": self.is_multipage,
            "num_rows": len(self.rows),
            "num_columns": len(self.column_headers),
            "units": self.units,
            "footnotes": self.footnotes,
            "columns": [col.to_dict() for col in self.columns],
            "rows": [
                {
                    "row_id": f"r{r_idx + 1}",
                    "row_index": r_idx,
                    "row_type": self.row_types[r_idx].value if r_idx < len(self.row_types) else "data",
                    "cells": [c.to_dict() for c in row]
                }
                for r_idx, row in enumerate(self.rows)
            ]
        }

    def to_markdown(self, row_subset: Optional[List[List[TableCell]]] = None) -> str:
        """Generates GFM Markdown table representation."""
        active_rows = row_subset if row_subset is not None else self.rows
        if not self.column_headers:
            return ""

        col_count = len(self.column_headers)
        header_line = "| " + " | ".join(self.column_headers) + " |"
        sep_cells = []
        for col_meta in self.columns:
            if col_meta.data_type in (DataType.NUMBER, DataType.PERCENTAGE):
                sep_cells.append("---:")
            else:
                sep_cells.append(":---")
        separator_line = "| " + " | ".join(sep_cells) + " |"

        lines = [header_line, separator_line]
        for row in active_rows:
            row_texts = []
            for col_idx in range(col_count):
                if col_idx < len(row):
                    cell = row[col_idx]
                    text = cell.raw_text.replace("\n", " ").replace("|", "\\|").strip()
                    row_texts.append(text)
                else:
                    row_texts.append("")
            lines.append("| " + " | ".join(row_texts) + " |")

        md_content = "\n".join(lines)
        if self.footnotes:
            md_content += "\n\n*Ghi chú:* " + "; ".join(self.footnotes)
        return md_content


@dataclass
class EvidenceCell:
    """Exact cell provenance for citation grounding and verification."""
    document_id: str
    table_id: str
    cell_id: str
    page: int
    bbox: List[float]
    raw_text: str
    row_idx: int
    col_idx: int
    column_name: str
    numeric_value: Optional[float] = None
    unit: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "evidence_type": "table_cell",
            "document_id": self.document_id,
            "table_id": self.table_id,
            "cell_id": self.cell_id,
            "page": self.page,
            "bbox": self.bbox,
            "raw_text": self.raw_text,
            "row_index": self.row_idx,
            "column_index": self.col_idx,
            "column_name": self.column_name,
            "numeric_value": self.numeric_value,
            "unit": self.unit,
        }


@dataclass
class SectionNode:
    """Document outline section containing headings, paragraphs, and tables."""
    section_id: str
    title: str
    level: int = 1
    blocks: List[Union[TextBlock, LogicalTable]] = field(default_factory=list)
    sub_sections: List["SectionNode"] = field(default_factory=list)


@dataclass
class TOCEntry:
    """Structured Table of Contents item with provenance and hierarchical relationship."""
    entry_id: str
    title: str
    level: int = 1
    number: Optional[str] = None
    parent_id: Optional[str] = None
    order: int = 0
    source_pdf_page: int = 1
    target_printed_page: Optional[int] = None
    target_pdf_page: Optional[int] = None
    target_section_id: Optional[str] = None
    source_spans: List[Dict[str, Any]] = field(default_factory=list)
    resolution_status: str = "unresolved"  # "resolved", "ambiguous", "unresolved"
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "number": self.number,
            "title": self.title,
            "level": self.level,
            "parent_id": self.parent_id,
            "order": self.order,
            "source_pdf_page": self.source_pdf_page,
            "target_printed_page": self.target_printed_page,
            "target_pdf_page": self.target_pdf_page,
            "target_section_id": self.target_section_id,
            "source_spans": self.source_spans,
            "resolution_status": self.resolution_status,
            "raw_text": self.raw_text,
        }


@dataclass
class TableOfContents:
    """Consolidated Structured Table of Contents for Canonical Document Model."""
    toc_id: str
    document_id: str
    title: str = "Mục lục"
    source_pages: List[int] = field(default_factory=list)
    entries: List[TOCEntry] = field(default_factory=list)
    toc_version: str = "1.0"
    diagnostics: Dict[str, Any] = field(default_factory=dict)

    def to_canonical_dict(self) -> Dict[str, Any]:
        return {
            "toc_id": self.toc_id,
            "document_id": self.document_id,
            "title": self.title,
            "toc_version": self.toc_version,
            "source_pages": self.source_pages,
            "total_entries": len(self.entries),
            "toc_entries": [e.to_dict() for e in self.entries],
            "diagnostics": self.diagnostics,
        }


@dataclass
class LogicalFigure:
    """
    Canonical representation of an image, diagram, chart, or technical illustration in PDF.
    Preserves visual rendering asset, caption, figure text, geometry, and reading order.
    """
    figure_id: str
    document_id: str
    page_number: int
    bbox: BoundingBox
    caption: Optional[str] = None
    caption_block_id: Optional[str] = None
    caption_bbox: Optional[BoundingBox] = None
    image_path: Optional[str] = None           # Relative asset path, e.g. "assets/fig_001.png"
    asset_id: Optional[str] = None
    format: str = "png"
    extraction_method: str = "region_render"  # "embedded_image" or "region_render"
    reading_order: int = 0
    figure_text: List[str] = field(default_factory=list)
    source_spans: List[Dict[str, Any]] = field(default_factory=list)
    figure_type: str = "diagram"               # "diagram", "photo", "chart", "illustration"
    width_pt: float = 0.0
    height_pt: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def source_pages(self) -> List[int]:
        return [self.page_number]

    def to_dict(self) -> Dict[str, Any]:
        return {
            "figure_id": self.figure_id,
            "document_id": self.document_id,
            "page_number": self.page_number,
            "bbox": self.bbox.to_dict(),
            "caption": self.caption,
            "caption_block_id": self.caption_block_id,
            "caption_bbox": self.caption_bbox.to_dict() if self.caption_bbox else None,
            "image_path": self.image_path,
            "asset_id": self.asset_id,
            "format": self.format,
            "extraction_method": self.extraction_method,
            "reading_order": self.reading_order,
            "figure_text": self.figure_text,
            "source_spans": self.source_spans,
            "figure_type": self.figure_type,
            "width_pt": round(self.width_pt, 2),
            "height_pt": round(self.height_pt, 2),
            "metadata": self.metadata,
        }

    def to_canonical_dict(self) -> Dict[str, Any]:
        return {
            "figure_id": self.figure_id,
            "block_type": "figure",
            "figure_type": self.figure_type,
            "page_number": self.page_number,
            "bbox": self.bbox.to_list(),
            "caption": {
                "text": self.caption or "",
                "bbox": self.caption_bbox.to_list() if self.caption_bbox else None,
                "block_id": self.caption_block_id,
            },
            "image": {
                "asset_id": self.asset_id,
                "relative_path": self.image_path,
                "format": self.format,
                "extraction_method": self.extraction_method,
                "width": round(self.width_pt, 2),
                "height": round(self.height_pt, 2),
            },
            "figure_text": self.figure_text,
            "source_spans": self.source_spans,
        }

    def to_markdown(self) -> str:
        cap = self.caption or "Hình minh họa"
        meta_tag = f"<!-- figure_id: {self.figure_id}; page: {self.page_number}; format: {self.format} -->"
        img_tag = f"![{cap}]({self.image_path})" if self.image_path else ""
        cap_tag = f"*{cap}*" if self.caption else ""
        parts = [meta_tag]
        if img_tag:
            parts.append(img_tag)
        if cap_tag:
            parts.append(cap_tag)
        return "\n\n".join(parts)


@dataclass
class CanonicalDocument:
    """
    Consolidated Canonical Document Model representing complete reconstructed PDF.
    Single Source of Truth for Extended Markdown, Structured Table JSON, and Structured Figure JSON.
    """
    document_id: str
    source_file: str
    title: str
    page_count: int
    parser_version: str = "pdfplumber-reconstruct-v2"
    blocks: List[Union[TextBlock, LogicalTable, LogicalFigure]] = field(default_factory=list)
    sections: List[SectionNode] = field(default_factory=list)
    tables: List[LogicalTable] = field(default_factory=list)
    figures: List[LogicalFigure] = field(default_factory=list)
    table_of_contents: Optional[TableOfContents] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

