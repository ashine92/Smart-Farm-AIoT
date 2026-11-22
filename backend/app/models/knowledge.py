"""
Knowledge document model – metadata for RAG-ingested documents.
"""

from typing import Optional, List
from datetime import datetime, date
from sqlalchemy import Integer, String, Text, ForeignKey, JSON, Boolean, DateTime, Date
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid

from app.models.base import BaseModel
from app.models.enums import (
    ApprovalStatus,
    EmbeddingStatus,
    KnowledgeSourceType,
    PublicationStatus,
    DocumentType,
    TrustTier,
)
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
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False,
        comment="Soft-delete flag",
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
    author_or_organization: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True,
    )
    publication_date: Mapped[Optional[date]] = mapped_column(
        Date, nullable=True,
    )
    document_type: Mapped[Optional[DocumentType]] = mapped_column(
        String(50), nullable=True,
    )
    publisher: Mapped[Optional[str]] = mapped_column(
        String(255), nullable=True,
    )
    document_number: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True,
    )
    version: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True,
    )
    language: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True,
    )
    source_url: Mapped[Optional[str]] = mapped_column(
        String(1024), nullable=True,
    )
    
    # New fields for Pipeline
    publication_status: Mapped[PublicationStatus] = mapped_column(
        String(30), default=PublicationStatus.DRAFT, nullable=False,
    )
    trust_tier: Mapped[str] = mapped_column(
        String(30), default=TrustTier.SILVER_UNVERIFIED.value, nullable=False,
        comment="GOLD_VERIFIED (audited) vs SILVER_UNVERIFIED (unverified/draft)",
    )
    supersedes_document_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("knowledge_documents.id", ondelete="SET NULL"), nullable=True,
        comment="ID of the older document that this document updates or replaces",
    )
    is_superseded: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False,
        comment="True when a newer approved document has replaced this version",
    )
    original_file_path: Mapped[Optional[str]] = mapped_column(
        String(512), nullable=True,
    )
    normalized_markdown_path: Mapped[Optional[str]] = mapped_column(
        String(512), nullable=True,
    )
    uploaded_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    reviewed_by_user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    review_note: Mapped[Optional[str]] = mapped_column(
        Text, nullable=True,
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    indexed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True,
    )
    error_code: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True,
    )
    error_message: Mapped[Optional[str]] = mapped_column(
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
