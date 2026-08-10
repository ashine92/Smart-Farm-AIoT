"""
Smart Farm AIoT Advanced RAG Package.
Provides Qdrant vector storage, BGE-M3 hybrid retrieval, structure-aware chunking,
parent-child relationships, and evidence-grounded aggregation.
"""

from app.rag.models import (
    ChunkPayload,
    RetrievalResult,
    SubQuery,
    Evidence,
    RAGContext,
    SparseVector,
    HybridEmbedding,
    VarietySpecificity,
    ChunkType,
)
from app.rag.errors import (
    RAGError,
    EmbeddingError,
    VectorStoreError,
    RerankerError,
    QueryDecompositionError,
    ChunkingError,
    DocumentParsingError,
    FallbackSearchError,
)

__all__ = [
    "ChunkPayload",
    "RetrievalResult",
    "SubQuery",
    "Evidence",
    "RAGContext",
    "SparseVector",
    "HybridEmbedding",
    "VarietySpecificity",
    "ChunkType",
    "RAGError",
    "EmbeddingError",
    "VectorStoreError",
    "RerankerError",
    "QueryDecompositionError",
    "ChunkingError",
    "DocumentParsingError",
    "FallbackSearchError",
]
