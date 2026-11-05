"""
Schemas for Knowledge Base (RAG)
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, date
import uuid
from pydantic import BaseModel, Field, AliasChoices, computed_field
from app.models.enums import EmbeddingStatus, KnowledgeSourceType, ApprovalStatus, PublicationStatus, DocumentType


# --- Document Schemas ---

class KnowledgeDocumentBase(BaseModel):
    title: str = Field(..., max_length=255)
    source_type: KnowledgeSourceType
    description: Optional[str] = None
    
    # Metadata fields
    author_or_organization: Optional[str] = Field(None, max_length=255)
    publication_date: Optional[date] = None
    document_type: Optional[DocumentType] = None
    publisher: Optional[str] = Field(None, max_length=255)
    document_number: Optional[str] = Field(None, max_length=100)
    version: Optional[str] = Field(None, max_length=50)
    language: Optional[str] = Field(None, max_length=20)
    source_url: Optional[str] = Field(None, max_length=1024)
    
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
    text: Optional[str] = None
    char_count: Optional[int] = None
    token_count: Optional[int] = None
    page: Optional[int] = None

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
    
    approval_status: ApprovalStatus
    publication_status: PublicationStatus
    original_file_path: Optional[str] = None
    normalized_markdown_path: Optional[str] = None
    
    uploaded_by_user_id: Optional[uuid.UUID] = None
    reviewed_by_user_id: Optional[uuid.UUID] = None
    reviewed_at: Optional[datetime] = None
    review_note: Optional[str] = None
    published_at: Optional[datetime] = None
    indexed_at: Optional[datetime] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None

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


class KnowledgeProjectUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=255)
    description: Optional[str] = None
    tags: Optional[List[str]] = None


class KnowledgeProjectOut(KnowledgeProjectBase):
    id: uuid.UUID
    created_by: Optional[uuid.UUID]
    created_at: datetime
    updated_at: datetime
    documents: List[KnowledgeDocumentOut] = []

    @computed_field
    def domain(self) -> str:
        if self.tags and len(self.tags) > 0 and isinstance(self.tags, list):
            return str(self.tags[0])
        return "agriculture"

    class Config:
        from_attributes = True

# --- Update and Search Schemas ---

class KnowledgeDocumentUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=255)
    author_or_organization: Optional[str] = Field(None, max_length=255)
    publication_date: Optional[date] = None
    document_type: Optional[DocumentType] = None
    publisher: Optional[str] = Field(None, max_length=255)
    document_number: Optional[str] = Field(None, max_length=100)
    version: Optional[str] = Field(None, max_length=50)
    language: Optional[str] = Field(None, max_length=20)
    source_url: Optional[str] = Field(None, max_length=1024)
    description: Optional[str] = None
    metadata_: Optional[Dict[str, Any]] = Field(
        None,
        validation_alias=AliasChoices("metadata_", "metadata_dict", "metadata"),
        serialization_alias="metadata",
    )
    project_id: Optional[uuid.UUID] = None


class KnowledgeSearchRequest(BaseModel):
    query: str
    top_k: int = 5
    project_ids: Optional[List[uuid.UUID]] = None


class KnowledgeSearchEvidence(BaseModel):
    chunk_id: str
    document_id: Optional[str] = None
    text: str
    score: float
    title: Optional[str] = None
    author_or_organization: Optional[str] = None
    publication_date: Optional[date] = None
    document_type: Optional[DocumentType] = None
    source_url: Optional[str] = None
    metadata_: Dict[str, Any] = Field(
        default_factory=dict,
        serialization_alias="metadata"
    )


class KnowledgeSearchResult(BaseModel):
    query: str
    has_sufficient_evidence: bool = True
    evidence: List[KnowledgeSearchEvidence]
    retrieval_metadata: Dict[str, Any] = Field(default_factory=dict)
