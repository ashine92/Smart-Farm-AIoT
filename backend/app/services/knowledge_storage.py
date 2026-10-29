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
