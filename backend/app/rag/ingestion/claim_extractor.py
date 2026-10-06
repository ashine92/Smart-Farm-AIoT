"""
Rule-Based Claim Extractor.
Extracts agricultural claims (facts, numerical ranges, compliance requirements)
from raw text chunks using heuristics and regex, merging with document-level applicability conditions.
"""

import re
import logging
from typing import Dict, Any, List, Optional
import uuid

from app.rag.ingestion.claim_schema import (
    ClaimType, EvidenceLevel, SourceInfo, ApplicabilityCondition,
    ClaimParameter, AgriculturalClaim
)

logger = logging.getLogger(__name__)

class ClaimExtractor:
    """Extracts structured Agricultural Claims from text chunks."""

    # Regex patterns for numerical ranges (e.g., "pH 4.5 - 5.5", "250-300 kg/ha", "14 - 17°")
    RANGE_PATTERN = re.compile(r'(\d+(?:\.\d+)?)\s*(?:-|đến|to)\s*(\d+(?:\.\d+)?)\s*([a-zA-Z°/%]+)?')
    
    # Regex patterns for specific attributes
    PH_PATTERN = re.compile(r'pH\s*(?:đất|dung dịch|nước)?\s*(?:từ|đạt|khoảng|thích hợp)?[:]?\s*(\d+(?:\.\d+)?)\s*(?:-|đến)\s*(\d+(?:\.\d+)?)', re.IGNORECASE)
    BRIX_PATTERN = re.compile(r'(?:độ\s*)?Brix\s*(?:đạt|từ|>|<|>=|<=)?\s*(\d+(?:\.\d+)?)\s*(?:-|đến)?\s*(\d+(?:\.\d+)?)?\s*°?', re.IGNORECASE)
    DENSITY_PATTERN = re.compile(r'(?:mật độ|khoảng)\s*(?:đạt|từ)?\s*([\d\.]+)\s*(?:-|đến)\s*([\d\.]+)\s*(cây/ha)', re.IGNORECASE)

    @classmethod
    def extract(cls, chunk_text: str, document_metadata: Dict[str, Any]) -> List[AgriculturalClaim]:
        """
        Analyze a text chunk and extract specific claims.
        Returns a list of AgriculturalClaim objects.
        """
        claims = []
        
        # Base properties from document metadata
        doc_source = SourceInfo(
            title=document_metadata.get("source_title"),
            organization=document_metadata.get("source_organization"),
            source_type=document_metadata.get("source_type"),
            year=document_metadata.get("source_year"),
            url=document_metadata.get("source_url")
        )
        
        doc_evidence = document_metadata.get("evidence_level", "D")
        try:
            evidence_enum = EvidenceLevel(doc_evidence)
        except ValueError:
            evidence_enum = EvidenceLevel.D
            
        doc_applicability = ApplicabilityCondition(
            crop=document_metadata.get("crop"),
            cultivar=document_metadata.get("cultivar"),
            region=document_metadata.get("region"),
            growth_stage=document_metadata.get("growth_stage"),
            production_system=document_metadata.get("production_system")
        )

        # 1. Extract pH Claims
        ph_match = cls.PH_PATTERN.search(chunk_text)
        if ph_match:
            min_val = float(ph_match.group(1))
            max_val = float(ph_match.group(2))
            claims.append(AgriculturalClaim(
                claim_id=str(uuid.uuid4()),
                crop=doc_applicability.crop,
                cultivar=doc_applicability.cultivar,
                category="soil_environment",
                text=chunk_text,
                claim_type=ClaimType.RANGE,
                parameter=ClaimParameter(name="pH", min=min_val, max=max_val, unit="pH"),
                applicability_condition=doc_applicability,
                source=doc_source,
                evidence_level=evidence_enum
            ))

        # 2. Extract Brix Claims
        brix_match = cls.BRIX_PATTERN.search(chunk_text)
        if brix_match:
            min_val = float(brix_match.group(1))
            max_val = float(brix_match.group(2)) if brix_match.group(2) else None
            claims.append(AgriculturalClaim(
                claim_id=str(uuid.uuid4()),
                crop=doc_applicability.crop,
                cultivar=doc_applicability.cultivar,
                category="harvest_quality",
                text=chunk_text,
                claim_type=ClaimType.THRESHOLD if max_val is None else ClaimType.RANGE,
                parameter=ClaimParameter(name="Brix", min=min_val, max=max_val, value=min_val if max_val is None else None, unit="°"),
                applicability_condition=doc_applicability,
                source=doc_source,
                evidence_level=evidence_enum
            ))
            
        # 3. Extract Compliance/Warning Claims
        text_lower = chunk_text.lower()
        if "cấm" in text_lower or "tuyệt đối không" in text_lower or "nguy hiểm" in text_lower:
            claims.append(AgriculturalClaim(
                claim_id=str(uuid.uuid4()),
                crop=doc_applicability.crop,
                cultivar=doc_applicability.cultivar,
                category="safety",
                text=chunk_text,
                claim_type=ClaimType.WARNING,
                applicability_condition=doc_applicability,
                source=doc_source,
                evidence_level=evidence_enum
            ))
        elif "yêu cầu" in text_lower or "tuân thủ" in text_lower or "tiêu chuẩn" in text_lower or "gap" in text_lower:
            claims.append(AgriculturalClaim(
                claim_id=str(uuid.uuid4()),
                crop=doc_applicability.crop,
                cultivar=doc_applicability.cultivar,
                category="compliance",
                text=chunk_text,
                claim_type=ClaimType.COMPLIANCE_REQUIREMENT,
                applicability_condition=doc_applicability,
                source=doc_source,
                evidence_level=evidence_enum
            ))
            
        # 4. Fallback Fact/Procedure Extraction
        if not claims:
            # Check if it looks like a procedure (numbered list or bullet points)
            if re.search(r'^\s*[\d\.\-]+\s+', chunk_text, re.MULTILINE):
                ctype = ClaimType.PROCEDURE
            elif "nên" in text_lower or "cần" in text_lower:
                ctype = ClaimType.RECOMMENDATION
            else:
                ctype = ClaimType.FACT
                
            claims.append(AgriculturalClaim(
                claim_id=str(uuid.uuid4()),
                crop=doc_applicability.crop,
                cultivar=doc_applicability.cultivar,
                category="general",
                text=chunk_text,
                claim_type=ctype,
                applicability_condition=doc_applicability,
                source=doc_source,
                evidence_level=evidence_enum
            ))

        return claims
