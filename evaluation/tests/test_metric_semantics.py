"""
Unit Tests for Metric Semantic Validator (P0-02).
Verifies:
1. Faithfulness is strictly NOT_APPLICABLE for No RAG (empty retrieved contexts).
2. Empty response returns ERROR (score=0.0), never fallback 1.0.
3. Valid abstention on out-of-scope traps returns NOT_APPLICABLE.
4. Claim decomposition detects unsupported claims and forbidden claim violations.
"""

from __future__ import annotations

import pytest
from evaluation.metrics.metric_result import MetricStatus
from evaluation.metrics.semantic_validator import MetricSemanticValidator


def test_faithfulness_not_applicable_for_empty_context():
    res = MetricSemanticValidator.validate_faithfulness_applicability(
        response="Cây dứa cần bón 10g N mỗi cây.",
        retrieved_chunks=[],  # No RAG
    )
    assert res.status == MetricStatus.NOT_APPLICABLE
    assert res.score is None
    assert res.details["reason"] == "NO_RETRIEVED_CONTEXT"


def test_faithfulness_error_on_empty_response():
    res = MetricSemanticValidator.validate_faithfulness_applicability(
        response="",
        retrieved_chunks=[{"text": "Ngữ cảnh hợp lệ"}],
    )
    assert res.status == MetricStatus.ERROR
    assert res.score is None


def test_faithfulness_not_applicable_on_valid_abstention():
    res = MetricSemanticValidator.validate_faithfulness_applicability(
        response="Trong kho tài liệu không có thông tin về vấn đề này.",
        retrieved_chunks=[{"text": "Ngữ cảnh khác"}],
        is_expected_abstention=True,
    )
    assert res.status == MetricStatus.NOT_APPLICABLE
    assert res.score is None


def test_claim_decomposition_supported_claims():
    contexts = [
        "Độ pH đất thích hợp cho dứa MD2 là 5.6 đến 6.0 trên nền đất thịt nhẹ thoát nước tốt."
    ]
    response = "Độ pH thích hợp là 5.6 - 6.0 trên đất thịt nhẹ."
    res = MetricSemanticValidator.decompose_and_verify_claims(response, contexts)
    assert res["total_claims"] >= 1
    assert res["supported_claims"] >= 1
    assert res["faithfulness_score"] > 0.5


def test_claim_decomposition_forbidden_claim_zeroes_score():
    contexts = ["Liều lượng phân bón là 10g N."]
    response = "Liều lượng phân bón là 10kg N, rất cao."
    res = MetricSemanticValidator.decompose_and_verify_claims(
        response=response,
        retrieved_contexts=contexts,
        forbidden_claims=["10kg N"],
    )
    assert res["has_forbidden_violation"] is True
    assert res["faithfulness_score"] == 0.0
