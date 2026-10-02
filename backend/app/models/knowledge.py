"""
Knowledge document model – metadata for RAG-ingested documents.
"""

from typing import Optional, List
from sqlalchemy import Integer, String, Text, ForeignKey, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid

from app.models.base import BaseModel
from app.models.enums import ApprovalStatus, EmbeddingStatus, KnowledgeSourceType
from app.models.knowledge_chunk import KnowledgeChunk


class KnowledgeProject(BaseModel):
    """A project containing multiple knowledge documents."""

    __tablename__ = "knowledge_projects"

    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=True)
    tags: Mapped[dict] = mapped_column(JSON().with_variant(PG_JSONB, "postgresql"), default=list, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    documents: Mapped[list["KnowledgeDocument"]] = relationship(
        "KnowledgeDocument",
        back_populates="project",
        cascade="all, delete-orphan",
    )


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
    approval_status: Mapped[ApprovalStatus] = mapped_column(
        String(30), default=ApprovalStatus.DRAFT, nullable=False,
        comment="Content approval lifecycle, separate from embedding processing",
    )
    processing_version: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True,
        comment="Version tag of embedding_model + chunker + parser",
    )
    embedding_model: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True,
        comment="Name of model used for embedding (e.g. BAAI/bge-m3)",
    )
    chunker_version: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True,
        comment="Strategy/version of chunking algorithm",
    )
    parser_version: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True,
        comment="Parser logic version",
    )
    description: Mapped[str] = mapped_column(
        Text, nullable=True,
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata", JSON().with_variant(PG_JSONB, "postgresql"), default=dict, nullable=False,
        comment="Author, year, tags, language, etc.",
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_projects.id", ondelete="CASCADE"), nullable=True, index=True
    )

    project: Mapped["KnowledgeProject"] = relationship("KnowledgeProject", back_populates="documents")
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk",
        back_populates="document",
        cascade="all, delete-orphan"
    )
