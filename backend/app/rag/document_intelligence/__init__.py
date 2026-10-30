"""
Document Intelligence Module for Smart Farm AIoT.
Handles PDF document reconstruction, multi-page table stitching,
structured table JSON generation, and table-aware QA.
"""

from .models import (
    BoundingBox,
    TextBlock,
    TableCell,
    TableFragment,
    LogicalTable,
    LogicalFigure,
    CanonicalDocument,
    EvidenceCell,
    BlockType,
    DataType,
    TOCEntry,
    TableOfContents,
)
from .pdf_extractor import PDFPlumberExtractor, PDFValidationError
from .segmentation import TextTableSegmenter
from .table_stitching import MultiPageTableStitcher
from .reconstruction import DocumentReconstructor
from .dual_output import DualOutputGenerator
from .numeric_parser import NumericParser
from .table_qa_engine import TableQAEngine
from .citation_manager import TableCitationManager
from .pipeline_adapter import PDFDocumentIntelligencePipeline, ProcessingResult
from .figure_extractor import FigureExtractor
from .toc_extractor import (
    TOCDetector,
    TOCEntryReconstructor,
    TOCHierarchyBuilder,
    TOCPageResolver,
    TOCPipeline,
)
from .layout_analyzer import PageType, CoverPageDetector

__all__ = [
    "BoundingBox",
    "TextBlock",
    "TableCell",
    "TableFragment",
    "LogicalTable",
    "LogicalFigure",
    "CanonicalDocument",
    "EvidenceCell",
    "BlockType",
    "DataType",
    "TOCEntry",
    "TableOfContents",
    "FigureExtractor",
    "PDFPlumberExtractor",
    "PDFValidationError",
    "TextTableSegmenter",
    "MultiPageTableStitcher",
    "DocumentReconstructor",
    "DualOutputGenerator",
    "NumericParser",
    "TableQAEngine",
    "TableCitationManager",
    "PDFDocumentIntelligencePipeline",
    "ProcessingResult",
    "TOCDetector",
    "TOCEntryReconstructor",
    "TOCHierarchyBuilder",
    "TOCPageResolver",
    "TOCPipeline",
    "PageType",
    "CoverPageDetector",
]

