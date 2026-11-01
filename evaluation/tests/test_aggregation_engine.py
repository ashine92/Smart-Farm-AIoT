"""
Unit Tests for Multi-Model Aggregation Engine (v2.2 P0-01).
Verifies:
- Micro/Pooled vs Macro Aggregation logic
- Conservation of pass counts and total evaluations
- Exact mathematical calculation of AB_06 (17/35 + 20/35 = 37/70 = 52.8571%)
- Missingness reporting (ERROR, BLOCKED, NOT_RUN)
- Multi-dimensional stratification (split, category, document)
"""

import pytest
from evaluation.metrics.aggregation_engine import AggregationEngine


def test_ab06_multi_model_aggregation_exact_values():
    """
    Specifically tests the P0-01 problem:
    Qwen: 17/35 Pass (0.4857)
    GPT-5: 20/35 Pass (0.5714)
    Pooled Pass Rate MUST equal 37 / 70 = 0.5286 (52.86%)
    Macro Pass Rate MUST equal (0.4857 + 0.5714) / 2 = 0.5286
    """
    qwen_records = [
        {"case_id": f"QA_{i:03d}", "passed": i <= 17, "status": "PASS" if i <= 17 else "FAIL", "factual_correctness": 0.6433}
        for i in range(1, 36)
    ]
    gpt5_records = [
        {"case_id": f"QA_{i:03d}", "passed": i <= 20, "status": "PASS" if i <= 20 else "FAIL", "factual_correctness": 0.6717}
        for i in range(1, 36)
    ]

    agg = AggregationEngine.compute_multi_model_aggregations(
        {"qwen2.5:1.5b": qwen_records, "gpt-5": gpt5_records}
    )

    # Invariants
    assert agg["invariants_verified"]["passed"] is True
    assert agg["invariants_verified"]["checks"]["pass_count_conservation"] is True
    assert agg["invariants_verified"]["checks"]["sample_size_conservation"] is True

    # Per model
    assert agg["by_model"]["qwen2.5:1.5b"]["pass_count"] == 17
    assert agg["by_model"]["qwen2.5:1.5b"]["sample_size"] == 35
    assert agg["by_model"]["qwen2.5:1.5b"]["pass_rate"] == 0.4857

    assert agg["by_model"]["gpt-5"]["pass_count"] == 20
    assert agg["by_model"]["gpt-5"]["sample_size"] == 35
    assert agg["by_model"]["gpt-5"]["pass_rate"] == 0.5714

    # Pooled (Micro)
    assert agg["micro_pooled"]["pass_count"] == 37
    assert agg["micro_pooled"]["total_evaluations"] == 70
    assert agg["micro_pooled"]["pass_rate"] == 0.5286
    assert agg["micro_pooled"]["factual_correctness"] == 0.6575

    # Macro
    assert agg["macro"]["pass_rate"] == 0.5286
    assert agg["macro"]["factual_correctness"] == 0.6575


def test_missingness_reporting_accurately_counts_error_and_blocked():
    records = [
        {"case_id": "QA_001", "status": "PASS", "passed": True},
        {"case_id": "QA_002", "status": "FAIL", "passed": False},
        {"case_id": "QA_003", "status": "ERROR", "passed": None},
        {"case_id": "QA_004", "status": "BLOCKED", "passed": None},
        {"case_id": "QA_005", "status": "NOT_RUN", "passed": None},
    ]
    rep = AggregationEngine.compute_missingness_report(records, expected_sample_size=6)
    assert rep["requested_n"] == 6
    assert rep["attempted_n"] == 5
    assert rep["missing_n"] == 1
    assert rep["completed_n"] == 2
    assert rep["valid_n"] == 2
    assert rep["error_n"] == 1
    assert rep["blocked_n"] == 1
    assert rep["not_run_n"] == 1
    assert rep["completion_rate"] == round(2 / 6.0, 4)


def test_stratification_by_dimension():
    records = [
        {"case_id": "QA_001", "split": "smoke", "passed": True, "factual_correctness": 0.8},
        {"case_id": "QA_002", "split": "smoke", "passed": False, "factual_correctness": 0.4},
        {"case_id": "QA_003", "split": "test", "passed": True, "factual_correctness": 0.9},
    ]
    strat = AggregationEngine.stratify_by_dimension(records, "split", "factual_correctness")
    assert "smoke" in strat
    assert strat["smoke"]["sample_size"] == 2
    assert strat["smoke"]["pass_count"] == 1
    assert strat["smoke"]["pass_rate"] == 0.5
    assert strat["smoke"]["mean_score"] == 0.6

    assert "test" in strat
    assert strat["test"]["sample_size"] == 1
    assert strat["test"]["pass_count"] == 1
    assert strat["test"]["pass_rate"] == 1.0
    assert strat["test"]["mean_score"] == 0.9

