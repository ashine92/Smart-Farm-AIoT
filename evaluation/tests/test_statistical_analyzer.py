"""
Comprehensive Unit Tests for Phase 3 Statistical Engine (`StatisticalAnalyzer`).
Verifies all 10 required synthetic statistical scenarios:
1. All deltas = 0
2. All deltas > 0
3. All deltas < 0
4. Small sample n = 5 (historical Run 1 & Run 2 verification)
5. Presence of outlier
6. Missing / NOT_APPLICABLE / ERROR metrics in pairs
7. Duplicate or unpairable case_id detection
8. McNemar b = 0, c = 1
9. McNemar b = 1, c = 0
10. Order invariance under identical seed when record order is shuffled
"""

import pytest
from evaluation.statistics.statistical_analyzer import StatisticalAnalyzer


def test_1_all_deltas_zero():
    base = [0.5, 0.6, 0.7, 0.8, 0.9]
    treat = [0.5, 0.6, 0.7, 0.8, 0.9]
    res = StatisticalAnalyzer.paired_bootstrap_ci(base, treat, n_boot=1000, random_seed=42)
    assert res["mean_difference"] == 0.0
    assert res["ci_lower"] == 0.0
    assert res["ci_upper"] == 0.0
    assert res["p_value"] == 1.0
    assert res["statistically_significant"] is False


def test_2_all_deltas_positive():
    base = [0.2, 0.3, 0.4, 0.25, 0.35, 0.3, 0.4, 0.2, 0.3, 0.35]
    treat = [x + 0.4 for x in base]
    res = StatisticalAnalyzer.paired_bootstrap_ci(base, treat, n_boot=2000, random_seed=42)
    assert res["mean_difference"] == pytest.approx(0.4)
    assert res["ci_lower"] > 0.0
    assert res["ci_upper"] > 0.0
    assert res["p_value"] < 0.05
    assert res["statistically_significant"] is True


def test_3_all_deltas_negative():
    base = [0.8, 0.9, 0.75, 0.85, 0.95, 0.8, 0.7, 0.88, 0.92, 0.81]
    treat = [x - 0.35 for x in base]
    res = StatisticalAnalyzer.paired_bootstrap_ci(base, treat, n_boot=2000, random_seed=42)
    assert res["mean_difference"] == pytest.approx(-0.35)
    assert res["ci_lower"] < 0.0
    assert res["ci_upper"] < 0.0
    assert res["p_value"] < 0.05
    assert res["statistically_significant"] is True


def test_4_small_sample_n_equals_5():
    # Historical Run 1 scores
    base = [0.6667, 0.3333, 0.6667, 0.3333, 1.0]
    treat = [0.3333, 0.3333, 0.6667, 0.3333, 1.0]
    res = StatisticalAnalyzer.paired_bootstrap_ci(base, treat, n_boot=1000, random_seed=42)
    assert res["valid_pair_count"] == 5
    assert res["mean_difference"] == pytest.approx(-0.0667, abs=1e-4)
    assert res["small_sample_warning"] is True
    assert res["statistically_significant"] is False


def test_5_outlier_handling():
    base = [0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.50, 0.00]
    treat = [0.52, 0.51, 0.50, 0.52, 0.51, 0.50, 0.51, 0.52, 0.50, 1.00]
    res = StatisticalAnalyzer.paired_bootstrap_ci(base, treat, n_boot=1000, random_seed=42)
    assert res["valid_pair_count"] == 10
    assert res["mean_difference"] > res["median_difference"]
    assert res["std_difference"] > 0.25


def test_6_missing_metrics_filtered_cleanly():
    base = [
        {"case_id": "QA_001", "score": 0.5},
        {"case_id": "QA_002", "score": None},  # e.g. ERROR or NOT_APPLICABLE
        {"case_id": "QA_003", "score": 0.6},
        {"case_id": "QA_004", "score": 0.4},
    ]
    treat = [
        {"case_id": "QA_001", "score": 0.8},
        {"case_id": "QA_002", "score": 0.9},
        {"case_id": "QA_003", "score": None},
        {"case_id": "QA_004", "score": 0.7},
    ]
    res = StatisticalAnalyzer.paired_bootstrap_ci(base, treat, n_boot=500, random_seed=42)
    assert res["valid_pair_count"] == 2
    assert res["dropped_pair_count"] == 2
    assert res["dropped_case_ids"] == ["QA_002", "QA_003"]
    assert res["paired_case_ids"] == ["QA_001", "QA_004"]
    assert res["mean_difference"] == pytest.approx(0.3)


def test_7_duplicate_or_unpairable_case_id_raises_error():
    dup_base = [
        {"case_id": "QA_001", "score": 0.5},
        {"case_id": "QA_001", "score": 0.6},
    ]
    treat = [
        {"case_id": "QA_001", "score": 0.8},
        {"case_id": "QA_002", "score": 0.9},
    ]
    with pytest.raises(ValueError, match="Duplicate case_id"):
        StatisticalAnalyzer.paired_bootstrap_ci(dup_base, treat)

    unpairable_base = [
        {"case_id": "QA_001", "score": 0.5},
        {"case_id": "QA_003", "score": 0.6},
    ]
    with pytest.raises(ValueError, match="Unpairable case_ids"):
        StatisticalAnalyzer.paired_bootstrap_ci(unpairable_base, treat)


def test_8_mcnemar_b_0_c_1():
    # Run 1 case-level pass outcomes: QA_001(T->F), QA_002(F->F), QA_003(T->T), QA_004(F->F), QA_005(T->T)
    base_pass = [True, False, True, False, True]
    treat_pass = [False, False, True, False, True]
    res = StatisticalAnalyzer.mcnemar_test(base_pass, treat_pass)
    assert res["a_both_pass"] == 2
    assert res["b_treatment_only"] == 0
    assert res["c_baseline_only"] == 1
    assert res["d_both_fail"] == 2
    assert res["discordant_pairs"] == 1
    assert res["method"] == "exact_binomial"
    assert res["exact_p_value"] == 1.0
    assert res["p_value"] == 1.0
    assert res["paired_pass_rate_difference"] == pytest.approx(-0.2)


def test_9_mcnemar_b_1_c_0():
    # Run 2 case-level pass outcomes: QA_001(T->T), QA_002(F->F), QA_003(F->T), QA_004(F->F), QA_005(T->T)
    base_pass = [True, False, False, False, True]
    treat_pass = [True, False, True, False, True]
    res = StatisticalAnalyzer.mcnemar_test(base_pass, treat_pass)
    assert res["a_both_pass"] == 2
    assert res["b_treatment_only"] == 1
    assert res["c_baseline_only"] == 0
    assert res["d_both_fail"] == 2
    assert res["discordant_pairs"] == 1
    assert res["method"] == "exact_binomial"
    assert res["exact_p_value"] == 1.0
    assert res["p_value"] == 1.0
    assert res["paired_pass_rate_difference"] == pytest.approx(0.2)


def test_10_same_seed_shuffled_record_order_invariance():
    base_ordered = [
        {"case_id": "QA_001", "score": 0.2},
        {"case_id": "QA_002", "score": 0.5},
        {"case_id": "QA_003", "score": 0.1},
        {"case_id": "QA_004", "score": 0.8},
        {"case_id": "QA_005", "score": 0.4},
    ]
    treat_ordered = [
        {"case_id": "QA_001", "score": 0.9},
        {"case_id": "QA_002", "score": 0.4},
        {"case_id": "QA_003", "score": 0.7},
        {"case_id": "QA_004", "score": 0.85},
        {"case_id": "QA_005", "score": 0.6},
    ]
    # Shuffled order for both baseline and treatment
    base_shuffled = [base_ordered[3], base_ordered[1], base_ordered[4], base_ordered[0], base_ordered[2]]
    treat_shuffled = [treat_ordered[2], treat_ordered[4], treat_ordered[0], treat_ordered[3], treat_ordered[1]]

    res1 = StatisticalAnalyzer.paired_bootstrap_ci(base_ordered, treat_ordered, n_boot=1000, random_seed=12345)
    res2 = StatisticalAnalyzer.paired_bootstrap_ci(base_shuffled, treat_shuffled, n_boot=1000, random_seed=12345)

    assert res1["mean_difference"] == res2["mean_difference"]
    assert res1["ci_lower"] == res2["ci_lower"]
    assert res1["ci_upper"] == res2["ci_upper"]
    assert res1["p_value"] == res2["p_value"]
    assert res1["paired_case_ids"] == res2["paired_case_ids"]

