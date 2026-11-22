"""
Schemas for Knowledge Base (RAG)
"""

from typing import List, Optional, Dict, Any
from datetime import datetime, date
import uuid
from pydantic import BaseModel, Field, AliasChoices, computed_field
from app.models.enums import (
    EmbeddingStatus,
    KnowledgeSourceType,
    ApprovalStatus,
    PublicationStatus,
    DocumentType,
    TrustTier,
)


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

    # Versioning & Trust Tier fields
    supersedes_document_id: Optional[uuid.UUID] = None
    is_superseded: bool = False
    trust_tier: Optional[str] = TrustTier.SILVER_UNVERIFIED.value
    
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
    supersedes_document_id: Optional[uuid.UUID] = None
    is_superseded: Optional[bool] = None
    trust_tier: Optional[str] = None
    metadata_: Optional[Dict[str, Any]] = Field(
        None,
        validation_alias=AliasChoices("metadata_", "metadata_dict", "metadata"),
        serialization_alias="metadata",
    )
    project_id: Optional[uuid.UUID] = None


class KnowledgeBatchDeleteRequest(BaseModel):
    document_ids: List[uuid.UUID] = Field(..., min_length=1)


class KnowledgeBatchMoveRequest(BaseModel):
    document_ids: List[uuid.UUID] = Field(..., min_length=1)
    target_project_id: uuid.UUID


class KnowledgeBatchUploadFailedItem(BaseModel):
    filename: str
    reason: str


class KnowledgeBatchUploadResponse(BaseModel):
    uploaded: List[KnowledgeDocumentOut] = Field(default_factory=list)
    failed: List[KnowledgeBatchUploadFailedItem] = Field(default_factory=list)
    total_uploaded: int = 0
    total_failed: int = 0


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
    document_number: Optional[str] = None
    version: Optional[str] = None
    trust_tier: Optional[str] = TrustTier.GOLD_VERIFIED.value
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


class LlamaParseQuotaStatus(BaseModel):
    provider: str = "LlamaParse Cloud (v2 API)"
    has_api_key: bool
    enabled: bool
    billing_cycle: str = "Hàng tháng (Reset ngày 22)"
    monthly_credits_limit: int = 10000
    used_credits: int = 0
    remaining_credits: int = 10000
    estimated_pages_remaining: int = 3333
    used_pages: int = 0
    date: str
    daily_limit: int = 10000
    used_today: int = 0
    remaining_today: int = 10000
    percent_used: float = 0.0
    is_exhausted: bool = False
    tier: str = "cost_effective (3 credits/trang)"
    reset_time_utc: str = "Làm mới ngày 22 hàng tháng (22/12)"
    fallback_engine: str = "PDFDocumentIntelligence (Cục bộ)"
    tier_description: str = "Gói miễn phí: 10.000 credits/tháng (~3.333 trang)"


