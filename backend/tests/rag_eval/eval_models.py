"""
Pydantic data models for Smart Farm AIoT RAG Evaluation Framework.
Defines the complete type system for test cases, retrieved chunks,
evaluation results, and diagnostic reports.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class QueryType(str, Enum):
    """Classification of evaluation query complexity."""
    NORMAL = "normal"
    COMPLEX = "complex"
    TOOL_REQUIRED = "tool_required"
    NEGATIVE = "negative"
    AMBIGUOUS = "ambiguous"


class ContextSufficiency(str, Enum):
    """How sufficient the retrieved context is for answering the query."""
    SUFFICIENT = "SUFFICIENT"
    PARTIALLY_SUFFICIENT = "PARTIALLY_SUFFICIENT"
    INSUFFICIENT = "INSUFFICIENT"
    CONTRADICTORY = "CONTRADICTORY"


class ContextRelevance(str, Enum):
    """Overall relevance of retrieved context to the query."""
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class ErrorClass(str, Enum):
    """Classification of error source in the RAG pipeline."""
    RETRIEVAL_ERROR = "RETRIEVAL_ERROR"
    GENERATION_ERROR = "GENERATION_ERROR"
    TOOL_ERROR = "TOOL_ERROR"
    DECISION_ERROR = "DECISION_ERROR"
    BOTH = "BOTH"
    NO_ERROR = "NO_ERROR"


class ChunkAnomalySeverity(str, Enum):
    """Severity level for chunk quality anomalies."""
    INFO = "info"
    WARNING = "warning"


class RAGStatus(str, Enum):
    """Overall RAG system health status."""
    GOOD = "GOOD"
    NEEDS_IMPROVEMENT = "NEEDS_IMPROVEMENT"
    POOR = "POOR"


# ---------------------------------------------------------------------------
# Input Models (Dataset)
# ---------------------------------------------------------------------------

class GroundTruthChunk(BaseModel):
    """A ground truth chunk with graded relevance annotation."""
    chunk_id: str
    document_id: str
    relevance: int = Field(
        ..., ge=0, le=3,
        description="0=Irrelevant, 1=Weakly related, 2=Strong support, 3=Direct answer"
    )


class EvalTestCase(BaseModel):
    """A single evaluation test case with query and ground truth."""
    id: str
    query: str
    category: str
    query_type: QueryType = QueryType.NORMAL
    requires_tools: List[str] = Field(default_factory=list)
    ground_truth_chunks: List[GroundTruthChunk] = Field(default_factory=list)
    expected_information: List[str] = Field(default_factory=list)
    expected_specificity: Optional[str] = None
    reference_answer: Optional[str] = None

    @property
    def is_negative(self) -> bool:
        return self.query_type == QueryType.NEGATIVE

    @property
    def is_tool_required(self) -> bool:
        return self.query_type == QueryType.TOOL_REQUIRED

    @property
    def relevant_chunk_ids(self) -> Set[str]:
        """Returns set of chunk_ids with relevance >= 1."""
        return {gt.chunk_id for gt in self.ground_truth_chunks if gt.relevance >= 1}

    @property
    def highly_relevant_chunk_ids(self) -> Set[str]:
        """Returns set of chunk_ids with relevance >= 2."""
        return {gt.chunk_id for gt in self.ground_truth_chunks if gt.relevance >= 2}

    def get_relevance_for_chunk(self, chunk_id: str) -> Optional[int]:
        """Lookup ground truth relevance for a given chunk_id."""
        for gt in self.ground_truth_chunks:
            if gt.chunk_id == chunk_id:
                return gt.relevance
        return None

    def get_relevance_for_document(self, document_id: str) -> Optional[int]:
        """Fallback: lookup relevance by document_id (less precise)."""
        for gt in self.ground_truth_chunks:
            if gt.document_id == document_id:
                return gt.relevance
        return None


class EvalDataset(BaseModel):
    """Container for the full evaluation dataset."""
    version: str = "1.0"
    description: str = ""
    queries: List[EvalTestCase] = Field(default_factory=list)

    @property
    def in_domain_queries(self) -> List[EvalTestCase]:
        return [q for q in self.queries if not q.is_negative]

    @property
    def negative_queries(self) -> List[EvalTestCase]:
        return [q for q in self.queries if q.is_negative]

    @property
    def tool_required_queries(self) -> List[EvalTestCase]:
        return [q for q in self.queries if q.is_tool_required]


# ---------------------------------------------------------------------------
# Retrieval Result Models
# ---------------------------------------------------------------------------

class RetrievedChunkEval(BaseModel):
    """Evaluation-annotated retrieved chunk."""
    chunk_id: str
    document_id: str = ""
    rank: int
    retrieval_score: float
    retrieval_method: str = "hybrid"
    text_preview: str = ""
    # Ground truth annotation (filled after matching)
    ground_truth_relevance: Optional[int] = None
    match_type: Optional[str] = None  # "chunk_id", "document_id", None
    # Chunk quality flags
    chunk_quality_flags: List[str] = Field(default_factory=list)


class RetrievalSnapshot(BaseModel):
    """Captured retrieval results for a single query (supports offline eval)."""
    query_id: str
    query: str
    dense_results: List[RetrievedChunkEval] = Field(default_factory=list)
    sparse_results: List[RetrievedChunkEval] = Field(default_factory=list)
    hybrid_results: List[RetrievedChunkEval] = Field(default_factory=list)
    latency_ms: float = 0.0
    timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())


# ---------------------------------------------------------------------------
# Chunk Quality Models
# ---------------------------------------------------------------------------

class ChunkAnomaly(BaseModel):
    """A detected potential anomaly in a chunk."""
    chunk_id: str
    anomaly_type: str
    description: str
    severity: ChunkAnomalySeverity = ChunkAnomalySeverity.INFO


# ---------------------------------------------------------------------------
# Context Evaluation Models
# ---------------------------------------------------------------------------

class ContextReport(BaseModel):
    """Evaluation of retrieved context quality."""
    sufficiency: ContextSufficiency = ContextSufficiency.INSUFFICIENT
    relevance: ContextRelevance = ContextRelevance.LOW
    coverage: Dict[str, bool] = Field(
        default_factory=dict,
        description="Maps each expected_information item to whether it was found"
    )
    coverage_ratio: float = 0.0
    noise_ratio: float = 0.0
    missing_information: List[str] = Field(default_factory=list)
    contradictions: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Generation Evaluation Models
# ---------------------------------------------------------------------------

class AnswerReport(BaseModel):
    """Evaluation of generated answer quality (agent mode only)."""
    faithfulness: float = 0.0
    relevance: float = 0.0
    completeness: float = 0.0
    hallucination_detected: bool = False
    hallucination_evidence: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Similarity Analysis Models
# ---------------------------------------------------------------------------

class FalsePositiveEntry(BaseModel):
    """A retrieved chunk with high score but low/zero ground truth relevance."""
    chunk_id: str
    query_id: str
    retrieval_score: float
    ground_truth_relevance: int


class FalseNegativeEntry(BaseModel):
    """A ground truth chunk that was NOT retrieved."""
    chunk_id: str
    query_id: str
    ground_truth_relevance: int


class ThresholdCandidate(BaseModel):
    """Precision/recall trade-off at a candidate score threshold."""
    threshold: float
    precision: float
    recall: float
    f1: float


class SimilarityReport(BaseModel):
    """Analysis of retrieval score distribution and calibration."""
    score_distribution: Dict[str, float] = Field(default_factory=dict)
    false_positives: List[FalsePositiveEntry] = Field(default_factory=list)
    false_negatives: List[FalseNegativeEntry] = Field(default_factory=list)
    threshold_sweep: List[ThresholdCandidate] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Hybrid Retrieval Analysis Models
# ---------------------------------------------------------------------------

class PathwayMetrics(BaseModel):
    """Metrics for a single retrieval pathway (dense, sparse, or hybrid)."""
    recall: Dict[int, float] = Field(default_factory=dict)
    precision: Dict[int, float] = Field(default_factory=dict)
    mrr: float = 0.0
    ndcg: Dict[int, float] = Field(default_factory=dict)


class HybridReport(BaseModel):
    """Comparison of dense, sparse, and hybrid retrieval pathways."""
    dense: PathwayMetrics = Field(default_factory=PathwayMetrics)
    sparse: PathwayMetrics = Field(default_factory=PathwayMetrics)
    hybrid: PathwayMetrics = Field(default_factory=PathwayMetrics)
    delta_recall: Dict[int, float] = Field(
        default_factory=dict,
        description="Recall_hybrid - Recall_dense at each k"
    )
    delta_mrr: float = 0.0
    only_dense_found: List[str] = Field(default_factory=list)
    only_sparse_found: List[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Per-Query Evaluation Result
# ---------------------------------------------------------------------------

class QueryEvalResult(BaseModel):
    """Complete evaluation result for a single query."""
    test_case: EvalTestCase
    retrieved_chunks: List[RetrievedChunkEval] = Field(default_factory=list)

    # Deterministic retrieval metrics
    recall: Dict[int, float] = Field(default_factory=dict)
    precision: Dict[int, float] = Field(default_factory=dict)
    reciprocal_rank: float = 0.0
    ndcg: Dict[int, float] = Field(default_factory=dict)

    # Context evaluation
    context_report: ContextReport = Field(default_factory=ContextReport)

    # Error classification
    error_class: ErrorClass = ErrorClass.NO_ERROR

    # Chunk quality
    chunk_anomalies: List[ChunkAnomaly] = Field(default_factory=list)

    # Similarity analysis
    similarity_analysis: Dict[str, Any] = Field(default_factory=dict)

    # Agent mode (optional)
    generated_answer: Optional[str] = None
    answer_report: Optional[AnswerReport] = None

    # Timing
    retrieval_latency_ms: float = 0.0
    generation_latency_ms: float = 0.0
    total_latency_ms: float = 0.0


# ---------------------------------------------------------------------------
# Agentic Boundary Check
# ---------------------------------------------------------------------------

class BoundaryReport(BaseModel):
    """Analysis of which capabilities a query requires."""
    query_id: str
    required_capabilities: List[str] = Field(default_factory=list)
    is_pure_rag: bool = True
    requires_realtime_data: bool = False
    boundary_notes: str = ""


# ---------------------------------------------------------------------------
# Dataset-Level Aggregated Result
# ---------------------------------------------------------------------------

class RAGDiagnostic(BaseModel):
    """Final diagnostic summary of RAG system quality."""
    status: RAGStatus = RAGStatus.NEEDS_IMPROVEMENT
    primary_bottleneck: str = ""
    secondary_bottleneck: Optional[str] = None
    evidence: List[str] = Field(default_factory=list)
    recommended_actions: List[str] = Field(default_factory=list)


class DatasetEvalResult(BaseModel):
    """Aggregated evaluation results across the full test dataset."""
    # Dataset composition
    total_queries: int = 0
    in_domain_queries: int = 0
    negative_queries: int = 0
    tool_required_queries: int = 0
    complex_queries: int = 0

    # Aggregated retrieval metrics (in-domain only)
    mean_recall: Dict[int, float] = Field(default_factory=dict)
    mean_precision: Dict[int, float] = Field(default_factory=dict)
    mrr: float = 0.0
    mean_ndcg: Dict[int, float] = Field(default_factory=dict)

    # Context quality distribution
    context_sufficiency_dist: Dict[str, int] = Field(default_factory=dict)

    # Error distribution
    error_dist: Dict[str, int] = Field(default_factory=dict)

    # Negative query metrics
    negative_retrieval_rate: float = 0.0

    # Hybrid comparison
    hybrid_comparison: Optional[HybridReport] = None

    # Similarity analysis
    similarity_report: Optional[SimilarityReport] = None

    # Per-query results
    per_query_results: List[QueryEvalResult] = Field(default_factory=list)

    # Final diagnostic
    diagnostic: RAGDiagnostic = Field(default_factory=RAGDiagnostic)

    # Timing
    avg_retrieval_latency_ms: float = 0.0
    avg_generation_latency_ms: float = 0.0
    avg_total_latency_ms: float = 0.0
    eval_timestamp: str = Field(default_factory=lambda: datetime.now().isoformat())
