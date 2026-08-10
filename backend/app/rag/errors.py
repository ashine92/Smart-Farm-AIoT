"""
Specific exception hierarchy for the Smart Farm AIoT RAG pipeline.
Enables fine-grained error handling, observability, and graceful fallbacks.
"""

from typing import Optional, Dict, Any


class RAGError(Exception):
    """Base exception for all RAG-related errors."""

    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}

    def __str__(self) -> str:
        if self.details:
            return f"{self.message} | Details: {self.details}"
        return self.message


class EmbeddingError(RAGError):
    """Raised when dense/sparse embedding generation fails."""
    pass


class VectorStoreError(RAGError):
    """Raised when Qdrant operations (upsert, search, delete) fail."""
    pass


class RerankerError(RAGError):
    """Raised when cross-encoder reranking fails."""
    pass


class QueryDecompositionError(RAGError):
    """Raised when query analysis or LLM decomposition fails."""
    pass


class ChunkingError(RAGError):
    """Raised when document structure parsing or chunking fails."""
    pass


class DocumentParsingError(RAGError):
    """Raised when reading or extracting text from a file fails."""
    pass


class FallbackSearchError(RAGError):
    """Raised when local BM25/keyword fallback search fails."""
    pass
