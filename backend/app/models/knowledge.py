"""
Knowledge document model – metadata for RAG-ingested documents.
"""

from sqlalchemy import Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel
from app.models.enums import EmbeddingStatus, KnowledgeSourceType


class KnowledgeDocument(BaseModel):
    """A document that has been (or will be) embedded for RAG retrieval."""

    __tablename__ = "knowledge_documents"

    title: Mapped[str] = mapped_column(
        String(255), nullable=False, index=True,
    )
    source_type: Mapped[KnowledgeSourceType] = mapped_column(
        String(30), nullable=False,
    )
    file_path: Mapped[str] = mapped_column(
        String(512), nullable=False,
        comment="Path to the original file on disk / object storage",
    )
    content_hash: Mapped[str] = mapped_column(
        String(64), nullable=True, unique=True,
        comment="SHA-256 hash to detect duplicate ingestion",
    )
    chunk_count: Mapped[int] = mapped_column(
        Integer, default=0, nullable=False,
        comment="Number of text chunks produced after splitting",
    )
    embedding_status: Mapped[EmbeddingStatus] = mapped_column(
        String(20), default=EmbeddingStatus.PENDING, nullable=False,
    )
    description: Mapped[str] = mapped_column(
        Text, nullable=True,
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSONB, default=dict, nullable=False,
        comment="Author, year, tags, language, etc.",
    )
