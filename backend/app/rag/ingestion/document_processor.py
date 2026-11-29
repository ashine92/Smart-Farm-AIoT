"""
Document Processor for Smart Farm AIoT.
Handles multi-format parsing (Markdown, PDF, Text) and domain-specific agronomic metadata extraction.
"""

import hashlib
import logging
from pathlib import Path
from typing import Dict, Any, Optional
from pydantic import BaseModel, Field

from app.core.config import settings
from app.rag.models import VarietySpecificity
from app.rag.errors import DocumentParsingError

logger = logging.getLogger(__name__)


class ParsedDocument(BaseModel):
    """Container for parsed text content and extracted domain metadata."""
    filename: str
    file_path: str
    text: str
    content_hash: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    processing_version: str = "1.0"


class DocumentProcessor:
    """Document parser and domain metadata extractor."""

    PARSER_VERSION = "llamaparse-v2"
    CHUNKER_VERSION = "structure-aware-v1"

    def __init__(self, embedding_model: Optional[str] = None):
        self.embedding_model = embedding_model or settings.embedding_model

    def get_processing_version(self) -> str:
        """Returns composite version identifier for re-index detection."""
        return f"{self.embedding_model}:{self.CHUNKER_VERSION}:{self.PARSER_VERSION}"

    def parse_file(self, file_path: Path) -> ParsedDocument:
        """Parses a local file (Markdown, PDF, TXT) and returns structured ParsedDocument."""
        if not file_path.exists():
            raise DocumentParsingError(f"File not found: {file_path}")

        filename = file_path.name
        suffix = file_path.suffix.lower()

        try:
            if suffix in [".md", ".txt", ".json"]:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
            elif suffix == ".pdf":
                text = self._extract_pdf(file_path)
            elif suffix in [".docx", ".doc"]:
                text = self._extract_docx(file_path)
            else:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    text = f.read()
        except Exception as e:
            logger.error("Failed to parse file %s: %s", file_path, str(e), exc_info=True)
            raise DocumentParsingError(f"Error parsing {filename}: {e}") from e

        frontmatter_metadata = {}
        if text.startswith("---"):
            import yaml
            parts = text.split("---", 2)
            if len(parts) >= 3:
                try:
                    frontmatter_metadata = yaml.safe_load(parts[1]) or {}
                    text = parts[2].strip()
                except Exception as e:
                    logger.warning("Failed to parse YAML frontmatter in %s: %s", filename, e)

        content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
        metadata = self.extract_metadata(text, filename, str(file_path.parent.name))
        
        # Attach structured tables, structured TOC, and diagnostics if extracted by Document Intelligence
        if hasattr(self, "_last_extracted_tables") and self._last_extracted_tables:
            metadata["tables"] = self._last_extracted_tables
            self._last_extracted_tables = None
        if hasattr(self, "_last_extracted_toc") and self._last_extracted_toc:
            metadata["toc"] = self._last_extracted_toc
            self._last_extracted_toc = None
        if hasattr(self, "_last_extracted_figures") and self._last_extracted_figures:
            metadata["figures"] = self._last_extracted_figures
            self._last_extracted_figures = None
        if hasattr(self, "_last_diagnostics") and self._last_diagnostics:
            metadata["document_intelligence"] = self._last_diagnostics
            self._last_diagnostics = None

        # Merge frontmatter metadata (supports both flat frontmatter and nested `source:`/`applicability:` blocks)
        if frontmatter_metadata and isinstance(frontmatter_metadata, dict):
            source_info = frontmatter_metadata.get("source") if isinstance(frontmatter_metadata.get("source"), dict) else {}
            app_info = frontmatter_metadata.get("applicability") if isinstance(frontmatter_metadata.get("applicability"), dict) else {}

            if frontmatter_metadata.get("evidence_level") is not None:
                metadata["evidence_level"] = frontmatter_metadata.get("evidence_level")

            fm_title = source_info.get("title") or frontmatter_metadata.get("title")
            fm_org = (
                source_info.get("organization")
                or frontmatter_metadata.get("author")
                or frontmatter_metadata.get("organization")
                or frontmatter_metadata.get("publisher")
            )
            fm_pub_date = frontmatter_metadata.get("publication_date") or source_info.get("publication_date")
            fm_year = source_info.get("year") or frontmatter_metadata.get("year")
            if not fm_year and fm_pub_date:
                pub_str = str(fm_pub_date).strip()
                if len(pub_str) >= 4 and pub_str[:4].isdigit():
                    fm_year = int(pub_str[:4])

            if fm_title:
                metadata["source_title"] = str(fm_title).strip()
                metadata.setdefault("title", str(fm_title).strip())
            if fm_org:
                metadata["source_organization"] = str(fm_org).strip()
                metadata["author_or_organization"] = str(fm_org).strip()
            if source_info.get("source_type") or frontmatter_metadata.get("document_type"):
                metadata["source_type"] = source_info.get("source_type") or frontmatter_metadata.get("document_type")
            if fm_year:
                metadata["source_year"] = fm_year
            if fm_pub_date:
                metadata["publication_date"] = str(fm_pub_date).strip()
            if source_info.get("url") or frontmatter_metadata.get("source_url"):
                metadata["source_url"] = source_info.get("url") or frontmatter_metadata.get("source_url")
            if frontmatter_metadata.get("document_number"):
                metadata["document_number"] = str(frontmatter_metadata.get("document_number")).strip()

            metadata["crop"] = frontmatter_metadata.get("crop", metadata.get("crop"))
            metadata["cultivar"] = frontmatter_metadata.get("cultivar", metadata.get("cultivar"))

            metadata["region"] = app_info.get("region", metadata.get("region"))
            if app_info.get("production_system"):
                metadata["production_system"] = app_info.get("production_system")

        return ParsedDocument(
            filename=filename,
            file_path=str(file_path),
            text=text,
            content_hash=content_hash,
            metadata=metadata,
            processing_version=self.get_processing_version()
        )

    def _extract_pdf(self, file_path: Path) -> str:
        """
        Smart Multi-Tier PDF Extractor:
        - Fast pre-flight inspection with PyMuPDF (fitz) to detect page count and native text vs scanned image PDF.
        - Large native-text PDFs (> 60 pages, e.g. 279-page TT75-2025): fast PyMuPDF page-aware Markdown extraction
          to prevent pdfplumber OOM crashes and save LlamaCloud credits.
        - Scanned PDFs or medium complex PDFs (<= 60 pages): LlamaParse Cloud v2 API (with OCR & table reconstruction).
        - Local Fallback: PDFDocumentIntelligencePipeline (<= 60 pages) or PyMuPDF.
        """
        page_count = 0
        sample_text_chars = 0
        try:
            import fitz
            with fitz.open(file_path) as pdf_doc:
                page_count = len(pdf_doc)
                sample_pages = min(5, page_count)
                for i in range(sample_pages):
                    sample_text_chars += len(pdf_doc[i].get_text().strip())
        except Exception as e:
            logger.debug("Pre-flight fitz inspection failed for %s: %s", file_path.name, e)

        is_scanned_pdf = (page_count > 0 and sample_text_chars < 50)
        is_large_native_pdf = (page_count > 60 and not is_scanned_pdf)

        # Tier 0: Large Native-Text PDF (> 60 pages with embedded text layer, e.g. 279-page legal annexes)
        # Prevents pdfplumber OOM crash and avoids burning 800+ LlamaCloud credits on plain text pages.
        if is_large_native_pdf:
            try:
                import fitz
                logger.info(
                    "Large native-text PDF detected (%s, %d pages). Using fast PyMuPDF structured extraction.",
                    file_path.name,
                    page_count,
                )
                doc = fitz.open(file_path)
                pages_md = []
                toc_list = doc.get_toc() or []
                for idx in range(len(doc)):
                    p_text = doc[idx].get_text("text").strip()
                    if p_text:
                        pages_md.append(f"<!-- page: {idx + 1} -->\n{p_text}")
                doc.close()
                self._last_extracted_tables = None
                self._last_extracted_toc = (
                    {"entries": [{"level": t[0], "title": t[1], "page": t[2]} for t in toc_list]}
                    if toc_list else None
                )
                self._last_extracted_figures = None
                self._last_diagnostics = {
                    "parser": "pymupdf_large_document",
                    "page_count": page_count,
                }
                return "\n\n".join(pages_md)
            except Exception as fitz_err:
                logger.warning("Fast PyMuPDF extraction failed for %s: %s", file_path.name, fitz_err)

        # 1. Primary SOTA Cloud Parser: LlamaParse (Handles scanned PDFs via Cloud OCR & complex tables)
        if getattr(settings, "use_llama_parse", True) and getattr(settings, "llama_cloud_api_key", None):
            try:
                from app.rag.ingestion.llama_parser import LlamaParseAdapter
                llama_parser = LlamaParseAdapter()
                cloud_markdown = llama_parser.parse_pdf_to_markdown(file_path)
                if cloud_markdown:
                    # Only run auxiliary local pdfplumber table/TOC extraction on small/medium native-text PDFs (<= 40 pages)
                    if not is_scanned_pdf and 0 < page_count <= 40:
                        try:
                            from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline
                            di_res = PDFDocumentIntelligencePipeline().process_pdf(file_path)
                            self._last_extracted_tables = di_res.structured_tables
                            self._last_extracted_toc = di_res.structured_toc
                            self._last_extracted_figures = di_res.structured_figures
                        except Exception as di_err:
                            logger.debug("Auxiliary structured table/TOC extraction skipped: %s", di_err)
                            self._last_extracted_tables = None
                            self._last_extracted_toc = None
                            self._last_extracted_figures = None
                    else:
                        self._last_extracted_tables = None
                        self._last_extracted_toc = None
                        self._last_extracted_figures = None
                    self._last_diagnostics = {"parser": "llama_parse_cloud", "page_count": page_count, "is_scanned": is_scanned_pdf}
                    logger.info("LlamaParse Cloud extracted high-fidelity Markdown for %s (%d pages)", file_path.name, page_count)
                    return cloud_markdown
            except Exception as e:
                logger.warning("LlamaParse Cloud failed for %s: %s. Falling back to local pipeline.", file_path.name, e)

        # 2. Local fallback 1: PDFDocumentIntelligencePipeline (pdfplumber local - skip if scanned or > 60 pages)
        if not is_scanned_pdf and (page_count == 0 or page_count <= 60):
            try:
                from app.rag.document_intelligence.pipeline_adapter import PDFDocumentIntelligencePipeline
                pipeline = PDFDocumentIntelligencePipeline()
                result = pipeline.process_pdf(file_path)
                self._last_extracted_tables = result.structured_tables
                self._last_extracted_toc = result.structured_toc
                self._last_extracted_figures = result.structured_figures
                self._last_diagnostics = result.diagnostics
                logger.info(
                    "PDFDocumentIntelligencePipeline extracted %d tables, %d figures across %d pages (TOC detected: %s) for %s",
                    result.table_count,
                    result.figure_count,
                    result.page_count,
                    bool(result.structured_toc),
                    file_path.name,
                )
                if result.extended_markdown and result.extended_markdown.strip():
                    return result.extended_markdown
            except Exception as e:
                logger.warning("PDFDocumentIntelligencePipeline failed on %s: %s. Falling back to Docling/PyMuPDF.", file_path, e)
                self._last_extracted_tables = None
                self._last_extracted_toc = None
                self._last_extracted_figures = None
                self._last_diagnostics = None

        # 3. Local fallback 2: Docling or PyMuPDF (fitz)
        try:
            from docling.document_converter import DocumentConverter
            converter = DocumentConverter()
            result = converter.convert(str(file_path))
            return result.document.export_to_markdown()
        except ImportError:
            logger.warning("Docling not installed, falling back to PyMuPDF (fitz) for PDF %s", file_path)
            try:
                import fitz  # PyMuPDF
                doc = fitz.open(file_path)
                pages_text = []
                for page_num in range(len(doc)):
                    page = doc[page_num]
                    p_txt = page.get_text().strip()
                    if p_txt:
                        pages_text.append(f"<!-- page: {page_num + 1} -->\n{p_txt}")
                doc.close()
                return "\n\n".join(pages_text)
            except ImportError:
                logger.warning("PyMuPDF (fitz) not installed. Unable to parse PDF %s", file_path)
                raise DocumentParsingError(f"Docling or PyMuPDF required for PDF parsing: {file_path}")
            except Exception as e:
                raise DocumentParsingError(f"PDF extraction error for {file_path}: {e}") from e
        except Exception as e:
            raise DocumentParsingError(f"Docling extraction error for {file_path}: {e}") from e

    def _extract_docx(self, file_path: Path) -> str:
        """Extracts text from DOCX using Docling (to Markdown), fallback to python-docx."""
        try:
            from docling.document_converter import DocumentConverter
            converter = DocumentConverter()
            result = converter.convert(str(file_path))
            return result.document.export_to_markdown()
        except ImportError:
            logger.warning("Docling not installed, falling back to python-docx for DOCX %s", file_path)
            try:
                import docx
                doc = docx.Document(file_path)
                full_text = []
                for para in doc.paragraphs:
                    full_text.append(para.text)
                return "\n".join(full_text)
            except ImportError:
                logger.warning("python-docx not installed. Unable to parse DOCX %s", file_path)
                raise DocumentParsingError(f"Docling or python-docx required for DOCX parsing: {file_path}")
            except Exception as e:
                raise DocumentParsingError(f"python-docx extraction error for {file_path}: {e}") from e
        except Exception as e:
            raise DocumentParsingError(f"Docling extraction error for {file_path}: {e}") from e

    def extract_metadata(self, text: str, filename: str, folder_name: str) -> Dict[str, Any]:
        """Infers domain-specific agronomy metadata from document content and folder context."""
        text_lower = text.lower()
        fn_lower = filename.lower()
        folder_lower = folder_name.lower()

        # 1. Topic Identification
        topic = "general"
        if "fertilizer" in folder_lower or "phan" in fn_lower or "dinh_duong" in text_lower:
            topic = "fertilizer"
        elif "irrigation" in folder_lower or "tuoi" in fn_lower or "nuoc" in text_lower:
            topic = "irrigation"
        elif "disease" in folder_lower or "benh" in fn_lower or "heo_do" in text_lower or "pmwav" in text_lower:
            topic = "diseases"
        elif "pest" in folder_lower or "sau" in fn_lower or "rep_sap" in text_lower:
            topic = "pest_management"
        elif "cultivation" in folder_lower or "canh_tac" in fn_lower or "quy_trinh" in text_lower:
            topic = "cultivation"
        elif "regulation" in folder_lower or "standard" in folder_lower or "gap" in text_lower:
            topic = "regulations"

        # 2. Crop Detection
        crop = "pineapple"
        if "lettuce" in folder_lower or "xa_lach" in text_lower or "lettuce" in text_lower:
            crop = "lettuce"
        elif "tomato" in text_lower or "ca_chua" in text_lower:
            crop = "tomato"

        # 3. Cultivar & Specificity Assessment
        cultivar = None
        if "md2" in text_lower or "md2" in fn_lower or "md-2" in text_lower:
            cultivar = "MD2"
            specificity = VarietySpecificity.MD2_SPECIFIC.value
        elif "queen" in text_lower:
            cultivar = "Queen"
            specificity = VarietySpecificity.GENERAL_PINEAPPLE.value
        elif "cayenne" in text_lower:
            cultivar = "Cayenne"
            specificity = VarietySpecificity.GENERAL_PINEAPPLE.value
        elif crop == "pineapple":
            specificity = VarietySpecificity.GENERAL_PINEAPPLE.value
        else:
            specificity = VarietySpecificity.GENERAL_CROP.value

        # 4. Growth Stage Detection
        growth_stage = None
        if "ra hoa" in text_lower or "flower" in text_lower or "induction" in text_lower:
            growth_stage = "flowering"
        elif "nuôi quả" in text_lower or "thu hoạch" in text_lower or "harvest" in text_lower:
            growth_stage = "harvest"
        elif "cắm chồi" in text_lower or "lên líp" in text_lower or "chuẩn bị đất" in text_lower:
            growth_stage = "planting"

        # 5. Language Detection
        language = "vi"
        if "the " in text_lower and " agricultural " in text_lower and "and " in text_lower:
            language = "en"

        return {
            "topic": topic,
            "crop": crop,
            "cultivar": cultivar,
            "variety_specificity": specificity,
            "growth_stage": growth_stage,
            "region": "Vietnam",
            "language": language,
            "processing_version": self.get_processing_version(),
            "embedding_model": self.embedding_model,
            "chunker_version": self.CHUNKER_VERSION,
            "parser_version": self.PARSER_VERSION
        }
