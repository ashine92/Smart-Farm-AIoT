"""
Fast, deterministic PDF Physical & Printed Page Resolver for RAG Citations.
Resolves 1-based physical PDF page numbers and distinct printed document page labels
without fabricating or guessing when a PDF is absent or text does not match.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# In-memory cache keyed by (resolved_path_str, mtime_ns) -> List[Dict[str, Any]]
_PDF_PAGE_CACHE: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
_MAX_CACHED_PDFS = 32

_PRINTED_PAGE_EDGE_PATTERNS = (
    re.compile(r"^(?:trang|page|tr\.?)\s*(\d{1,4}|[ivxlcdm]{1,6})\b", re.IGNORECASE),
    re.compile(r"^[-–—]?\s*(\d{1,4})\s*[-–—]?$"),
    re.compile(r"^\|\s*(\d{1,4})\s*\|$"),
)


def _normalize_for_match(text: str) -> str:
    if not text:
        return ""
    text = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", text)
    ascii_str = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").lower()
    # Strip markdown syntax and collapse whitespace
    ascii_str = re.sub(r"[#*`|_>\[\]\(\)\-~]+", " ", ascii_str)
    ascii_str = re.sub(r"\s+", " ", ascii_str).strip()
    return ascii_str


def _extract_printed_page_from_lines(lines: List[str]) -> Optional[str]:
    """Check header/footer lines (first 2 and last 2 non-empty lines) for an explicit printed page number."""
    non_empty = [ln.strip() for ln in lines if ln and ln.strip()]
    if len(non_empty) < 2:
        return None
    edge_candidates = [non_empty[0], non_empty[-1]]
    if len(non_empty) >= 4:
        edge_candidates.extend([non_empty[1], non_empty[-2]])

    for ln in edge_candidates:
        if len(ln) > 24:
            continue
        for pat in _PRINTED_PAGE_EDGE_PATTERNS:
            m = pat.match(ln)
            if m:
                val = m.group(1).strip()
                # Ignore 4-digit years like 2019, 2022, 2025, 2026 in headers/footers
                if val.isdigit() and 1990 <= int(val) <= 2100:
                    continue
                return val
    return None


def _load_pdf_pages_index(pdf_path: Path) -> List[Dict[str, Any]]:
    resolved = str(pdf_path.resolve())
    try:
        stat = pdf_path.stat()
        cache_key = (resolved, stat.st_mtime_ns)
    except OSError:
        return []

    if cache_key in _PDF_PAGE_CACHE:
        return _PDF_PAGE_CACHE[cache_key]

    pages_index: List[Dict[str, Any]] = []
    try:
        import fitz  # PyMuPDF

        with fitz.open(pdf_path) as doc:
            for idx in range(len(doc)):
                raw_text = doc[idx].get_text("text") or ""
                lines = raw_text.splitlines()
                norm_text = _normalize_for_match(raw_text)
                tokens = set(re.findall(r"[a-z0-9]{3,}", norm_text))
                printed_label = _extract_printed_page_from_lines(lines)
                pages_index.append({
                    "physical_page": idx + 1,
                    "printed_page": printed_label,
                    "norm_text": norm_text,
                    "tokens": tokens,
                })
    except Exception as e:
        logger.debug("PDF page index load skipped for %s: %s", pdf_path, e)
        return []

    if len(_PDF_PAGE_CACHE) >= _MAX_CACHED_PDFS:
        oldest_key = next(iter(_PDF_PAGE_CACHE))
        _PDF_PAGE_CACHE.pop(oldest_key, None)

    _PDF_PAGE_CACHE[cache_key] = pages_index
    return pages_index


def locate_document_pdf_path(
    doc_id: Optional[str],
    original_file_path: Optional[str] = None,
    file_path: Optional[str] = None,
) -> Optional[Path]:
    """Locate the physical original.pdf for a KnowledgeDocument across Docker & local paths."""
    candidates: List[Path] = []

    for raw_p in (original_file_path, file_path):
        if raw_p and str(raw_p).lower().endswith(".pdf"):
            p = Path(str(raw_p))
            candidates.append(p)
            if str(raw_p).startswith("/"):
                candidates.append(Path.cwd() / str(raw_p).lstrip("/"))
                candidates.append(Path.cwd().parent / str(raw_p).lstrip("/"))

    if doc_id:
        clean_id = str(doc_id).strip()
        kb_roots = [
            Path("/knowledge_base"),
            Path.cwd() / "knowledge_base",
            Path.cwd().parent / "knowledge_base",
            Path(__file__).resolve().parents[3] / "knowledge_base",
        ]
        for root in kb_roots:
            candidates.append(root / "documents" / clean_id / "original.pdf")
        candidates.append(Path(f"/app/storage/knowledge/review/{clean_id}/original.pdf"))

    for cand in candidates:
        try:
            if cand.exists() and cand.is_file() and cand.suffix.lower() == ".pdf":
                return cand
        except OSError:
            continue
    return None


def resolve_chunk_pdf_pages(
    chunk_text: str,
    pdf_path: Optional[Path],
    existing_physical_page: Optional[int] = None,
    existing_printed_page: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Resolve `(physical_page, printed_page)` for a retrieved chunk.
    - Respects existing validated page numbers if already stored in chunk metadata.
    - Otherwise matches chunk content deterministically against `pdf_path` pages.
    - Returns `None` fields safely when no PDF exists or text is scanned without OCR text layer.
    """
    phys = existing_physical_page
    printed = existing_printed_page

<<<<<<< HEAD
    if phys is not None:
=======
    if phys is not None and pdf_path is None:
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
        if printed is not None and str(printed).strip() == str(phys):
            printed = None
        return {"physical_page": int(phys), "printed_page": printed}

    if not pdf_path or not chunk_text:
        if printed is not None and phys is not None and str(printed).strip() == str(phys):
            printed = None
        return {
            "physical_page": int(phys) if phys is not None else None,
            "printed_page": printed,
        }

    pages_index = _load_pdf_pages_index(pdf_path)
    if not pages_index:
        return {
            "physical_page": int(phys) if phys is not None else None,
            "printed_page": printed,
        }

    # If physical_page is already known, still check if printed_page differs on that page
    if phys is not None and 1 <= int(phys) <= len(pages_index):
        page_entry = pages_index[int(phys) - 1]
        detected_printed = printed or page_entry.get("printed_page")
        if detected_printed is not None and str(detected_printed).strip() == str(phys):
            detected_printed = None
        return {
            "physical_page": int(phys),
            "printed_page": detected_printed,
        }

    # Strip synthetic breadcrumb header `### Path > To > Section` added by chunker before matching
    body_lines = []
    for idx, ln in enumerate(chunk_text.splitlines()):
        if idx == 0 and ln.strip().startswith("### ") and " > " in ln:
            continue
        body_lines.append(ln)
    clean_body = "\n".join(body_lines).strip() or chunk_text

    norm_chunk = _normalize_for_match(clean_body)
    if len(norm_chunk) < 16:
        return {"physical_page": None, "printed_page": None}

    # 1. Exact substring probe using distinctive 45-char slices from the chunk
    probe_slices: List[str] = []
    for offset in (0, len(norm_chunk) // 3, (len(norm_chunk) * 2) // 3):
        seg = norm_chunk[offset : offset + 48].strip()
        if len(seg) >= 24:
            probe_slices.append(seg)

    for probe in probe_slices:
        for p_entry in pages_index:
            if probe in p_entry["norm_text"]:
                p_num = p_entry["physical_page"]
                p_printed = p_entry.get("printed_page")
                if p_printed is not None and str(p_printed).strip() == str(p_num):
                    p_printed = None
                return {"physical_page": p_num, "printed_page": p_printed}

    # 2. High-confidence token + 4-gram overlap for OCR/normalized text variations
    chunk_words = re.findall(r"[a-z0-9]{3,}", norm_chunk)
    if len(chunk_words) < 4:
        return {"physical_page": None, "printed_page": None}

    chunk_token_set = set(chunk_words)
    chunk_4grams = {
        " ".join(chunk_words[i : i + 4])
        for i in range(0, max(1, len(chunk_words) - 3), 2)
    }

    best_score = 0.0
    best_entry: Optional[Dict[str, Any]] = None

    for p_entry in pages_index:
        p_tokens = p_entry["tokens"]
        if not p_tokens:
            continue
        tok_overlap = len(chunk_token_set & p_tokens) / max(len(chunk_token_set), 1)
        if tok_overlap < 0.45:
            continue
        ngram_hits = sum(1 for ng in chunk_4grams if ng and ng in p_entry["norm_text"])
        ngram_ratio = ngram_hits / max(len(chunk_4grams), 1)
        combined = (tok_overlap * 0.65) + (ngram_ratio * 0.35)
        if combined > best_score:
            best_score = combined
            best_entry = p_entry

    if best_entry and best_score >= 0.48:
        p_num = best_entry["physical_page"]
        p_printed = best_entry.get("printed_page")
        if p_printed is not None and str(p_printed).strip() == str(p_num):
            p_printed = None
        return {"physical_page": p_num, "printed_page": p_printed}

    return {"physical_page": None, "printed_page": None}
<<<<<<< HEAD

_pending_page_resolution = None

async def resolve_chunk_pdf_pages_async(**kwargs):
    """Keep expensive PDF indexing off the event loop, with one bounded worker."""
    import asyncio
    from app.rag.timing import remaining
    global _pending_page_resolution
    # Ingestion metadata already supplies a physical page. Respect it directly.
    if kwargs.get("existing_physical_page") is not None or not kwargs.get("pdf_path"):
        return resolve_chunk_pdf_pages(**kwargs)
    budget=remaining()
    if _pending_page_resolution is not None and not _pending_page_resolution.done():
        return {"physical_page":None,"printed_page":kwargs.get("existing_printed_page"),"resolution_status":"worker_busy"}
    if budget is not None and budget<=0:
        return {"physical_page":None,"printed_page":kwargs.get("existing_printed_page"),"resolution_status":"budget_exhausted"}
    _pending_page_resolution=asyncio.create_task(asyncio.to_thread(resolve_chunk_pdf_pages,**kwargs))
    _pending_page_resolution.add_done_callback(lambda task:None if task.cancelled() else task.exception())
    try:
        return await asyncio.wait_for(asyncio.shield(_pending_page_resolution),
                                      timeout=budget*.5 if budget is not None else None)
    except TimeoutError:
        return {"physical_page":None,"printed_page":kwargs.get("existing_printed_page"),"resolution_status":"timeout"}
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
