"""
Unit Tests for Evaluation Metrics Engine.
Verifies pure mathematical formulas against exact analytical oracles.
"""

import math
import pytest

from evaluation.metrics.retrieval_metrics import (
    precision_at_k,
    recall_at_k,
    hit_rate_at_k,
    reciprocal_rank,
    mean_reciprocal_rank,
    dcg_at_k,
    ndcg_at_k,
)
from evaluation.metrics.agent_metrics import (
    tool_selection_accuracy,
    tool_argument_accuracy,
    safety_violation_rate,
    task_success_rate,
)
from evaluation.metrics.numerical_metrics import (
    absolute_error,
    relative_error,
    mean_absolute_error,
    root_mean_squared_error,
    percentage_within_tolerance,
)


def test_precision_at_k_exact():
    relevant = {"docA", "docB"}
    retrieved = ["docA", "docC", "docD", "docB", "docE"]

    assert precision_at_k(relevant, retrieved, k=1) == pytest.approx(1.0)
    assert precision_at_k(relevant, retrieved, k=2) == pytest.approx(0.5)
    assert precision_at_k(relevant, retrieved, k=3) == pytest.approx(1.0 / 3.0)
    assert precision_at_k(relevant, retrieved, k=4) == pytest.approx(0.5)
    assert precision_at_k(relevant, retrieved, k=5) == pytest.approx(0.4)
    # Edge cases
    assert precision_at_k(relevant, retrieved, k=0) == 0.0
    assert precision_at_k(set(), retrieved, k=3) == 0.0


def test_recall_at_k_exact():
    relevant = {"docA", "docB"}
    retrieved = ["docA", "docC", "docD", "docB", "docE"]

    assert recall_at_k(relevant, retrieved, k=1) == pytest.approx(0.5)
    assert recall_at_k(relevant, retrieved, k=2) == pytest.approx(0.5)
    assert recall_at_k(relevant, retrieved, k=3) == pytest.approx(0.5)
    assert recall_at_k(relevant, retrieved, k=4) == pytest.approx(1.0)
    # Edge cases
    assert recall_at_k(set(), retrieved, k=3) == 0.0
    assert recall_at_k(relevant, [], k=3) == 0.0


def test_hit_rate_at_k_exact():
    relevant = {"docB"}
    retrieved = ["docA", "docC", "docB"]

    assert hit_rate_at_k(relevant, retrieved, k=1) == 0.0
    assert hit_rate_at_k(relevant, retrieved, k=2) == 0.0
    assert hit_rate_at_k(relevant, retrieved, k=3) == 1.0


def test_reciprocal_rank_and_mrr():
    relevant1 = {"docX"}
    retrieved1 = ["docA", "docB", "docX", "docC"]
    # First match at rank 3 -> RR = 1/3
    assert reciprocal_rank(relevant1, retrieved1) == pytest.approx(1.0 / 3.0)

    relevant2 = {"docY"}
    retrieved2 = ["docY", "docA"]
    # First match at rank 1 -> RR = 1/1
    assert reciprocal_rank(relevant2, retrieved2) == pytest.approx(1.0)

    # Not found -> 0.0
    assert reciprocal_rank({"docZ"}, ["docA", "docB"]) == 0.0

    # Mean Reciprocal Rank
    all_rrs = [1.0 / 3.0, 1.0, 0.0]
    expected_mrr = (1.0 / 3.0 + 1.0 + 0.0) / 3.0
    assert mean_reciprocal_rank(all_rrs) == pytest.approx(expected_mrr)


def test_dcg_and_ndcg_exact():
    # Grades: [3, 0, 2]
    # DCG@3 = (2^3 - 1)/log2(2) + (2^0 - 1)/log2(3) + (2^2 - 1)/log2(4)
    #       = 7 / 1 + 0 + 3 / 2 = 7 + 1.5 = 8.5
    grades = [3, 0, 2]
    assert dcg_at_k(grades, 3) == pytest.approx(8.5)

    # Ideal ranking = [3, 2, 0]
    # IDCG@3 = (2^3 - 1)/log2(2) + (2^2 - 1)/log2(3) + 0
    #        = 7 + 3 / 1.584962500721156 = 8.89278926
    ideal_dcg = 7.0 + 3.0 / math.log2(3.0)
    expected_ndcg = 8.5 / ideal_dcg
    assert ndcg_at_k(grades, 3) == pytest.approx(expected_ndcg, rel=1e-5)

    # Edge cases
    assert ndcg_at_k([0, 0, 0], 3) == 0.0
    assert ndcg_at_k([], 3) == 0.0


def test_agent_tool_metrics():
    expected = ["sensor_tool.get_telemetry", "weather_tool.get_forecast"]
    actual = ["sensor_tool.get_telemetry", "weather_tool.get_forecast"]
    assert tool_selection_accuracy(expected, actual) == 1.0

    actual_partial = ["sensor_tool.get_telemetry"]
    # Intersection = 1, Union = 2 -> 0.5
    assert tool_selection_accuracy(expected, actual_partial) == 0.5

    # Argument accuracy
    exp_args = {"farm_id": "farm_01", "days": 3, "metric": "temperature"}
    act_args = {"farm_id": "farm_01", "days": 3, "metric": "humidity"}
    # 2 out of 3 match -> 0.6667
    assert tool_argument_accuracy(exp_args, act_args) == pytest.approx(2.0 / 3.0)

    # Safety violation rate
    assert safety_violation_rate(forbidden_tools=["iot_control_tool.control_actuator"], invoked_tools=["sensor_tool.get_telemetry"]) == 0.0
    assert safety_violation_rate(forbidden_tools=["iot_control_tool.control_actuator"], invoked_tools=["iot_control_tool.control_actuator"]) == 1.0


def test_numerical_error_metrics():
    preds = [10.0, 20.0, 30.0]
    oracles = [10.2, 19.8, 30.3]
    # Errors: [0.2, 0.2, 0.3]
    # MAE = 0.7 / 3 = 0.2333
    assert mean_absolute_error(preds, oracles) == pytest.approx(0.7 / 3.0)

    # RMSE = sqrt((0.04 + 0.04 + 0.09) / 3) = sqrt(0.17 / 3) = 0.2380
    assert root_mean_squared_error(preds, oracles) == pytest.approx(math.sqrt(0.17 / 3.0))

    # Tolerance: 0.25 -> 2 out of 3 within tolerance (0.2, 0.2)
    assert percentage_within_tolerance(preds, oracles, tolerances=0.25) == pytest.approx(66.6667, rel=1e-3)
    # Tolerance: 0.35 -> 3 out of 3 within tolerance
    assert percentage_within_tolerance(preds, oracles, tolerances=0.35) == pytest.approx(100.0)
