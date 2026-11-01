"""
Unit Tests for Phase 2 Metrics Engine:
- Faithfulness NOT_APPLICABLE on No-RAG / empty context
- Empty response -> ERROR status (never score=1.0)
- Entity Coverage & Factual Correctness across all 9 required agronomic test scenarios:
  1. All entities present, accurate content
  2. All entities present, wrong formula (ETc = ETo / Kc)
  3. Missing critical entity
  4. Entities present, wrong causal/relational direction
  5. Reversed physiological state (khí khổng mở ban ngày, đóng ban đêm)
  6. Negation / abstention changing meaning
  7. Wrong numeric value (pH 7.5 - 8.5 instead of 4.5 - 5.5)
  8. Wrong unit (10 kg N instead of 10 g N; while 30-60 cm == 0.30-0.60 m passes)
  9. Semantically equivalent phrasing in Vietnamese
- Configurable PASS/FAIL ScoringPolicy & FailureTaxonomy
"""

import pytest
from evaluation.metrics.metric_result import (
    CaseEvaluationStatus,
    MetricResult,
    MetricStatus,
    aggregate_metric_results,
)
from evaluation.metrics.ragas_adapter import (
    RagasEvaluationAdapter,
    compute_entity_coverage_detailed,
)
from evaluation.metrics.scoring_policy import FailureTaxonomy, ScoringPolicy


def test_faithfulness_not_applicable_when_no_context():
    adapter = RagasEvaluationAdapter()
    # No-RAG with non-empty response must return NOT_APPLICABLE and score=None (never 0.0)
    res_no_rag = adapter.evaluate_faithfulness_result(
        "Cây dứa MD2 cần đất tơi xốp, thoát nước tốt và độ pH 4.5 - 5.5.",
        contexts=[],
        arm="NO_RAG",
    )
    assert res_no_rag.status == MetricStatus.NOT_APPLICABLE
    assert res_no_rag.score is None
    assert adapter.calculate_faithfulness("Câu trả lời bất kỳ", []) is None


def test_empty_response_returns_error_not_perfect_one():
    adapter = RagasEvaluationAdapter()
    # Fixes historical Run 2 bug where empty string response got faithfulness=1.0 and relevancy=1.0
    faith = adapter.evaluate_faithfulness_result("", contexts=["Tài liệu mẫu"], arm="BASIC_RAG")
    assert faith.status == MetricStatus.ERROR
    assert faith.score is None

    rel = adapter.evaluate_response_relevancy_result("Câu hỏi về dứa MD2?", "")
    assert rel.status == MetricStatus.ERROR
    assert rel.score is None

    fact = adapter.evaluate_factual_correctness_result("", "Câu trả lời chuẩn", required_facts=["pH 4.5 - 5.5"])
    assert fact.status == MetricStatus.ERROR
    assert fact.score is None


def test_aggregate_metric_results_excludes_not_applicable_and_error():
    results = [
        MetricResult("faithfulness", 0.8, MetricStatus.SUCCESS),
        MetricResult("faithfulness", 1.0, MetricStatus.SUCCESS),
        MetricResult("faithfulness", None, MetricStatus.NOT_APPLICABLE),
        MetricResult("faithfulness", None, MetricStatus.ERROR),
    ]
    agg = aggregate_metric_results(results, metric_name="faithfulness")
    assert agg["valid_sample_count"] == 2
    assert agg["not_applicable_count"] == 1
    assert agg["error_count"] == 1
    assert agg["mean"] == pytest.approx(0.9)
    # Completion rate = 2 valid out of 3 applicable (total 4 - 1 NOT_APPLICABLE)
    assert agg["completion_rate"] == pytest.approx(2.0 / 3.0, rel=1e-3)


# ============================================================================
# 9 REQUIRED SCENARIOS FOR ENTITY COVERAGE & FACTUAL SCORING (PHASE 2.3)
# ============================================================================

def test_scenario_1_all_entities_accurate_content():
    """Scenario 1: Đủ entity, nội dung đúng."""
    entities = ["pH 4.5 - 5.5|pH 5.6 - 6.0", "đất thịt nhẹ", "thoát nước tốt"]
    resp = "Dứa MD2 sinh trưởng tốt trên đất thịt nhẹ, thoát nước tốt với độ pH 4.5 - 5.5."
    res = compute_entity_coverage_detailed(resp, entities)
    assert res["score"] == 1.0
    assert len(res["matched_entities"]) == 3
    assert len(res["contradictions"]) == 0


def test_scenario_2_all_entities_but_wrong_formula():
    """Scenario 2: Đủ entity nhưng công thức sai (ETc = ETo / Kc)."""
    entities = ["ETc", "ETo", "Kc"]
    resp = "Để tính lượng nước tưới theo FAO-56, ta dùng các đại lượng ETc, ETo và Kc theo công thức ETc = ETo / Kc."
    res = compute_entity_coverage_detailed(resp, entities)
    assert len(res["contradictions"]) >= 1
    assert res["score"] <= 0.25

    policy = ScoringPolicy()
    case = {
        "case_id": "TEST_FORMULA",
        "question": "Công thức tính ETc từ ETo và Kc là gì?",
        "reference_answer": "Công thức tính bốc thoát hơi nước cây trồng là ETc = ETo * Kc.",
        "required_facts": entities,
    }
    outcome = policy.evaluate_case(case, resp, arm="NO_RAG")
    assert outcome["status"] == CaseEvaluationStatus.FAIL.value
    assert outcome["passed"] is False
    assert outcome["failure_taxonomy"] == FailureTaxonomy.FORMULA_OR_FACTUAL_CONTRADICTION.value


def test_scenario_3_missing_critical_entity():
    """Scenario 3: Thiếu entity quan trọng."""
    entities = ["Phytophthora", "lên luống cao", "Fosetyl-aluminium", "Metalaxyl"]
    resp = "Bệnh thối nõn dứa do nấm Phytophthora gây ra."
    res = compute_entity_coverage_detailed(resp, entities)
    assert res["score"] == pytest.approx(0.25)
    assert "Fosetyl-aluminium" in res["missing_entities"]
    assert "Metalaxyl" in res["missing_entities"]


def test_scenario_4_entities_present_wrong_relation():
    """Scenario 4: Có entity nhưng quan hệ sai (vi khuẩn Rhizoctonia/Phytophthora)."""
    entities = ["Phytophthora", "thối nõn"]
    resp = "Bệnh thối nõn dứa là do vi khuẩn Phytophthora gây ra."
    res = compute_entity_coverage_detailed(resp, entities)
    assert len(res["contradictions"]) >= 1
    assert res["score"] <= 0.25


def test_scenario_5_reversed_relation_or_state():
    """Scenario 5: Đảo chiều quan hệ / trạng thái sinh lý (khí khổng mở ban ngày, đóng ban đêm)."""
    entities = ["quang hợp CAM", "khí khổng đóng ban ngày", "mở ban đêm", "giảm thoát hơi nước"]
    resp = "Cây dứa quang hợp CAM có khí khổng mở ban ngày và khí khổng đóng ban đêm để giảm thoát hơi nước."
    res = compute_entity_coverage_detailed(resp, entities)
    assert len(res["contradictions"]) >= 1
    assert res["score"] <= 0.25


def test_scenario_6_negation_or_refusal_changes_meaning():
    """Scenario 6: Phủ định hoặc câu từ chối trả lời lặp lại từ khóa câu hỏi."""
    entities = ["quang hợp CAM", "khí khổng đóng ban ngày", "mở ban đêm", "giảm thoát hơi nước"]
    # Exact refusal pattern from historical Run 1 & Run 2 QA_005
    refusal_resp = (
        "Trong các đoạn tài liệu được cung cấp không có thông tin về cơ chế quang hợp CAM "
        "của cây dứa, việc khí khổng đóng ban ngày mở ban đêm hay giảm thoát hơi nước."
    )
    res = compute_entity_coverage_detailed(refusal_resp, entities)
    assert res["score"] == 0.0

    # Local negation on soil drainage
    neg_resp = "Cây dứa chịu hạn tốt nên không cần thoát nước tốt."
    res_neg = compute_entity_coverage_detailed(neg_resp, ["thoát nước tốt"])
    assert res_neg["score"] == 0.0


def test_scenario_7_wrong_numeric_value():
    """Scenario 7: Sai giá trị số (pH 7.5 - 8.5 thay vì pH 4.5 - 5.5)."""
    entities = ["pH 4.5 - 5.5"]
    resp = "Độ pH đất thích hợp nhất cho cây dứa MD2 là pH 7.5 - 8.5."
    res = compute_entity_coverage_detailed(resp, entities)
    assert res["score"] == 0.0


def test_scenario_8_wrong_unit_vs_equivalent_unit():
    """Scenario 8: Sai đơn vị (10kg N thay vì 10g N -> FAIL; 30-60 cm tương đương 0.30-0.60 m -> PASS)."""
    # Wrong unit: kg instead of g
    res_wrong = compute_entity_coverage_detailed("Bón cho mỗi cây dứa 10kg N và 5kg P2O5.", ["10g N", "5g P2O5"])
    assert res_wrong["score"] == 0.0

    # Equivalent unit conversion: 30-60 cm == 0.30-0.60 m
    res_equiv = compute_entity_coverage_detailed(
        "Chiều sâu bộ rễ tích cực của dứa là 30 - 60 cm.",
        ["0.30-0.60 m"],
    )
    assert res_equiv["score"] == 1.0


def test_scenario_9_semantically_equivalent_vietnamese_phrasing():
    """Scenario 9: Câu trả lời tương đương về nghĩa nhưng khác cách diễn đạt (dấu phẩy thập phân, từ đồng nghĩa)."""
    entities = ["pH 4.5 - 5.5|pH 5.6 - 6.0", "đất thịt nhẹ", "thoát nước tốt"]
    resp = (
        "Theo hướng dẫn kỹ thuật, cây dứa MD2 phát triển tối ưu ở độ chua pH từ 5,6 đến 6,0 "
        "trên nền đất tơi xốp có kết cấu dạng hạt và hạn chế ngập úng."
    )
    res = compute_entity_coverage_detailed(resp, entities)
    assert res["score"] == 1.0

