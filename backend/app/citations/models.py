"""
Unified Citation & Evidence Schemas for Centralized Citation Management.
Covers RAG Knowledge Base, IoT Telemetry, Weather, Web Search, and Agronomic Models.
Strictly nullable metadata fields ensure missing metadata is never fabricated.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CitationSourceType(str, Enum):
    RAG_DOCUMENT = "rag_document"
    IOT_TELEMETRY = "iot_telemetry"
    WEATHER = "weather"
    WEB_SEARCH = "web_search"
    AGRONOMIC_MODEL = "agronomic_model"
    FARM_DATABASE = "farm_database"


SOURCE_GROUP_LABELS: Dict[str, str] = {
    "rag": "Cơ sở tri thức RAG",
    "iot": "Dữ liệu cảm biến IoT",
    "weather": "Dữ liệu thời tiết",
    "web": "Nguồn thông tin trực tuyến",
    "other": "Mô hình & Dữ liệu nghiệp vụ khác",
}


class EvidenceCandidate(BaseModel):
    """
    Internal deterministic evidence unit collected directly from an executed MCP tool result
    prior to LLM synthesis and post-generation Citation Mapping.
    """

    evidence_id: str  # e.g. "EV1", "EV2"
    candidate_index: int  # 1-based pre-validation index
    source_type: CitationSourceType
    group_key: str  # "rag" | "iot" | "weather" | "web" | "other"
    group_label: str
    tool_name: str
    title: str
    subtitle: Optional[str] = None
    snippet: str = ""
<<<<<<< HEAD
    provenance_source_ids: List[str] = Field(default_factory=list)
    execution_id: Optional[str] = None
=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140

    # --- RAG Document Provenance (all optional, never fabricated) ---
    document_id: Optional[str] = None
    document_code: Optional[str] = None
    chunk_id: Optional[str] = None
    author: Optional[str] = None
    organization: Optional[str] = None
    publication_year: Optional[int] = None
    publication_date: Optional[str] = None
    physical_page: Optional[int] = None
    printed_page: Optional[str] = None
    section: Optional[str] = None
    score: Optional[float] = None
    score_type: Optional[str] = None
    confidence_tier: Optional[str] = None
    trust_tier: Optional[str] = None
    has_original_pdf: bool = False
    pdf_url: Optional[str] = None
    view_url: Optional[str] = None

    # --- IoT Sensor / Telemetry Provenance ---
    data_source: Optional[str] = None
    station_name: Optional[str] = None
    device_id: Optional[str] = None
    metric_key: Optional[str] = None
    metric_label: Optional[str] = None
    value: Optional[Any] = None
    unit: Optional[str] = None
    formatted_value: Optional[str] = None
    recorded_at: Optional[str] = None
    query_window: Optional[str] = None
    query_timestamp: Optional[str] = None
    freshness_status: Optional[str] = None
    freshness_label_vi: Optional[str] = None
    is_online: Optional[bool] = None
    aggregation_method: Optional[str] = None  # "LATEST", "MIN / AVG / MAX", etc.
    sample_count: Optional[int] = None
    input_time_span: Optional[str] = None
    aggregated_values: Optional[Dict[str, str]] = None

    # --- Web Search Provenance ---
    url: Optional[str] = None
    domain: Optional[str] = None
    published_date: Optional[str] = None
    retrieved_at: Optional[str] = None
    is_trusted_source: Optional[bool] = None

    # --- Weather / Other Provenance ---
    location: Optional[str] = None
    observed_at: Optional[str] = None
    parameters_summary: Optional[Dict[str, Any]] = None


class VerifiedCitation(EvidenceCandidate):
    """
    Final verified citation mapped to a sequential inline index `[1]`, `[2]`, ...
    Guaranteed to originate from an executed tool and support the generated answer.
    """

    citation_index: int
    matched_claims: List[str] = Field(default_factory=list)


<<<<<<< HEAD
class ProvenanceSource(BaseModel):
    """Execution receipt, not an assertion that a claim or real-world state is true."""
    source_id: str
    source_type: str
    data_mode: str = 'unspecified'
    label: str
    provider: Optional[str] = None
    verification: str = 'not_verified'
    state: str = 'not_provided'
    scope: Dict[str, Any] = Field(default_factory=dict)
    data_time: Optional[str] = None
    retrieved_at: Optional[str] = None
    fields: List[Dict[str, Any]] = Field(default_factory=list)
    url: Optional[str] = None
    limitations: List[str] = Field(default_factory=list)


class ToolProvenance(BaseModel):
    """Additive envelope shared by all MCP tools and existing citation transport."""
    schema_version: int = 1
    request_id: Optional[str] = None
    tool_call_id: Optional[str] = None
    execution_id: str
    tool: str
    data_mode: str = 'unspecified'
    status: str
    retrieved_at: str
    scope: Dict[str, Any] = Field(default_factory=dict)
    data_sources: List[ProvenanceSource] = Field(default_factory=list)
    references: List[Dict[str, Any]] = Field(default_factory=list)
    transformations: List[Dict[str, Any]] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    pagination: Dict[str, Any] = Field(default_factory=dict)
    reference_status: str = 'not_provided'
    missing: List[str] = Field(default_factory=list)


=======
>>>>>>> f1d897bb82dd388854b6863a5588b8a7a7e16140
class CitationValidationResult(BaseModel):
    """Result of post-generation citation validation, pruning, and inline mapping."""

    sanitized_response: str
    citations: List[VerifiedCitation] = Field(default_factory=list)
    dropped_invalid_markers: List[str] = Field(default_factory=list)
    remapped_markers: List[Dict[str, Any]] = Field(default_factory=list)
    unused_evidence_ids: List[str] = Field(default_factory=list)
    stripped_unverified_urls: List[str] = Field(default_factory=list)

    def to_public_citations(self) -> List[Dict[str, Any]]:
        """Serialize verified citations cleanly for SSE streaming, DB storage, and UI rendering."""
        return [c.model_dump(exclude_none=True) for c in self.citations]
