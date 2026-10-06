"""
Agricultural Claim Schema Definitions.
Defines the structure for evidence-based agricultural claims, including evidence levels,
applicability conditions, and source provenance.
"""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field
from enum import Enum


class ClaimType(str, Enum):
    """Categorization of agronomic statements."""
    FACT = "FACT"
    RANGE = "RANGE"
    THRESHOLD = "THRESHOLD"
    RECOMMENDATION = "RECOMMENDATION"
    PROCEDURE = "PROCEDURE"
    WARNING = "WARNING"
    COMPLIANCE_REQUIREMENT = "COMPLIANCE_REQUIREMENT"
    OBSERVATION = "OBSERVATION"
    ASSUMPTION = "ASSUMPTION"
    UNKNOWN = "UNKNOWN"


class EvidenceLevel(str, Enum):
    """Hierarchical taxonomy of source reliability."""
    A = "A"  # High: Gov, FAO, Standards, Peer-reviewed
    B = "B"  # Moderate: University extension, Technical manuals
    C = "C"  # Limited: Farm protocols, Company guides
    D = "D"  # Unverified: Unsourced, Blogs


class SourceInfo(BaseModel):
    """Provenance tracking for a claim."""
    title: Optional[str] = None
    authors: Optional[List[str]] = None
    organization: Optional[str] = None
    publisher: Optional[str] = None
    year: Optional[int] = None
    url: Optional[str] = None
    source_type: Optional[str] = None  # e.g., regulatory_standard, technical_manual


class ApplicabilityCondition(BaseModel):
    """Contextual boundaries defining where a claim is valid."""
    crop: Optional[str] = None
    cultivar: Optional[str] = None
    growth_stage: Optional[str] = None
    plant_age: Optional[str] = None
    plant_weight: Optional[str] = None
    soil_type: Optional[str] = None
    soil_pH: Optional[str] = None
    climate: Optional[str] = None
    region: Optional[str] = None
    transport_method: Optional[str] = None
    maturity: Optional[str] = None
    production_system: Optional[str] = None


class ClaimParameter(BaseModel):
    """Structured representation of a quantitative claim."""
    name: str
    value: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    unit: Optional[str] = None


class AgriculturalClaim(BaseModel):
    """The core knowledge unit encompassing the claim, its conditions, and its provenance."""
    claim_id: str
    crop: Optional[str] = None
    cultivar: Optional[str] = None
    category: Optional[str] = None  # e.g., postharvest, fertilization, diseases
    
    text: str
    claim_type: ClaimType = ClaimType.FACT
    parameter: Optional[ClaimParameter] = None
    
    growth_stage: Optional[str] = None
    region: Optional[str] = None
    production_system: Optional[str] = None
    
    applicability_condition: ApplicabilityCondition = Field(default_factory=ApplicabilityCondition)
    
    source: SourceInfo = Field(default_factory=SourceInfo)
    evidence_level: EvidenceLevel = EvidenceLevel.D
    
    confidence: Optional[float] = None
    valid_from: Optional[str] = None
    valid_to: Optional[str] = None
    
    notes: List[str] = Field(default_factory=list)


class ResponseStatus(str, Enum):
    """Status of the final LLM response generation."""
    ANSWERED = "ANSWERED"
    ANSWERED_WITH_CONDITIONS = "ANSWERED_WITH_CONDITIONS"
    PARTIAL = "PARTIAL"
    INSUFFICIENT_CONTEXT = "INSUFFICIENT_CONTEXT"
    CONFLICTING_EVIDENCE = "CONFLICTING_EVIDENCE"
    NO_RELIABLE_EVIDENCE = "NO_RELIABLE_EVIDENCE"

class ContextSufficiency(BaseModel):
    """Evaluation of whether the query context is sufficient to provide a recommendation."""
    is_sufficient: bool = True
    missing_fields: List[str] = Field(default_factory=list)
    reasoning: Optional[str] = None
