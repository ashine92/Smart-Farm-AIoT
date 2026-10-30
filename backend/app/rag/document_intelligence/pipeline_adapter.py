"""
PDF Document Intelligence End-to-End Pipeline Adapter.
Coordinates PDF validation, pdfplumber extraction, segmentation, reconstruction,
table stitching, and dual output generation.
"""

from dataclasses import dataclass
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .models import (
    CanonicalDocument,
    LogicalTable,
    LogicalFigure,
    TextBlock,
    TableFragment,
    BlockType,
    BoundingBox,
)
from .pdf_extractor import PDFPlumberExtractor, PDFValidationError
from .segmentation import TextTableSegmenter
from .table_stitching import MultiPageTableStitcher
from .reconstruction import DocumentReconstructor
from .dual_output import DualOutputGenerator
from .toc_extractor import TOCPipeline
from .layout_analyzer import CoverPageDetector
from .figure_extractor import FigureExtractor

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    """Result of end-to-end PDF document processing."""
    canonical_document: CanonicalDocument
    extended_markdown: str
    structured_tables: Dict[str, Any]
    logical_tables: List[LogicalTable]
    page_count: int
    table_count: int
    multipage_table_count: int
    diagnostics: Dict[str, Any]
    structured_toc: Optional[Dict[str, Any]] = None
    toc_entry_count: int = 0
    structured_figures: Optional[Dict[str, Any]] = None
    figure_count: int = 0


class PDFDocumentIntelligencePipeline:
    """
    Unified pipeline adapter replacing plain-text PDF extractors with
    full layout reconstruction, multi-page table awareness, and TOC intelligence.
    """

    def __init__(
        self,
        table_strategy: str = "lines",
        continuation_threshold: float = 0.65,
    ):
        self.extractor = PDFPlumberExtractor(table_strategy=table_strategy)
        self.segmenter = TextTableSegmenter()
        self.cover_detector = CoverPageDetector()
        self.stitcher = MultiPageTableStitcher(continuation_threshold=continuation_threshold)
        self.reconstructor = DocumentReconstructor()
        self.dual_output_gen = DualOutputGenerator()
        self.toc_pipeline = TOCPipeline()
        self.figure_extractor = FigureExtractor()

    def process_pdf(
        self,
        file_path: Path,
        document_id: Optional[str] = None,
        title: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> ProcessingResult:
        """
        Executes complete reconstruction flow:
        1. Extract text and table fragments with pdfplumber
        2. Segment text with zero table-content duplication
        3. Multi-page table continuation stitching
        4. Canonical document reconstruction
        5. Dual output generation (Extended Markdown + Structured Table JSON)
        """
        # Step 1: Extract words and raw table fragments
        page_data_list, raw_fragments, extraction_summary = self.extractor.extract_document(
            file_path=file_path,
            document_id=document_id
        )
        doc_id = extraction_summary["document_id"]
        page_count = extraction_summary["page_count"]

        # Step 1b: Detect TOC region pages
        toc_pages = self.toc_pipeline.detector.detect_toc_pages(page_data_list)

        # Step 1c: Detect Cover Page(s)
        cover_pages = [
            p["page_number"] for p in page_data_list
            if self.cover_detector.is_cover_page(p, page_count=page_count, is_toc=(p["page_number"] in toc_pages))
        ]

        # Step 1d: Extract figures, diagrams, and illustrations across pages
        assets_dir = file_path.parent / "assets"
        table_bboxes_by_page: Dict[int, List[BoundingBox]] = {}
        for frag in raw_fragments:
            table_bboxes_by_page.setdefault(frag.page_number, []).append(frag.bbox)

        all_figures, fig_bboxes_by_page = self.figure_extractor.extract_document_figures(
            file_path=file_path,
            document_id=doc_id,
            assets_dir=assets_dir,
            table_bboxes_by_page=table_bboxes_by_page,
            toc_pages=set(toc_pages),
            cover_pages=set(cover_pages),
        )

        # Step 2: Segment TextBlocks with table/figure bbox exclusion, TOC awareness, and Cover awareness
        self.segmenter.pre_scan_document_headers_footers(page_data_list)
        all_text_blocks: List[TextBlock] = []
        for page_data in page_data_list:
            p_num = page_data["page_number"]
            p_tables = [frag for frag in raw_fragments if frag.page_number == p_num]
            p_fig_boxes = fig_bboxes_by_page.get(p_num, [])
            is_toc = p_num in toc_pages
            is_cover = p_num in cover_pages
            p_text_blocks = self.segmenter.segment_page(
                page_data, p_tables, doc_id, figure_bboxes=p_fig_boxes, is_toc_page=is_toc, is_cover_page=is_cover
            )
            all_text_blocks.extend(p_text_blocks)

        # Step 3: Multi-Page Table Stitching
        logical_tables = self.stitcher.stitch_tables(
            fragments=raw_fragments,
            text_blocks=all_text_blocks,
            document_id=doc_id
        )

        # Step 3b: Table of Contents Extraction & Target Page Resolution
        body_headings = [
            {
                "text": b.text,
                "heading_level": b.heading_level,
                "page_number": b.page_number,
                "block_id": b.block_id,
            }
            for b in all_text_blocks
            if b.page_number not in toc_pages
            and b.block_type in (
                BlockType.HEADING_1,
                BlockType.HEADING_2,
                BlockType.HEADING_3,
                BlockType.HEADING_4,
            )
        ]
        toc = self.toc_pipeline.process(doc_id, page_data_list, body_headings=body_headings)

        # Step 4: Canonical Document Reconstruction
        canonical_doc = self.reconstructor.reconstruct(
            text_blocks=all_text_blocks,
            logical_tables=logical_tables,
            document_id=doc_id,
            source_file=file_path.name,
            page_count=page_count,
            title=title,
            table_of_contents=toc,
            figures=all_figures,
            metadata=metadata
        )

        # Step 5: Output Generation (Extended Markdown + Structured Tables + Structured TOC + Structured Figures)
        extended_md, tables_json = self.dual_output_gen.generate(canonical_doc)
        toc_json = self.dual_output_gen.generate_toc_json(canonical_doc)
        figures_json = self.dual_output_gen.generate_figures_json(canonical_doc)

        multipage_count = sum(1 for tbl in logical_tables if tbl.is_multipage)

        diagnostics = {
            "extractor": "pdfplumber",
            "page_count": page_count,
            "raw_fragments_detected": len(raw_fragments),
            "logical_tables_consolidated": len(logical_tables),
            "multipage_tables_count": multipage_count,
            "text_blocks_count": len(all_text_blocks),
            "toc_detected": bool(toc is not None),
            "toc_pages": list(toc.source_pages) if toc else [],
            "toc_entries_count": len(toc.entries) if toc else 0,
            "toc_resolved_entries": sum(1 for e in toc.entries if e.resolution_status == "resolved") if toc else 0,
            "cover_detected": bool(len(cover_pages) > 0),
            "cover_pages": cover_pages,
            "figures_count": len(all_figures),
            "figures_with_caption": sum(1 for f in all_figures if f.caption),
            "embedded_figures": sum(1 for f in all_figures if f.extraction_method == "embedded_image"),
            "vector_figures": sum(1 for f in all_figures if f.extraction_method == "region_render"),
            "pages_without_text_layer": extraction_summary.get("pages_without_text_layer", []),
            "is_scanned_pdf": extraction_summary.get("is_scanned_pdf", False),
        }

        return ProcessingResult(
            canonical_document=canonical_doc,
            extended_markdown=extended_md,
            structured_tables=tables_json,
            logical_tables=logical_tables,
            page_count=page_count,
            table_count=len(logical_tables),
            multipage_table_count=multipage_count,
            diagnostics=diagnostics,
            structured_toc=toc_json,
            toc_entry_count=len(toc.entries) if toc else 0,
            structured_figures=figures_json,
            figure_count=len(all_figures),
        )
