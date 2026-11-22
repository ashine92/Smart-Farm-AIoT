"""
Evidence Aggregator for Smart Farm AIoT RAG.
Performs deduplication, priority weighting (MD2 > General Pineapple > General Crop),
quantitative conflict analysis, provenance retention, context token budgeting, and citation generation.
"""

import logging
import re
import uuid
from datetime import date, datetime
from typing import List, Dict, Any, Optional

from app.core.config import settings
from app.rag.models import (
    RetrievalResult,
    SubQuery,
    Evidence,
    RAGContext,
    ConflictReport,
    ConflictType,
    VarietySpecificity,
)

logger = logging.getLogger(__name__)


def _extract_publication_year(item: Any) -> Optional[int]:
    """Extract publication year from source_year, publication_date, or metadata."""
    if getattr(item, "source_year", None):
        try:
            return int(item.source_year)
        except (ValueError, TypeError):
            pass

    pub_date = getattr(item, "publication_date", None) or (getattr(item, "metadata", {}) or {}).get("publication_date")
    if pub_date:
        pub_str = str(pub_date).strip()
        if len(pub_str) >= 4 and pub_str[:4].isdigit():
            return int(pub_str[:4])

    meta_year = (getattr(item, "metadata", {}) or {}).get("source_year")
    if meta_year:
        try:
            return int(meta_year)
        except (ValueError, TypeError):
            pass
    return None


class EvidenceAggregator:
    """Aggregates and formats retrieved fragments into grounded context for LLM generation."""

    def __init__(self, max_context_tokens: Optional[int] = None):
        self.max_context_tokens = max_context_tokens or settings.max_context_tokens

    def aggregate(
        self,
        query: str,
        sub_queries: List[SubQuery],
        retrieval_results_by_subquery: Dict[str, List[RetrievalResult]],
        retrieval_metadata: Optional[Dict[str, Any]] = None
    ) -> RAGContext:
        """Aggregates candidates across subqueries, deduplicates, ranks by specificity + temporal recency + trust tier, and builds RAGContext."""
        all_candidates: List[RetrievalResult] = []
        candidate_to_subquery: Dict[str, str] = {}

        for sq_id, results in retrieval_results_by_subquery.items():
            for res in results:
                all_candidates.append(res)
                if res.chunk_id not in candidate_to_subquery:
                    candidate_to_subquery[res.chunk_id] = sq_id

        # 1. Deduplicate by chunk_id or identical text prefix
        seen_keys = set()
        deduped_candidates: List[RetrievalResult] = []

        for cand in all_candidates:
            # Use parent_id if available to avoid duplicate contexts from siblings
            key = cand.parent_id or cand.chunk_id or cand.text[:100]
            if key not in seen_keys:
                seen_keys.add(key)
                deduped_candidates.append(cand)

        current_year = datetime.utcnow().year

        # 2. Priority Sorting: Specificity + Trust Tier + Temporal Recency (TimelyRAG formula)
        def specificity_boost(item: RetrievalResult) -> float:
            base_score = item.score
            boost = 1.0
            
            # Cultivar Match Boost
            spec = (item.variety_specificity or "").upper()
            if spec == VarietySpecificity.MD2_SPECIFIC.value:
                boost *= 1.25
            elif spec == VarietySpecificity.GENERAL_PINEAPPLE.value:
                boost *= 1.0
            else:
                boost *= 0.6
                
            # Evidence Source Boost
            ev_level = item.evidence_level
            if ev_level == "A":
                boost *= 1.3
            elif ev_level == "B":
                boost *= 1.1
            elif ev_level == "C":
                boost *= 1.0
            else:
                boost *= 0.8
                
            # Region Boost
            app_region = (item.applicability or {}).get("region", "")
            if app_region.lower() == "vietnam":
                boost *= 1.2
            elif app_region:
                boost *= 1.0
            else:
                boost *= 0.8

            # Tiered Trust Architecture Boost (GOLD_VERIFIED vs SILVER_UNVERIFIED)
            tier = (getattr(item, "trust_tier", None) or (item.metadata or {}).get("trust_tier") or "GOLD_VERIFIED").upper()
            if tier == "GOLD_VERIFIED":
                boost *= 1.15
            elif tier == "SILVER_UNVERIFIED":
                boost *= 0.75

            # TimelyRAG Temporal Recency Boost: Score *= (1 + lambda / (1 + delta_t_years))
            pub_year = _extract_publication_year(item)
            if pub_year is not None:
                delta_years = max(0, current_year - pub_year)
                recency_factor = 1.0 + (0.25 / (1.0 + delta_years))
                boost *= recency_factor
                
            return base_score * boost

        sorted_candidates = sorted(deduped_candidates, key=specificity_boost, reverse=True)

        # 3. Build Evidence items with full provenance
        evidence_list: List[Evidence] = []
        for cand in sorted_candidates:
            pub_date = getattr(cand, "publication_date", None) or (cand.metadata or {}).get("publication_date")
            doc_num = getattr(cand, "document_number", None) or (cand.metadata or {}).get("document_number")
            doc_ver = getattr(cand, "version", None) or (cand.metadata or {}).get("version")
            trust_tier = getattr(cand, "trust_tier", None) or (cand.metadata or {}).get("trust_tier") or "GOLD_VERIFIED"

            evidence_list.append(
                Evidence(
                    evidence_id=str(uuid.uuid4())[:8],
                    sub_query_id=candidate_to_subquery.get(cand.chunk_id),
                    chunk_id=cand.chunk_id,
                    parent_id=cand.parent_id,
                    doc_id=cand.doc_id,
                    text=cand.text,
                    score=cand.score,
                    retrieval_method=cand.retrieval_method,
                    title=cand.title,
                    filename=cand.filename,
                    section=cand.section,
                    section_path=cand.section_path,
                    source_url=cand.source_url,
                    page=cand.page,
                    variety_specificity=cand.variety_specificity,
                    evidence_level=cand.evidence_level,
                    claim_type=cand.claim_type,
                    source_organization=cand.source_organization,
                    source_year=_extract_publication_year(cand),
                    publication_date=str(pub_date) if pub_date else None,
                    document_number=doc_num,
                    version=doc_ver,
                    trust_tier=trust_tier,
                    applicability=cand.applicability,
                    metadata=cand.metadata
                )
            )

        # 4. Conflict Detection across numerical & temporal parameters (ConflictRAG)
        conflicts = self._detect_conflicts(evidence_list)

        # 5. Assemble Context String with Token Budgeting (~4 chars per token)
        max_char_budget = self.max_context_tokens * 4
        assembled_blocks = []
        citations: List[Dict[str, Any]] = []
        current_chars = 0

        for idx, ev in enumerate(evidence_list):
            doc_label = ev.title or ev.filename or f"Tài liệu #{idx+1}"
            section_label = " > ".join(ev.section_path) if ev.section_path else (ev.section or "Tổng quan")
            spec_badge = f" [{ev.variety_specificity}]" if ev.variety_specificity else ""
            tier_badge = (
                " [ĐÃ THẨM ĐỊNH - GOLD TIER]"
                if ev.trust_tier == "GOLD_VERIFIED"
                else " [CHƯA KIỂM CHỨNG - SILVER TIER (Chỉ tham khảo, không điều khiển tự động)]"
            )
            date_badge = f" | Ban hành: {ev.publication_date}" if ev.publication_date else (
                f" | Năm: {ev.source_year}" if ev.source_year else ""
            )
            doc_num_badge = f" | Số hiệu: {ev.document_number}" if ev.document_number else ""

            block_header = f"--- [Nguồn {idx+1}: {doc_label}{doc_num_badge}{date_badge} | Mục: {section_label}{spec_badge}{tier_badge}] ---"
            block_text = f"{block_header}\n{ev.text.strip()}\n"

            if current_chars + len(block_text) > max_char_budget and assembled_blocks:
                logger.info("Context budget reached (%d chars). Skipping remaining %d candidates.",
                            current_chars, len(evidence_list) - idx)
                break

            assembled_blocks.append(block_text)
            current_chars += len(block_text)

            citations.append({
                "source_index": idx + 1,
                "title": doc_label,
                "filename": ev.filename,
                "section": section_label,
                "variety_specificity": ev.variety_specificity,
                "publication_date": ev.publication_date,
                "document_number": ev.document_number,
                "version": ev.version,
                "trust_tier": ev.trust_tier,
                "doc_id": ev.doc_id,
                "chunk_id": ev.chunk_id,
                "score": ev.score
            })

        if conflicts:
            conflict_notes = ["--- [CẢNH BÁO & PHÂN GIẢI XUNG ĐỘT TRI THỨC (ConflictRAG)] ---"]
            for c in conflicts:
                conflict_notes.append(f"• [{c.conflict_type.value}] {c.parameter}: {c.description}")
            assembled_blocks.append("\n".join(conflict_notes))

        final_context_text = "\n".join(assembled_blocks)

        return RAGContext(
            query=query,
            sub_queries=sub_queries,
            evidence=evidence_list[:len(citations)],
            context_text=final_context_text,
            citations=citations,
            retrieval_metadata=retrieval_metadata or {},
            conflicts=conflicts
        )

    def _detect_conflicts(self, evidence_list: List[Evidence]) -> List[ConflictReport]:
        """Scans evidence for quantitative & temporal variances and classifies as Conflict, Temporal Update, or Condition Variation."""
        reports: List[ConflictReport] = []
        
        # pH Regex
        ph_regex = re.compile(r'pH\s*(?:đất)?\s*(?:từ|là|:)?\s*([\d\.]+)\s*(?:-|đến|–)\s*([\d\.]+)', re.IGNORECASE)
        # Brix Regex
        brix_regex = re.compile(r'(?:độ\s*)?Brix\s*(?:đạt|từ|>|<|>=|<=)?\s*([\d\.]+)\s*(?:-|đến)?\s*([\d\.]+)?\s*°?', re.IGNORECASE)

        observations = {"pH": [], "Brix": []}
        
        for ev in evidence_list:
            ev_year = ev.source_year or _extract_publication_year(ev)
            ev_date = ev.publication_date or (str(ev_year) if ev_year else None)
            # Check pH
            for m in ph_regex.findall(ev.text):
                try:
                    observations["pH"].append({
                        "low": float(m[0]), "high": float(m[1]),
                        "doc": ev.title or ev.filename,
                        "cultivar": ev.variety_specificity or "UNKNOWN",
                        "publication_date": ev_date,
                        "year": ev_year,
                        "trust_tier": ev.trust_tier,
                        "text": ev.text[:150]
                    })
                except ValueError:
                    continue
                    
            # Check Brix
            for m in brix_regex.findall(ev.text):
                try:
                    low = float(m[0])
                    high = float(m[1]) if m[1] else low
                    observations["Brix"].append({
                        "low": low, "high": high,
                        "doc": ev.title or ev.filename,
                        "cultivar": ev.variety_specificity or "UNKNOWN",
                        "publication_date": ev_date,
                        "year": ev_year,
                        "trust_tier": ev.trust_tier,
                        "text": ev.text[:150]
                    })
                except ValueError:
                    continue

        # Compare pairs for each parameter
        for param, obs_list in observations.items():
            for i in range(len(obs_list)):
                for j in range(i + 1, len(obs_list)):
                    obs_a = obs_list[i]
                    obs_b = obs_list[j]

                    diff = abs(obs_a["low"] - obs_b["low"]) + abs(obs_a["high"] - obs_b["high"])
                    threshold = 0.8 if param == "pH" else 2.0
                    
                    if diff > threshold:
                        if obs_a["cultivar"] != obs_b["cultivar"]:
                            c_type = ConflictType.CONDITION_VARIATION
                            desc = f"Khác biệt {param} do giống/điều kiện khác nhau ({obs_a['cultivar']} vs {obs_b['cultivar']})"
                        elif obs_a.get("publication_date") and obs_b.get("publication_date") and obs_a["publication_date"] != obs_b["publication_date"]:
                            c_type = ConflictType.TEMPORAL_UPDATE
                            newer = obs_a if str(obs_a["publication_date"]) > str(obs_b["publication_date"]) else obs_b
                            older = obs_b if newer is obs_a else obs_a
                            desc = (
                                f"Cập nhật theo dòng thời gian cho {param}: Ưu tiên tài liệu mới hơn "
                                f"'{newer['doc']}' (ban hành {newer['publication_date']}: {newer['low']}-{newer['high']}) "
                                f"thay cho tài liệu cũ '{older['doc']}' (ban hành {older['publication_date']}: {older['low']}-{older['high']})."
                            )
                        else:
                            c_type = ConflictType.CONFLICT
                            desc = f"Mâu thuẫn số liệu {param} trong cùng điều kiện ({obs_a['low']}-{obs_a['high']} vs {obs_b['low']}-{obs_b['high']})"

                        reports.append(ConflictReport(
                            parameter=param, conflict_type=c_type,
                            evidence_a=obs_a, evidence_b=obs_b, description=desc
                        ))

        return reports
