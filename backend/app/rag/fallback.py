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

    def __init__(self, knowledge_base_dir: Optional[Path] = None):
        if knowledge_base_dir:
            self.kb_dir = knowledge_base_dir
        else:
            # Check Docker container mount first, then repo-relative path
            docker_path = Path("/knowledge_base")
            if docker_path.exists() and docker_path.is_dir():
                self.kb_dir = docker_path
            else:
                backend_dir = Path(__file__).resolve().parent.parent.parent
                self.kb_dir = backend_dir.parent / "knowledge_base"

    def _tokenize(self, text: str) -> List[str]:
        """Simple whitespace/punctuation tokenizer for fallback search."""
        cleaned = "".join(c.lower() if c.isalnum() else " " for c in text)
        return [w for w in cleaned.split() if len(w) > 1]

    def _search_sync(self, query: str, limit: int = 5) -> List[RetrievalResult]:
        """Synchronous BM25 or keyword matching across local files."""
        if not self.kb_dir.exists():
            logger.warning("Knowledge base directory %s does not exist for fallback search.", self.kb_dir)
            return []

        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []

        doc_candidates = []
        for file_path in self.kb_dir.rglob("*.md"):
            try:
                with open(file_path, "r", encoding="utf-8", errors="replace") as f:
                    content = f.read()

                # Score by token intersection count & frequency
                content_lower = content.lower()
                score = sum(content_lower.count(token) for token in query_tokens)

                if score > 0:
                    title = file_path.stem.replace("_", " ").title()
                    doc_candidates.append({
                        "file_path": str(file_path),
                        "filename": file_path.name,
                        "title": title,
                        "content": content[:1500],  # excerpt
                        "score": float(score)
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
                    retrieval_method="bm25_fallback",
                    doc_id=f"fallback_{d['filename']}",
                    title=d["title"],
                    filename=d["filename"],
                    section="Fallback Markdown Excerpt",
                    metadata={"is_fallback": True}
                )
            )

        return results

    async def search(self, query: str, limit: int = 5) -> List[RetrievalResult]:
        """Asynchronous execution of local fallback search."""
        try:
            return await asyncio.to_thread(self._search_sync, query, limit)
        except Exception as e:
            logger.error("Fallback search failed: %s", str(e), exc_info=True)
            raise FallbackSearchError(f"Local fallback search error: {e}") from e
