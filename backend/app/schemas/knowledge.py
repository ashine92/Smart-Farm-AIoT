"""
Schemas for Knowledge Base (RAG)
"""

from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid
from pydantic import BaseModel, Field, AliasChoices
from app.models.enums import EmbeddingStatus, KnowledgeSourceType


# --- Document Schemas ---

class KnowledgeDocumentBase(BaseModel):
    title: str = Field(..., max_length=255)
    source_type: KnowledgeSourceType
    description: Optional[str] = None
    metadata_: Dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("metadata_", "metadata_dict", "metadata"),
        serialization_alias="metadata",
    )
    project_id: Optional[uuid.UUID] = None



class KnowledgeDocumentCreate(KnowledgeDocumentBase):
    file_path: str


class KnowledgeChunkOut(BaseModel):
    id: uuid.UUID
    document_id: uuid.UUID
    chunk_index: int
    chunk_type: str
    parent_chunk_id: Optional[uuid.UUID] = None
    qdrant_point_id: str
    heading: Optional[str] = None
    section_path: List[str] = Field(default_factory=list)
    text_preview: str
    content_hash: str
    metadata_: Dict[str, Any] = Field(
        default_factory=dict,
        validation_alias=AliasChoices("metadata_", "metadata_dict", "metadata"),
        serialization_alias="metadata",
    )
    created_at: datetime

    class Config:
        from_attributes = True
        populate_by_name = True


class KnowledgeDocumentOut(KnowledgeDocumentBase):
    id: uuid.UUID
    content_hash: Optional[str]
    chunk_count: int
    embedding_status: EmbeddingStatus
    processing_version: Optional[str] = None
    embedding_model: Optional[str] = None
    chunker_version: Optional[str] = None
    parser_version: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True
        populate_by_name = True


# --- Project Schemas ---

class KnowledgeProjectBase(BaseModel):
    name: str = Field(..., max_length=255)
    description: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class KnowledgeProjectCreate(KnowledgeProjectBase):
    pass


class KnowledgeProjectOut(KnowledgeProjectBase):
    id: uuid.UUID
    created_by: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime
    documents: List[KnowledgeDocumentOut] = []

    class Config:
        from_attributes = True
