"""
Extended Markdown Contract & Azure Document Intelligence Adapter.
Preserves complex tables with merged cells (HTML rowspan/colspan),
captions, page references, and heading hierarchies for high-fidelity RAG.
"""

import logging
import os
import re
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)


class ExtendedMarkdownDocument(BaseModel):
    """Canonical representation of an ingestion document conforming to Extended Markdown Contract."""
    doc_id: str
    source_filename: str
    page_count: int
    headings: List[Dict[str, Any]] = Field(default_factory=list)
    tables: List[Dict[str, Any]] = Field(default_factory=list)
    figures: List[Dict[str, Any]] = Field(default_factory=list)
    markdown_content: str
    parser_used: str  # "local_pdfplumber" | "azure_document_intelligence"
    parsing_cost_usd: float = 0.0
    parsing_latency_s: float = 0.0


class DocumentParser(ABC):
    """Abstract base class for document layout extraction engines."""

    @abstractmethod
    async def parse_document(self, file_path: str, doc_id: str) -> ExtendedMarkdownDocument:
        pass


class LocalDocumentParser(DocumentParser):
    """Local Document Parser using pdfplumber, segmentation, and table stitching."""

    async def parse_document(self, file_path: str, doc_id: str) -> ExtendedMarkdownDocument:
        import time
        t0 = time.perf_counter()
        from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline
        pipeline = PDFDocumentIntelligencePipeline()
        result = pipeline.process(file_path=file_path, doc_id=doc_id)
        dur = round(time.perf_counter() - t0, 3)

        return ExtendedMarkdownDocument(
            doc_id=doc_id,
            source_filename=os.path.basename(file_path),
            page_count=result.get("total_pages", 1),
            headings=result.get("headings", []),
            tables=result.get("tables", []),
            figures=result.get("figures", []),
            markdown_content=result.get("extended_markdown", ""),
            parser_used="local_pdfplumber",
            parsing_cost_usd=0.0,
            parsing_latency_s=dur,
        )


class AzureDocumentIntelligenceParser(DocumentParser):
    """
    Azure Document Intelligence Parser using prebuilt-layout model.
    Extracts high-fidelity Markdown with HTML tables preserving merged cells.
    """

    def __init__(self, endpoint: Optional[str] = None, api_key: Optional[str] = None):
        self.endpoint = endpoint or os.getenv("AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT")
        self.api_key = api_key or os.getenv("AZURE_DOCUMENT_INTELLIGENCE_KEY")

    async def parse_document(self, file_path: str, doc_id: str) -> ExtendedMarkdownDocument:
        import time
        t0 = time.perf_counter()

        if not self.endpoint or not self.api_key:
            logger.info("Azure Document Intelligence credentials missing; safely falling back to LocalDocumentParser.")
            fallback = LocalDocumentParser()
            res = await fallback.parse_document(file_path, doc_id)
            res.parser_used = "local_pdfplumber (fallback)"
            return res

        try:
            from azure.ai.documentintelligence.aio import DocumentIntelligenceClient
            from azure.core.credentials import AzureKeyCredential

            client = DocumentIntelligenceClient(endpoint=self.endpoint, credential=AzureKeyCredential(self.api_key))
            async with client:
                with open(file_path, "rb") as f:
                    poller = await client.begin_analyze_document(
                        "prebuilt-layout",
                        analyze_request=f,
                        output_content_format="markdown",
                        content_type="application/octet-stream",
                    )
                    result = await poller.result()

            dur = round(time.perf_counter() - t0, 3)
            page_count = len(result.pages) if result.pages else 1
            cost = page_count * 0.010  # $10.00 / 1000 pages = $0.01 / page

            return ExtendedMarkdownDocument(
                doc_id=doc_id,
                source_filename=os.path.basename(file_path),
                page_count=page_count,
                headings=[],
                tables=[t.as_dict() for t in (result.tables or [])],
                figures=[],
                markdown_content=result.content or "",
                parser_used="azure_document_intelligence",
                parsing_cost_usd=cost,
                parsing_latency_s=dur,
            )
        except Exception as e:
            logger.warning(f"Azure Document Intelligence parsing failed ({e}); falling back to LocalDocumentParser.")
            fallback = LocalDocumentParser()
            res = await fallback.parse_document(file_path, doc_id)
            res.parser_used = "local_pdfplumber (fallback)"
            return res


def get_document_parser(provider: str = "local") -> DocumentParser:
    """Factory function for resolving active document layout parser."""
    if provider.lower() == "azure":
        return AzureDocumentIntelligenceParser()
    return LocalDocumentParser()

