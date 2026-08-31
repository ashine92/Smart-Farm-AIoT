"""
Evidence Aggregator for Smart Farm AIoT RAG.
Performs deduplication, priority weighting (MD2 > General Pineapple > General Crop),
quantitative conflict analysis, provenance retention, context token budgeting, and citation generation.
"""

import logging
import re
import uuid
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
        """Aggregates candidates across subqueries, deduplicates, ranks by specificity, and builds RAGContext."""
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

        # 2. Priority Sorting: Specificity Weighting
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
                
            return base_score * boost

        sorted_candidates = sorted(deduped_candidates, key=specificity_boost, reverse=True)

        # 3. Build Evidence items with full provenance
        evidence_list: List[Evidence] = []
        for cand in sorted_candidates:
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
                    metadata=cand.metadata
                )
            )

        # 4. Conflict Detection across numerical parameters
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

            block_header = f"--- [Nguồn {idx+1}: {doc_label} | Mục: {section_label}{spec_badge}] ---"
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
                "doc_id": ev.doc_id,
                "chunk_id": ev.chunk_id,
                "score": ev.score
            })

        final_context_text = "\n".join(assembled_blocks)

        return RAGContext(
            query=query,
            sub_queries=sub_queries,
            evidence=evidence_list[:len(assembled_blocks)],
            context_text=final_context_text,
            citations=citations,
            retrieval_metadata=retrieval_metadata or {},
            conflicts=conflicts
        )

    def _detect_conflicts(self, evidence_list: List[Evidence]) -> List[ConflictReport]:
        """Scans evidence for quantitative variances and classifies as Conflict vs Condition Variation."""
        reports: List[ConflictReport] = []
        
        # pH Regex
        ph_regex = re.compile(r'pH\s*(?:đất)?\s*(?:từ|là|:)?\s*([\d\.]+)\s*(?:-|đến|–)\s*([\d\.]+)', re.IGNORECASE)
        # Brix Regex
        brix_regex = re.compile(r'(?:độ\s*)?Brix\s*(?:đạt|từ|>|<|>=|<=)?\s*([\d\.]+)\s*(?:-|đến)?\s*([\d\.]+)?\s*°?', re.IGNORECASE)

        observations = {"pH": [], "Brix": []}
        
        for ev in evidence_list:
            # Check pH
            for m in ph_regex.findall(ev.text):
                try:
                    observations["pH"].append({
                        "low": float(m[0]), "high": float(m[1]),
                        "doc": ev.filename, "cultivar": ev.variety_specificity or "UNKNOWN",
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
                        "doc": ev.filename, "cultivar": ev.variety_specificity or "UNKNOWN",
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
                        else:
                            c_type = ConflictType.CONFLICT
                            desc = f"Mâu thuẫn số liệu {param} trong cùng điều kiện ({obs_a['low']}-{obs_a['high']} vs {obs_b['low']}-{obs_b['high']})"

                        reports.append(ConflictReport(
                            parameter=param, conflict_type=c_type,
                            evidence_a=obs_a, evidence_b=obs_b, description=desc
                        ))

        return reports
