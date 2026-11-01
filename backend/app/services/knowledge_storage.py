"""
Knowledge Storage Service — manages file placement across two storage zones:

1. **Review Storage** (`storage/knowledge/review/{doc_id}/`)
   Staging area for uploaded/unreviewed documents.

2. **Shared Knowledge Base** (`knowledge_base/{doc_id}/`)
   Approved canonical artifacts available to all users via RAG.

This service is the ONLY place that moves files between zones.
"""

import os
import shutil
import logging
from pathlib import Path
from typing import Any, Tuple

from app.core.config import settings

logger = logging.getLogger(__name__)


def _resolve_review_dir() -> Path:
    """Resolve the review storage root, creating it if needed."""
    p = Path(settings.knowledge_review_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def _resolve_shared_dir() -> Path:
    """Resolve the shared knowledge base root, creating it if needed."""
    p = Path(settings.knowledge_base_dir).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_document_registry():
    """Returns a DocumentRegistry instance pointing to `knowledge_base/metadata/documents.jsonl`."""
    from app.rag.knowledge_base.registry import DocumentRegistry
    registry_path = _resolve_shared_dir() / "metadata" / "documents.jsonl"
    return DocumentRegistry(registry_path)


def sync_documents_registry() -> dict:
    """Synchronizes `knowledge_base/metadata/documents.jsonl` with `knowledge_base/documents/`."""
    registry = get_document_registry()
    docs_dir = _resolve_shared_dir() / "documents"
    return registry.sync_with_documents_directory(docs_dir)


# ── Review Storage ───────────────────────────────────────────────────────

def save_original_to_review(
    document_id: str,
    content_bytes: bytes,
    file_extension: str,
) -> str:
    """
    Save the uploaded original file into review storage.
    Returns the absolute path string.
    """
    doc_dir = _resolve_review_dir() / document_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    dest = doc_dir / f"original{file_extension}"
    dest.write_bytes(content_bytes)
    logger.info("Saved original to review: %s", dest)
    return str(dest)


def save_normalized_to_review(
    document_id: str,
    markdown_content: str,
) -> str:
    """
    Save the canonical normalized markdown into review storage.
    Returns the absolute path string.
    """
    doc_dir = _resolve_review_dir() / document_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    dest = doc_dir / "content.md"
    dest.write_text(markdown_content, encoding="utf-8")
    logger.info("Saved normalized markdown to review: %s", dest)
    return str(dest)


def save_tables_to_review(
    document_id: str,
    tables_data: Any,
) -> str:
    """
    Save the extracted structured tables JSON into review storage.
    Returns the absolute path string.
    """
    import json
    doc_dir = _resolve_review_dir() / document_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    dest = doc_dir / "tables.json"
    if isinstance(tables_data, str):
        dest.write_text(tables_data, encoding="utf-8")
    else:
        dest.write_text(json.dumps(tables_data, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved structured tables to review: %s", dest)
    return str(dest)


def save_toc_to_review(
    document_id: str,
    toc_data: Any,
) -> str:
    """
    Save the extracted structured TOC JSON into review storage.
    Returns the absolute path string.
    """
    import json
    doc_dir = _resolve_review_dir() / document_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    dest = doc_dir / "toc.json"
    if isinstance(toc_data, str):
        dest.write_text(toc_data, encoding="utf-8")
    else:
        dest.write_text(json.dumps(toc_data, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved structured TOC to review: %s", dest)
    return str(dest)


def save_figures_to_review(
    document_id: str,
    figures_data: Any,
) -> str:
    """
    Save the extracted structured figures JSON into review storage.
    Returns the absolute path string.
    """
    import json
    doc_dir = _resolve_review_dir() / document_id
    doc_dir.mkdir(parents=True, exist_ok=True)
    dest = doc_dir / "figures.json"
    if isinstance(figures_data, str):
        dest.write_text(figures_data, encoding="utf-8")
    else:
        dest.write_text(json.dumps(figures_data, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Saved structured figures to review: %s", dest)
    return str(dest)


# ── Shared Knowledge Base Promotion ──────────────────────────────────────

def promote_to_shared(
    document_id: str,
    original_path: str,
    normalized_path: str,
) -> Tuple[str, str]:
    """
    Copy approved artifacts from review storage into the shared knowledge base.

    Returns (shared_original_path, shared_content_path).
    Raises on failure so caller can record STORAGE_PROMOTION_FAILED.
    """
    shared_doc_dir = _resolve_shared_dir() / "documents" / document_id
    shared_doc_dir.mkdir(parents=True, exist_ok=True)

    src_original = Path(original_path)
    src_normalized = Path(normalized_path)

    if not src_original.exists():
        raise FileNotFoundError(f"Original file not found: {src_original}")
    if not src_normalized.exists():
        raise FileNotFoundError(f"Normalized markdown not found: {src_normalized}")

    # Destination filenames
    dest_original = shared_doc_dir / f"original{src_original.suffix}"
    dest_content = shared_doc_dir / "content.md"

    shutil.copy2(str(src_original), str(dest_original))
    shutil.copy2(str(src_normalized), str(dest_content))

    # Also promote tables.json if it exists in review dir
    src_tables = src_normalized.parent / "tables.json"
    if src_tables.exists():
        dest_tables = shared_doc_dir / "tables.json"
        shutil.copy2(str(src_tables), str(dest_tables))
        logger.info("Promoted tables.json for doc %s", document_id)

    # Also promote toc.json if it exists in review dir
    src_toc = src_normalized.parent / "toc.json"
    if src_toc.exists():
        dest_toc = shared_doc_dir / "toc.json"
        shutil.copy2(str(src_toc), str(dest_toc))
        logger.info("Promoted toc.json for doc %s", document_id)

    # Also promote figures.json if it exists in review dir
    src_figures = src_normalized.parent / "figures.json"
    if src_figures.exists():
        dest_figures = shared_doc_dir / "figures.json"
        shutil.copy2(str(src_figures), str(dest_figures))
        logger.info("Promoted figures.json for doc %s", document_id)

    # Also promote assets/ directory if it exists in review dir
    src_assets = src_normalized.parent / "assets"
    if src_assets.exists() and src_assets.is_dir():
        dest_assets = shared_doc_dir / "assets"
        if dest_assets.exists():
            shutil.rmtree(str(dest_assets), ignore_errors=True)
        shutil.copytree(str(src_assets), str(dest_assets))
        logger.info("Promoted assets directory for doc %s", document_id)

    # Verify copies
    if not dest_original.exists() or not dest_content.exists():
        raise IOError("File promotion verification failed: destination files missing after copy.")

    logger.info("Promoted document %s to shared KB: %s", document_id, shared_doc_dir)
    return str(dest_original), str(dest_content)


# ── Cleanup ──────────────────────────────────────────────────────────────

def remove_review_artifacts(document_id: str) -> None:
    """Remove review storage for a document (e.g. after delete)."""
    doc_dir = _resolve_review_dir() / document_id
    if doc_dir.exists():
        shutil.rmtree(str(doc_dir), ignore_errors=True)
        logger.info("Removed review artifacts: %s", doc_dir)


def remove_shared_artifacts(document_id: str) -> None:
    """Remove shared knowledge base artifacts for a document."""
    doc_dir = _resolve_shared_dir() / "documents" / document_id
    if doc_dir.exists():
        shutil.rmtree(str(doc_dir), ignore_errors=True)
        logger.info("Removed shared artifacts: %s", doc_dir)
