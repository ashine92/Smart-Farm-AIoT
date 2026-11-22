"""
Pydantic data models and schemas for Smart Farm AIoT RAG pipeline.
Defines payloads, retrieval results, provenance structures, and LLM context envelopes.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from enum import Enum


class VarietySpecificity(str, Enum):
    """Specificity level of pineapple agronomy knowledge."""
    MD2_SPECIFIC = "MD2_SPECIFIC"
    GENERAL_PINEAPPLE = "GENERAL_PINEAPPLE"
    GENERAL_CROP = "GENERAL_CROP"


class ChunkType(str, Enum):
    """Structural type of chunk in hierarchical indexing."""
    SECTION = "section"
    PARENT = "parent"
    CHILD = "child"
    TABLE = "table"
    TABLE_ROW = "table_row"
    TOC = "toc"
    FIGURE = "figure"


class SparseVector(BaseModel):
    """Sparse vector representation for lexical/token-weight retrieval."""
    indices: List[int] = Field(default_factory=list, description="Token/feature indices")
    values: List[float] = Field(default_factory=list, description="Token/feature weights")


class HybridEmbedding(BaseModel):
    """Container holding both dense and sparse representations from BGE-M3."""
    dense: List[float] = Field(..., description="Dense embedding vector (1024-dim)")
    sparse: SparseVector = Field(..., description="Learned sparse embedding representation")


class ChunkPayload(BaseModel):
    """Payload stored alongside vectors in Qdrant points."""
    doc_id: str
    chunk_id: str
    chunk_index: int
    text: str
    content_type: str = "text"
    chunk_type: str = ChunkType.SECTION.value
    parent_id: Optional[str] = None
    title: str = ""
    filename: str = ""
    source_type: str = "document"
    source_url: Optional[str] = None
    language: str = "vi"
    crop: Optional[str] = "pineapple"
    cultivar: Optional[str] = None
    topic: Optional[str] = None
    subtopic: Optional[str] = None
    growth_stage: Optional[str] = None
    region: Optional[str] = "Vietnam"
    variety_specificity: str = VarietySpecificity.GENERAL_PINEAPPLE.value
    heading: Optional[str] = None
    heading_level: Optional[int] = None
    section_path: List[str] = Field(default_factory=list)
    content_hash: str = ""
    processing_version: str = "1.0"
    generation_id: Optional[str] = None
    
    # Evidence-Based & Temporal Versioning Fields
    evidence_level: Optional[str] = None
    claim_type: Optional[str] = None
    source_title: Optional[str] = None
    source_organization: Optional[str] = None
    source_year: Optional[int] = None
    publication_date: Optional[str] = None
    document_number: Optional[str] = None
    version: Optional[str] = None
    trust_tier: str = "GOLD_VERIFIED"
    applicability: Optional[Dict[str, Any]] = None
    
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RetrievalResult(BaseModel):
    """Normalized retrieval candidate returned by vector store or fallback search."""
    chunk_id: str
    parent_id: Optional[str] = None
    text: str
    score: float
    retrieval_method: str = "hybrid"  # "dense", "sparse", "hybrid", "bm25_fallback"
    doc_id: str
    title: str = ""
    filename: str = ""
    section: Optional[str] = None
    section_path: List[str] = Field(default_factory=list)
    source_url: Optional[str] = None
    page: Optional[int] = None
    crop: Optional[str] = None
    cultivar: Optional[str] = None
    variety_specificity: Optional[str] = None
    
    # Evidence-Based & Temporal Versioning Fields
    evidence_level: Optional[str] = None
    claim_type: Optional[str] = None
    source_organization: Optional[str] = None
    source_year: Optional[int] = None
    publication_date: Optional[str] = None
    document_number: Optional[str] = None
    version: Optional[str] = None
    trust_tier: str = "GOLD_VERIFIED"
    applicability: Optional[Dict[str, Any]] = None
    
    metadata: Dict[str, Any] = Field(default_factory=dict)


class SubQuery(BaseModel):
    """Decomposed atomic sub-query preserving original agronomic context."""
    id: str
    query: str
    intent: Optional[str] = None
    topic: Optional[str] = None
    crop: Optional[str] = "pineapple"
    cultivar: Optional[str] = "MD2"
    growth_stage: Optional[str] = None
    region: Optional[str] = "Vietnam"
    applicability: Dict[str, Any] = Field(default_factory=dict)


class ConflictType(str, Enum):
    """Classification of quantitative differences between evidence sources."""
    CONDITION_VARIATION = "CONDITION_VARIATION"  # Different growth stage, region, cultivar
    TEMPORAL_UPDATE = "TEMPORAL_UPDATE"          # Newer document version overrides older document
    CONFLICT = "CONFLICT"                        # Same exact condition & era but contradictory values


class ConflictReport(BaseModel):
    """Diagnostic report for conflicting quantitative data."""
    parameter: str
    conflict_type: ConflictType
    evidence_a: Dict[str, Any]
    evidence_b: Dict[str, Any]
    description: str


class Evidence(BaseModel):
    """Aggregated evidence item with full end-to-end provenance."""
    evidence_id: str
    sub_query_id: Optional[str] = None
    chunk_id: str
    parent_id: Optional[str] = None
    doc_id: str
    text: str
    score: float
    retrieval_method: str
    title: str
    filename: str
    section: Optional[str] = None
    section_path: List[str] = Field(default_factory=list)
    source_url: Optional[str] = None
    page: Optional[int] = None
    variety_specificity: Optional[str] = None
    
    # Evidence-Based & Temporal Versioning Fields
    evidence_level: Optional[str] = None
    claim_type: Optional[str] = None
    source_organization: Optional[str] = None
    source_year: Optional[int] = None
    publication_date: Optional[str] = None
    document_number: Optional[str] = None
    version: Optional[str] = None
    trust_tier: str = "GOLD_VERIFIED"
    applicability: Optional[Dict[str, Any]] = None
    
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RAGContext(BaseModel):
    """Structured context bundle delivered to LLM generator with citations and provenance."""
    query: str
    sub_queries: List[SubQuery] = Field(default_factory=list)
    evidence: List[Evidence] = Field(default_factory=list)
    context_text: str = ""
    citations: List[Dict[str, Any]] = Field(default_factory=list)
    retrieval_metadata: Dict[str, Any] = Field(default_factory=dict)
    conflicts: List[ConflictReport] = Field(default_factory=list)


# Re-export evidence claim schemas for backward-compatibility with rag_eval test suites
from app.rag.ingestion.claim_schema import ClaimType, EvidenceLevel, AgriculturalClaim
