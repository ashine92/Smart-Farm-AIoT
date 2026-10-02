"""
Knowledge Chunk Model – Tracks parent-child relations, structural headings, and Qdrant cross-references in PostgreSQL.
"""

from sqlalchemy import Integer, String, ForeignKey, JSON
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
import uuid
from typing import Optional, List

from app.models.base import BaseModel


class KnowledgeChunk(BaseModel):
    """A granular chunk linked to a KnowledgeDocument and indexed in Qdrant."""

    __tablename__ = "knowledge_chunks"

    document_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        comment="Sequential index of the chunk within the document"
    )
    chunk_type: Mapped[str] = mapped_column(
        String(20),
        default="section",
        nullable=False,
        comment="'section', 'parent', or 'child'"
    )
    parent_chunk_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("knowledge_chunks.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="References parent chunk if this is a child chunk"
    )
    qdrant_point_id: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        index=True,
        comment="Point UUID inside Qdrant vector collection"
    )
    heading: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
        comment="Section heading title"
    )
    section_path: Mapped[list] = mapped_column(
        JSON().with_variant(PG_JSONB, "postgresql"),
        default=list,
        nullable=False,
        comment="Breadcrumb list of markdown headers"
    )
    text_preview: Mapped[str] = mapped_column(
        String(300),
        default="",
        nullable=False,
        comment="First ~200 characters for metadata browsing"
    )
    content_hash: Mapped[str] = mapped_column(
        String(64),
        default="",
        nullable=False,
        comment="SHA-256 hash of chunk text"
    )
    metadata_: Mapped[dict] = mapped_column(
        "metadata",
        JSON().with_variant(PG_JSONB, "postgresql"),
        default=dict,
        nullable=False
    )

    # Relationships
    document: Mapped["KnowledgeDocument"] = relationship(  # noqa: F821
        "KnowledgeDocument",
        back_populates="chunks"
    )
    parent_chunk: Mapped[Optional["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk",
        remote_side="KnowledgeChunk.id",
        back_populates="child_chunks"
    )
    child_chunks: Mapped[List["KnowledgeChunk"]] = relationship(
        "KnowledgeChunk",
        back_populates="parent_chunk",
        cascade="all, delete-orphan"
    )
