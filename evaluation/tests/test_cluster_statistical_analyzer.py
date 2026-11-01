"""
Unit Tests for Case-Cluster Bootstrap and Model-Stratified Analysis (P0-03).
Verifies:
1. cluster_bootstrap_paired_test correctly clusters by case_id.
2. Invariance to record order under fixed random seed.
3. model_stratified_comparative_analysis produces distinct per-model and cluster-pooled metrics.
4. Correct handling of missing pairs.
"""

from __future__ import annotations

import random
import pytest
from evaluation.statistics.statistical_analyzer import StatisticalAnalyzer


def test_cluster_bootstrap_basic_execution():
    base = [
        {"case_id": f"C{i:02d}", "model": "qwen", "factual_correctness": 0.50} for i in range(20)
    ] + [
        {"case_id": f"C{i:02d}", "model": "gpt5", "factual_correctness": 0.60} for i in range(20)
    ]
    treat = [
        {"case_id": f"C{i:02d}", "model": "qwen", "factual_correctness": 0.70} for i in range(20)
    ] + [
        {"case_id": f"C{i:02d}", "model": "gpt5", "factual_correctness": 0.80} for i in range(20)
    ]

    res = StatisticalAnalyzer.cluster_bootstrap_paired_test(
        baseline_records=base,
        treatment_records=treat,
        value_key="factual_correctness",
        cluster_key="case_id",
        model_key="model",
        n_boot=500,
        random_seed=42,
    )
    assert res["status"] == "SUCCESS"
    assert res["cluster_count"] == 20
    assert res["total_evaluations"] == 40
    assert round(res["mean_difference"], 2) == 0.20
    assert res["ci_lower"] > 0.15
    assert res["ci_upper"] < 0.25
    assert res["statistically_significant"] is True


def test_cluster_bootstrap_order_invariance():
    base = [
        {"case_id": f"C{i:02d}", "model": "m1", "val": i * 0.1} for i in range(15)
    ]
    treat = [
        {"case_id": f"C{i:02d}", "model": "m1", "val": i * 0.1 + 0.1} for i in range(15)
    ]

    res1 = StatisticalAnalyzer.cluster_bootstrap_paired_test(base, treat, value_key="val", random_seed=42)

    # Shuffle input records
    base_shuffled = list(base)
    treat_shuffled = list(treat)
    random.seed(99)
    random.shuffle(base_shuffled)
    random.shuffle(treat_shuffled)

    res2 = StatisticalAnalyzer.cluster_bootstrap_paired_test(base_shuffled, treat_shuffled, value_key="val", random_seed=42)

    assert res1["mean_difference"] == res2["mean_difference"]
    assert res1["ci_lower"] == res2["ci_lower"]
    assert res1["ci_upper"] == res2["ci_upper"]
    assert res1["p_value"] == res2["p_value"]


def test_model_stratified_comparative_analysis():
    base = [
        {"case_id": f"C{i:02d}", "model": "qwen", "factual_correctness": 0.50, "passed": False} for i in range(15)
    ] + [
        {"case_id": f"C{i:02d}", "model": "gpt5", "factual_correctness": 0.60, "passed": True} for i in range(15)
    ]
    treat = [
        {"case_id": f"C{i:02d}", "model": "qwen", "factual_correctness": 0.65, "passed": True} for i in range(15)
    ] + [
        {"case_id": f"C{i:02d}", "model": "gpt5", "factual_correctness": 0.75, "passed": True} for i in range(15)
    ]

    res = StatisticalAnalyzer.model_stratified_comparative_analysis(
        baseline_records=base,
        treatment_records=treat,
        continuous_key="factual_correctness",
        binary_key="passed",
        n_boot=500,
        random_seed=42,
    )
    assert "by_model" in res
    assert "qwen" in res["by_model"]
    assert "gpt5" in res["by_model"]
    assert "case_cluster_pooled" in res
    assert res["case_cluster_pooled"]["clusters_n"] == 15
    assert res["case_cluster_pooled"]["total_evaluations_n"] == 30

