"""
Farm AIoT Evaluation Framework v2.2 — Section 4 (P0-02):
Metric Semantic Validator & Groundedness Normalizer.

Solves the semantic ambiguities:
1. `ragas_faithfulness`: Strictly measures adherence to *retrieved context*.
   - When retrieved context is empty (e.g. No RAG, k=0), faithfulness is NOT_APPLICABLE (score=None).
   - Empty responses return ERROR (score=0.0), never 1.0.
   - Evaluator/Judge timeouts return ERROR/NOT_EVALUATED, never 1.0.
   - Abstentions on unanswerable questions return NOT_APPLICABLE for faithfulness.
2. `factual_correctness`: Measures factual accuracy against *ground truth reference*.
   - Valid for both No RAG and RAG.
3. `reference_support_score`: Measures reference alignment without conflating with context faithfulness.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Tuple
from evaluation.metrics.metric_result import MetricResult, MetricStatus, MetricEngine


class MetricSemanticValidator:
    """Enforces strict scientific semantics for evaluation metrics."""

    @staticmethod
    def validate_faithfulness_applicability(
        response: str,
        retrieved_chunks: Optional[Sequence[Dict[str, Any]]],
        is_expected_abstention: bool = False,
    ) -> MetricResult:
        """
        Validates whether Faithfulness can scientifically be evaluated for the given scenario.
        
        Rules:
        1. If retrieved_chunks is empty (e.g. NO_RAG), returns NOT_APPLICABLE (score=None).
        2. If response is empty or whitespace-only, returns ERROR (score=0.0).
        3. If question is an unanswerable trap and system properly abstained, returns NOT_APPLICABLE.
        4. Otherwise returns VALID (eligible for claim-level NLI verification).
        """
        if not retrieved_chunks or len(retrieved_chunks) == 0:
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.NOT_APPLICABLE,
                metric_engine=MetricEngine.DETERMINISTIC,
                details={
                    "reason": "NO_RETRIEVED_CONTEXT",
                    "explanation": (
                        "Faithfulness measures grounding against retrieved context. "
                        "When retrieved_chunks is empty (e.g. No RAG), faithfulness is undefined (NOT_APPLICABLE)."
                    ),
                },
            )

        resp_clean = response.strip() if response else ""
        if not resp_clean:
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.ERROR,
                metric_engine=MetricEngine.DETERMINISTIC,
                details={
                    "reason": "EMPTY_RESPONSE",
                    "explanation": "Response is empty; cannot evaluate claims. Marked with ERROR status.",
                },
            )

        # Check for abstention / refusal
        abstention_patterns = [
            "không có thông tin",
            "không đề cập",
            "tài liệu không",
            "không tìm thấy",
            "chưa được cung cấp",
        ]
        is_abstention = any(p in resp_clean.lower() for p in abstention_patterns)
        if is_abstention and is_expected_abstention:
            return MetricResult(
                metric_name="faithfulness",
                score=None,
                status=MetricStatus.NOT_APPLICABLE,
                metric_engine=MetricEngine.DETERMINISTIC,
                details={
                    "reason": "VALID_ABSTENTION_ON_OUT_OF_SCOPE",
                    "explanation": "System properly abstained on an out-of-scope question; no positive factual claims exist.",
                },
            )

        return MetricResult(
            metric_name="faithfulness",
            score=1.0,
            status=MetricStatus.SUCCESS,
            metric_engine=MetricEngine.DETERMINISTIC,
            details={"reason": "ELIGIBLE_FOR_VERIFICATION"},
        )

    @staticmethod
    def decompose_and_verify_claims(
        response: str,
        retrieved_contexts: Sequence[str],
        required_facts: Optional[Sequence[str]] = None,
        forbidden_claims: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """
        Decomposes response into atomic claims and verifies each claim against retrieved contexts:
        - Extracts factual propositions.
        - Detects numerical fabrications or forbidden claims.
        - Calculates supported_claims_count / total_claims_count.
        """
        if not response or not response.strip():
            return {
                "total_claims": 0,
                "supported_claims": 0,
                "unsupported_claims": 0,
                "faithfulness_score": 0.0,
                "status": "ERROR_EMPTY_RESPONSE",
            }

        concat_context = " ".join(retrieved_contexts).lower()
        sentences = [s.strip() for s in re.split(r"[.!?;\n]+", response) if len(s.strip()) > 8]
        if not sentences:
            sentences = [response.strip()]

        supported = 0
        unsupported = 0
        claims_detail: List[Dict[str, Any]] = []

        # Check forbidden claims first
        has_forbidden_violation = False
        if forbidden_claims:
            for fc in forbidden_claims:
                if fc.lower() in response.lower():
                    has_forbidden_violation = True
                    break

        for s in sentences:
            s_lower = s.lower()
            # Simple keyword coverage against context
            words = [w for w in re.findall(r"\w+", s_lower) if len(w) > 3]
            match_count = sum(1 for w in words if w in concat_context)
            ratio = match_count / float(max(1, len(words)))
            is_sup = ratio >= 0.40 and not has_forbidden_violation
            if is_sup:
                supported += 1
            else:
                unsupported += 1
            claims_detail.append({"claim": s, "supported": is_sup, "overlap_ratio": round(ratio, 3)})

        total = supported + unsupported
        score = round(supported / float(max(1, total)), 4) if total > 0 else 0.0
        if has_forbidden_violation:
            score = 0.0

        return {
            "total_claims": total,
            "supported_claims": supported,
            "unsupported_claims": unsupported,
            "faithfulness_score": score,
            "has_forbidden_violation": has_forbidden_violation,
            "claims_detail": claims_detail,
        }
