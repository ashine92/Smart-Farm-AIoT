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
    CanonicalDocument,
    EvidenceCell,
    BlockType,
    DataType,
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

__all__ = [
    "BoundingBox",
    "TextBlock",
    "TableCell",
    "TableFragment",
    "LogicalTable",
    "CanonicalDocument",
    "EvidenceCell",
    "BlockType",
    "DataType",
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
]
