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
    TextBlock,
    TableFragment,
)
from .pdf_extractor import PDFPlumberExtractor, PDFValidationError
from .segmentation import TextTableSegmenter
from .table_stitching import MultiPageTableStitcher
from .reconstruction import DocumentReconstructor
from .dual_output import DualOutputGenerator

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


class PDFDocumentIntelligencePipeline:
    """
    Unified pipeline adapter replacing plain-text PDF extractors with
    full layout reconstruction and multi-page table awareness.
    """

    def __init__(
        self,
        table_strategy: str = "lines",
        continuation_threshold: float = 0.65,
    ):
        self.extractor = PDFPlumberExtractor(table_strategy=table_strategy)
        self.segmenter = TextTableSegmenter()
        self.stitcher = MultiPageTableStitcher(continuation_threshold=continuation_threshold)
        self.reconstructor = DocumentReconstructor()
        self.dual_output_gen = DualOutputGenerator()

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

        # Step 2: Segment TextBlocks with table bbox exclusion
        all_text_blocks: List[TextBlock] = []
        for page_data in page_data_list:
            p_num = page_data["page_number"]
            p_tables = [frag for frag in raw_fragments if frag.page_number == p_num]
            p_text_blocks = self.segmenter.segment_page(page_data, p_tables, doc_id)
            all_text_blocks.extend(p_text_blocks)

        # Step 3: Multi-Page Table Stitching
        logical_tables = self.stitcher.stitch_tables(
            fragments=raw_fragments,
            text_blocks=all_text_blocks,
            document_id=doc_id
        )

        # Step 4: Canonical Document Reconstruction
        canonical_doc = self.reconstructor.reconstruct(
            text_blocks=all_text_blocks,
            logical_tables=logical_tables,
            document_id=doc_id,
            source_file=file_path.name,
            page_count=page_count,
            title=title,
            metadata=metadata
        )

        # Step 5: Dual Output Generation
        extended_md, tables_json = self.dual_output_gen.generate(canonical_doc)

        multipage_count = sum(1 for tbl in logical_tables if tbl.is_multipage)

        diagnostics = {
            "extractor": "pdfplumber",
            "page_count": page_count,
            "raw_fragments_detected": len(raw_fragments),
            "logical_tables_consolidated": len(logical_tables),
            "multipage_tables_count": multipage_count,
            "text_blocks_count": len(all_text_blocks),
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
            diagnostics=diagnostics
        )
