"""
Local Fallback Search Service.
Lightweight offline BM25 / Keyword search used ONLY when Qdrant or embedding service is unavailable.
Does NOT import or load BGE-M3 model weights.
"""

import asyncio
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional

from app.rag.models import RetrievalResult
from app.rag.errors import FallbackSearchError

logger = logging.getLogger(__name__)


class LocalFallbackSearch:
    """Keyword & BM25 fallback engine scanning markdown files on disk."""

    def __init__(self, normalized_dir: Optional[Path] = None):
        if normalized_dir:
            self.normalized_dir = Path(normalized_dir)
        else:
            from app.core.config import settings
            candidates = [
                Path(settings.knowledge_base_dir) / "documents",
                Path(__file__).resolve().parent.parent.parent.parent.parent / "knowledge_base" / "documents",
                Path("knowledge_base/documents"),
                Path("../knowledge_base/documents"),
            ]
            self.normalized_dir = next((c for c in candidates if c.exists()), candidates[0])

    def _tokenize(self, text: str) -> List[str]:
        """Simple whitespace/punctuation tokenizer for fallback search."""
        cleaned = "".join(c.lower() if c.isalnum() else " " for c in text)
        return [w for w in cleaned.split() if len(w) > 1]

    def _search_sync(self, query: str, limit: int = 5, eligible_doc_ids: Optional[List[str]] = None) -> List[RetrievalResult]:
        """Synchronous BM25 or keyword matching across local eligible files."""
        if not self.normalized_dir.exists() or not eligible_doc_ids:
            logger.warning("No eligible docs or normalized_dir does not exist for fallback search.")
            return []

        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        doc_candidates = []
        for doc_id in eligible_doc_ids:
            file_path = self.normalized_dir / doc_id / "content.md"
            if not file_path.exists():
                continue
            try:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()

                # Score by token intersection count & frequency
                content_lower = content.lower()
                score = sum(content_lower.count(token) for token in query_tokens)

                if score > 0:
                    title = file_path.name
                    doc_candidates.append({
                        "file_path": str(file_path),
                        "filename": file_path.name,
                        "title": title,
                        "content": content[:1500],
                        "score": score
                    })
            except Exception as e:
                logger.debug("Failed to read %s during fallback search: %s", file_path, e)

        # Sort descending by score
        doc_candidates.sort(key=lambda x: x["score"], reverse=True)
        top_docs = doc_candidates[:limit]

        results = []
        for d in top_docs:
            results.append(
                RetrievalResult(
                    chunk_id=f"fallback_{d['filename']}",
                    text=d["content"],
                    score=min(1.0, d["score"] / 20.0),
                    retrieval_method="local_fallback",
                    doc_id=d["title"].replace(".md", ""),
                    title=d["title"],
                    filename=d["filename"],
                    section="Fallback Markdown Excerpt",
                    metadata={"is_fallback": True}
                )
            )

        return results

    async def search(self, query: str, limit: int = 5, eligible_doc_ids: Optional[List[str]] = None) -> List[RetrievalResult]:
        """Asynchronous execution of local fallback search."""
        try:
            return await asyncio.to_thread(self._search_sync, query, limit, eligible_doc_ids)
        except Exception as e:
            logger.error("Fallback search failed: %s", str(e), exc_info=True)
            raise FallbackSearchError(f"Local fallback search error: {e}") from e
