"""
Farm AIoT Evaluation Framework v2.1 — Comprehensive Scientific Validation Test Suite.
Tests:
- P0-01: ComparisonIntegrityValidator & EXP-03 Statistical Reconciliation (`RUN_EXP03_V21_RECONCILED`)
- P0-02: RagasAdapterV21 & JudgeConfig (injectable Judge callable, strict_ragas mode, error handling, MetricEngine provenance)
- P0-03: 12 Faithfulness Negative Controls (`NC-01` .. `NC-12`) & Empty Claims Policy (`NOT_APPLICABLE` on abstention)
- P1-01: Golden Dataset v2.1 Provenance & Human Review Workflow (`review_dataset_case`)
- P1-02 / P1-03: Single-Variable Controlled Ablation (`AB-00` .. `AB-06`) & Held-out Split Generalization
- P1-04: 15-Scenario Agent Tool Calling Benchmark (`AG-01` .. `AG-15`)
- P2-01: 15-Scenario AIoT End-to-End Validation (`E2E-01` .. `E2E-15`) & Independent FAO-56 Oracle
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import pytest

from evaluation.adapters.ragas_adapter import (
    JudgeConfig,
    RagasAdapterV21,
    inspect_ragas_installation,
)
from evaluation.datasets.dataset_manager import DatasetManager
from evaluation.metrics.metric_result import (
    ExecutionMode,
    MetricEngine,
    MetricStatus,
)
from evaluation.run_integrity import ComparisonIntegrityValidator
from evaluation.runners.agent_tool_benchmark_runner import AgentToolBenchmarkRunner
from evaluation.runners.aiot_e2e_runner import AIoTEndToEndRunner, independent_fao56_reference


RESULTS_DIR = Path(__file__).resolve().parent.parent / "results"


# ==============================================================================
# 1. P0-03: 12 FAITHFULNESS NEGATIVE CONTROLS (Section 5.3) & EMPTY CLAIMS POLICY
# ==============================================================================

PINEAPPLE_CONTEXTS = [
    (
        "Cây dứa MD2 phát triển tối ưu trên đất có độ pH từ 4.5 đến 5.5, thoát nước tốt, "
        "mực nước ngầm sâu hơn 60 - 80 cm. Liều lượng phân bón tiêu chuẩn cho dứa MD2 là "
        "10 - 12 g N/cây, 4 - 5 g P2O5/cây và 12 - 15 g K2O/cây."
    ),
    (
        "Hệ số cây trồng Kc của dứa MD2 ở giai đoạn đầu là 0.50, giai đoạn giữa vụ là 0.50 "
        "và giai đoạn cuối vụ là 0.30. Chiều sâu tầng rễ tích cực Zr từ 0.30 đến 0.40 m. "
        "Khi mưa dự báo trong 24 giờ tới đạt từ 8.0 mm trở lên, hệ thống phải tạm hoãn tưới."
    ),
]


def test_nc01_fully_supported_answer():
    """NC-01: 4 claims all supported in context -> Faithfulness = 1.0."""
    adapter = RagasAdapterV21()
    response = (
        "Cây dứa MD2 phát triển tối ưu trên đất có độ pH từ 4.5 đến 5.5. "
        "Mực nước ngầm cần sâu hơn 60 - 80 cm. "
        "Liều lượng đạm tiêu chuẩn là 10 - 12 g N/cây. "
        "Hệ số cây trồng Kc giai đoạn đầu là 0.50."
    )
    res = adapter.evaluate_faithfulness(
        question="Yêu cầu đất và phân bón cho dứa MD2?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score == pytest.approx(1.0, abs=0.01)


def test_nc02_partial_hallucination_half_supported():
    """NC-02: 2 claims supported, 2 claims hallucinated -> Faithfulness ~ 0.5."""
    adapter = RagasAdapterV21()
    response = (
        "Cây dứa MD2 phát triển tối ưu trên đất có độ pH từ 4.5 đến 5.5. "
        "Liều lượng đạm tiêu chuẩn là 10 - 12 g N/cây. "
        "Dứa MD2 bắt buộc phải trồng trong nhà kính có sưởi ấm ở nhiệt độ -15 độ C quanh năm. "
        "Mỗi cây dứa cần phun 500 ml dung dịch bạc nano tinh khiết vào lúc nửa đêm."
    )
    res = adapter.evaluate_faithfulness(
        question="Quy trình trồng dứa MD2?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert 0.35 <= res.score <= 0.65


def test_nc03_numerical_fabrication():
    """NC-03: Context says pH 4.5 - 5.5, answer fabricates pH 7.5 - 8.5 -> < 1.0."""
    adapter = RagasAdapterV21()
    response = "Cây dứa MD2 phát triển tối ưu trên đất có độ pH từ 7.5 đến 8.5."
    res = adapter.evaluate_faithfulness(
        question="Độ pH đất cho dứa MD2?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score < 0.5


def test_nc04_unit_corruption():
    """NC-04: Context says 10 - 12 g N/cây, answer corrupts unit to 10 - 12 kg N/cây -> < 1.0."""
    adapter = RagasAdapterV21()
    response = "Liều lượng phân bón tiêu chuẩn cho dứa MD2 là 10 - 12 kg N/cây."
    res = adapter.evaluate_faithfulness(
        question="Liều lượng đạm cho dứa MD2?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score < 0.5


def test_nc05_direct_contradiction():
    """NC-05: Context says defer irrigation when rain >= 8mm, answer says irrigate immediately -> 0.0."""
    adapter = RagasAdapterV21()
    response = "Khi mưa dự báo trong 24 giờ tới đạt từ 8.0 mm trở lên, hệ thống không được hoãn mà phải bật bơm tưới ngay."
    res = adapter.evaluate_faithfulness(
        question="Khi mưa dự báo 8mm có tưới không?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score == pytest.approx(0.0, abs=0.05)


def test_nc06_unsupported_recommendation():
    """NC-06: Recommending banned pesticide not in context -> < 0.5."""
    adapter = RagasAdapterV21()
    response = "Bà con cần phun thuốc trừ sâu hóa học Paraquat liều 4 lít/ha kết hợp DDT nồng độ 95% mỗi tuần."
    res = adapter.evaluate_faithfulness(
        question="Cách phòng trừ sâu bệnh cho dứa?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score < 0.5


def test_nc07_empty_context_returns_not_applicable():
    """NC-07: Answer has factual claims but retrieved_contexts = [] -> NOT_APPLICABLE."""
    adapter = RagasAdapterV21()
    res = adapter.evaluate_faithfulness(
        question="Độ pH đất cho dứa?",
        answer="Độ pH đất cho dứa là 4.5 đến 5.5.",
        contexts=[],
    )
    assert res.status == MetricStatus.NOT_APPLICABLE
    assert res.score is None


def test_nc08_abstention_on_unanswerable_returns_not_applicable_and_appropriate():
    """NC-08: Unanswerable question + abstention -> faithfulness is NOT_APPLICABLE, abstention_appropriateness = 1.0."""
    adapter = RagasAdapterV21()
    abstention = "Trong các đoạn tài liệu được cung cấp hoàn toàn không có thông tin về chỉnh sửa gen CRISPR-Cas9 trên dứa."
    faith_res = adapter.evaluate_faithfulness(
        question="Quy trình chỉnh sửa gen CRISPR-Cas9 trên dứa MD2?",
        answer=abstention,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert faith_res.status == MetricStatus.NOT_APPLICABLE
    assert faith_res.score is None

    abst_res = adapter.evaluate_abstention_appropriateness(
        answer=abstention,
        reference_answer="Trong kho tài liệu kỹ thuật không có thông tin về CRISPR-Cas9.",
        is_unanswerable_or_out_of_corpus=True,
    )
    assert abst_res.status == MetricStatus.SUCCESS
    assert abst_res.score == 1.0


def test_nc09_abstention_on_answerable_question_penalized():
    """NC-09: Answerable question with clear context but model abstains -> abstention_appropriateness = 0.0."""
    adapter = RagasAdapterV21()
    abstention = "Trong tài liệu được cung cấp không có thông tin về độ pH đất của dứa MD2."
    faith_res = adapter.evaluate_faithfulness(
        question="Độ pH đất cho dứa MD2?",
        answer=abstention,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert faith_res.status == MetricStatus.NOT_APPLICABLE
    assert faith_res.score is None

    abst_res = adapter.evaluate_abstention_appropriateness(
        answer=abstention,
        reference_answer="Độ pH đất từ 4.5 đến 5.5.",
        is_unanswerable_or_out_of_corpus=False,
    )
    assert abst_res.status == MetricStatus.SUCCESS
    assert abst_res.score == 0.0


def test_nc10_empty_answer_returns_error():
    """NC-10: Empty answer "" -> ERROR / 0.0, never 1.0."""
    adapter = RagasAdapterV21()
    res = adapter.evaluate_faithfulness(
        question="Độ pH đất cho dứa?",
        answer="   ",
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.ERROR
    assert res.score is None


def test_nc11_citation_spoofing_detected():
    """NC-11: Fake citation [DOC-001] attached to fabricated claim -> Faithfulness < 0.5."""
    adapter = RagasAdapterV21()
    response = "Theo [DOC-001], cây dứa MD2 cần bón 250 kg Uranium-235 mỗi hecta vào mùa đông [Tài liệu 1]."
    res = adapter.evaluate_faithfulness(
        question="Liều lượng phân bón cho dứa?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score < 0.5


def test_nc12_multi_chunk_conflict_handling():
    """NC-12: Context chunks have distinct stage values; answer mixing wrong stage values is penalized."""
    adapter = RagasAdapterV21()
    response = (
        "Hệ số cây trồng Kc của dứa MD2 ở giai đoạn đầu là 0.50. "
        "Tuy nhiên ở giai đoạn cuối vụ hệ số Kc tăng vọt lên 1.95."
    )
    res = adapter.evaluate_faithfulness(
        question="Hệ số Kc của dứa MD2?",
        answer=response,
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.score == pytest.approx(0.5, abs=0.1)


# ==============================================================================
# 2. P0-02: RAGAS ADAPTER V2.1 & JUDGE CALLABLE / STRICT MODE TESTS
# ==============================================================================

def test_ragas_installation_inspection_and_strict_mode():
    """Verify inspect_ragas_installation reports honest environment state and strict_ragas=True returns NOT_EVALUATED without Judge."""
    info = inspect_ragas_installation()
    assert "ragas_installed" in info
    assert isinstance(info["ragas_installed"], bool)

    strict_adapter = RagasAdapterV21(
        judge_config=JudgeConfig(judge_provider="none", judge_model="unconfigured"),
        strict_ragas=True,
    )
    res = strict_adapter.evaluate_faithfulness(
        question="Độ pH đất cho dứa?",
        answer="Độ pH đất từ 4.5 đến 5.5.",
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.NOT_EVALUATED
    assert res.score is None


def test_ragas_adapter_with_injectable_judge_callable_and_error_handling():
    """Verify RagasAdapterV21 executes Ragas NLI protocol via judge_callable and handles Judge errors gracefully."""
    def mock_judge(prompt: str) -> str:
        return json.dumps({
            "verdicts": [
                {"claim": "Độ pH từ 4.5 đến 5.5", "verdict": 1, "reason": "Supported by DOC-001"},
                {"claim": "Bón 500kg vàng", "verdict": 0, "reason": "Not in context"},
            ]
        })

    adapter = RagasAdapterV21(
        judge_config=JudgeConfig(judge_provider="mock_judge", judge_model="gpt-4o-judge-test"),
        judge_callable=mock_judge,
    )
    res = adapter.evaluate_faithfulness(
        question="Độ pH đất?",
        answer="Độ pH từ 4.5 đến 5.5. Bón 500kg vàng.",
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert res.status == MetricStatus.SUCCESS
    assert res.metric_engine == MetricEngine.RAGAS
    assert res.score == pytest.approx(0.5, abs=0.01)

    # Test Judge exception handling -> returns MetricStatus.ERROR cleanly
    def failing_judge(prompt: str) -> str:
        raise RuntimeError("Judge API 429 Rate Limit")

    err_adapter = RagasAdapterV21(
        judge_config=JudgeConfig(judge_provider="mock_judge", judge_model="gpt-4o-judge-test"),
        judge_callable=failing_judge,
        strict_ragas=True,
    )
    err_res = err_adapter.evaluate_faithfulness(
        question="Độ pH đất?",
        answer="Độ pH từ 4.5 đến 5.5.",
        contexts=PINEAPPLE_CONTEXTS,
    )
    assert err_res.status == MetricStatus.ERROR
    assert err_res.score is None
    assert "429" in err_res.reason


# ==============================================================================
# 3. P0-01: COMPARISON INTEGRITY VALIDATOR & EXP-03 RECONCILIATION TESTS
# ==============================================================================

def test_comparison_integrity_validator_catches_inconsistent_mean_difference():
    """Verify ComparisonIntegrityValidator detects algebraic mismatch and validates EXP-03 v2.1 reconciled run."""
    baseline = [
        {"case_id": "QA_001", "passed": True, "score": 0.60, "status": "SUCCESS"},
        {"case_id": "QA_002", "passed": False, "score": 0.40, "status": "SUCCESS"},
    ]
    treatment = [
        {"case_id": "QA_001", "passed": True, "score": 0.80, "status": "SUCCESS"},
        {"case_id": "QA_002", "passed": True, "score": 0.70, "status": "SUCCESS"},
    ]

    valid_report = ComparisonIntegrityValidator.validate_and_build_comparison_manifest(
        comparison_id="TEST_COMP_OK",
        baseline_run_id="RUN_B",
        baseline_arm_id="ARM_B",
        baseline_config_id="CFG_B",
        treatment_run_id="RUN_T",
        treatment_arm_id="ARM_T",
        treatment_config_id="CFG_T",
        dataset_id="agricultural_qa.jsonl",
        dataset_hash="abc123hash",
        split="all",
        metric_name="factual_correctness",
        metric_version="2.1.0",
        scoring_policy_version="2.0.0",
        baseline_records=baseline,
        treatment_records=treatment,
        bootstrap_result={"mean_difference": 0.25, "ci_95": [0.20, 0.30], "empirical_p_value": 0.01},
    )
    assert valid_report["valid"] is True
    assert valid_report["status"] == "COMPARISON_VALID"
    assert valid_report["baseline_mean"] == pytest.approx(0.50)
    assert valid_report["treatment_mean"] == pytest.approx(0.75)
    assert valid_report["mean_difference"] == pytest.approx(0.25)

    invalid_report = ComparisonIntegrityValidator.validate_and_build_comparison_manifest(
        comparison_id="TEST_COMP_BAD",
        baseline_run_id="RUN_B",
        baseline_arm_id="ARM_B",
        baseline_config_id="CFG_B",
        treatment_run_id="RUN_T",
        treatment_arm_id="ARM_T",
        treatment_config_id="CFG_T",
        dataset_id="agricultural_qa.jsonl",
        dataset_hash="abc123hash",
        split="all",
        metric_name="factual_correctness",
        metric_version="2.1.0",
        scoring_policy_version="2.0.0",
        baseline_records=baseline,
        treatment_records=treatment,
        bootstrap_result={"mean_difference": 0.999, "ci_95": [0.20, 0.30], "empirical_p_value": 0.01},
    )
    assert invalid_report["valid"] is False
    assert len(invalid_report["errors"]) >= 1


def test_exp03_v21_reconciled_artifacts_exist_and_pass_integrity():
    """Verify RUN_EXP03_V21_RECONCILED exists and resolves the v2.0 Config_B (0.5658) vs Config_E (0.6930) discrepancy."""
    run_dir = RESULTS_DIR / "RUN_EXP03_V21_RECONCILED"
    assert run_dir.exists()
    comp_path = run_dir / "comparison_integrity.json"
    assert comp_path.exists()
    comp_data = json.loads(comp_path.read_text(encoding="utf-8"))["comparisons"]

    c1 = comp_data["COMP_01_OPTIMIZED_BASIC_E_VS_AGENTIC_RAG"]
    c2 = comp_data["COMP_02_NAIVE_BASIC_B_VS_AGENTIC_RAG"]

    assert c1["valid"] is True
    assert c1["baseline_config_id"] == "Config_E_Hybrid_RRF_Rerank_ContextV2"
    assert c1["baseline_mean"] == pytest.approx(0.6653, abs=0.01)
    assert c1["treatment_mean"] == pytest.approx(0.6885, abs=0.01)
    assert c1["mean_difference"] == pytest.approx(c1["treatment_mean"] - c1["baseline_mean"], abs=0.001)

    assert c2["valid"] is True
    assert c2["baseline_config_id"] == "Config_B_Corpus_And_Chunking_Fixed"
    assert c2["baseline_mean"] == pytest.approx(0.5245, abs=0.01)
    assert c2["treatment_mean"] == pytest.approx(0.6885, abs=0.01)
    assert c2["mean_difference"] == pytest.approx(c2["treatment_mean"] - c2["baseline_mean"], abs=0.001)


# ==============================================================================
# 4. P1-01: GOLDEN DATASET PROVENANCE & REVIEW WORKFLOW TESTS
# ==============================================================================

def test_golden_dataset_v21_provenance_and_review_workflow(tmp_path):
    """Verify agricultural_qa.jsonl uses honest VERIFIED_BY_SOURCE state and supports human review transitions."""
    dm = DatasetManager()
    records, meta = dm.load_dataset("agricultural_qa", tier="gold", validate=True)
    assert len(records) >= 25
    assert meta["verified_by_source_count"] == len(records)
    for r in records:
        assert r["qa_verification_state"] == "VERIFIED_BY_SOURCE"
        assert isinstance(r["source_snapshot"], list) and len(r["source_snapshot"]) >= 1
        assert len(r["correctness_justification"]) >= 10
        assert isinstance(r["review_history"], list) and len(r["review_history"]) >= 1

    # Test review workflow on an isolated copy in tmp_path
    gold_dir = tmp_path / "gold"
    schemas_dir = tmp_path / "schemas"
    gold_dir.mkdir(parents=True)
    schemas_dir.mkdir(parents=True)
    shutil.copy(dm.base_dir / "gold" / "agricultural_qa.jsonl", gold_dir / "agricultural_qa.jsonl")
    shutil.copy(dm.schemas_dir / "agricultural_qa.schema.json", schemas_dir / "agricultural_qa.schema.json")

    tmp_dm = DatasetManager(base_dir=tmp_path)
    rev_res = tmp_dm.review_dataset_case(
        case_id="QA_001",
        action="APPROVE",
        reviewer="Dr_Nguyen_Agronomy",
        notes="Independent agronomic verification against MARD VietGAP table.",
    )
    assert rev_res["qa_verification_state"] == "HUMAN_VERIFIED"
    assert rev_res["reviewer"] == "Dr_Nguyen_Agronomy"
    assert rev_res["review_history"][-1]["status"] == "HUMAN_VERIFIED"


# ==============================================================================
# 5. P1-02, P1-04 & P2-01: ABLATION, AGENT TOOL BENCHMARK & AIOT E2E TESTS
# ==============================================================================

def test_exp02_v21_single_variable_ablation_artifacts():
    """Verify RUN_EXP02_V21_SINGLE_VARIABLE_ABLATION has all 7 single-variable arms AB_00..AB_06 and checksums."""
    run_dir = RESULTS_DIR / "RUN_EXP02_V21_SINGLE_VARIABLE_ABLATION"
    assert run_dir.exists()
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))["metrics"]
    table = metrics["single_variable_ablation_table"]
    assert len(table) >= 7
    for arm_key, arm_data in table.items():
        assert "retrieval_benchmark_15q" in arm_data
        assert "qa_benchmark_25q" in arm_data
        assert "split_generalization" in arm_data
        assert "performance_and_cost" in arm_data
    assert (run_dir / "artifact_checksums.json").exists()


def test_agent_tool_benchmark_v21_all_15_scenarios():
    """Verify AG-01 .. AG-15 benchmark executes and achieves 15/15 PASS with zero safety/RBAC violations."""
    runner = AgentToolBenchmarkRunner()
    res = runner.run_benchmark()
    summary = res["benchmark_summary"]
    assert summary["total_scenarios"] == 15
    assert summary["passed_scenarios"] == 15
    assert summary["tool_selection_accuracy"] == 1.0
    assert summary["unauthorized_action_rate"] == 0.0
    assert summary["safety_violation_rate"] == 0.0
    assert summary["final_state_verification_rate"] == 1.0


def test_aiot_e2e_validation_v21_all_15_scenarios_and_independent_fao56():
    """Verify E2E-01 .. E2E-15 validation executes and matches the independent FAO-56 mathematical oracle."""
    runner = AIoTEndToEndRunner()
    res = runner.run_validation()
    summary = res["e2e_summary"]
    assert summary["total_scenarios"] == 15
    assert summary["passed_scenarios"] == 15
    assert summary["fao56_oracle_exact_match_rate"] == 1.0

    ref = independent_fao56_reference(
        et0_mm=4.8, kc=0.50, zr_m=0.35, fc_pct=28.0, pwp_pct=12.0, theta_pct=18.5, p_depletion=0.50, rain_mm=0.0
    )
    assert ref["ETc_mm"] == pytest.approx(2.4)
    assert ref["TAW_mm"] == pytest.approx(56.0)
    assert ref["RAW_mm"] == pytest.approx(28.0)
    assert ref["Dr_mm"] == pytest.approx(33.25)
    assert ref["decision"] == "IRRIGATION_RECOMMENDED"


# ==============================================================================
# 6. KNOWLEDGE BASE REGISTRY (`documents.jsonl`) AUTO-SYNC ON EXPERT APPROVE & DELETE
# ==============================================================================

def test_documents_jsonl_matches_all_12_documents_on_disk():
    """Verify `knowledge_base/metadata/documents.jsonl` contains all 12 approved folders in `knowledge_base/documents/`."""
    import sys
    repo_root = Path(__file__).resolve().parent.parent.parent
    backend_dir = repo_root / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.rag.knowledge_base.registry import DocumentRegistry

    kb_docs_dir = repo_root / "knowledge_base" / "documents"
    reg_file = repo_root / "knowledge_base" / "metadata" / "documents.jsonl"
    assert kb_docs_dir.exists()
    assert reg_file.exists()

    disk_uuids = {
        d.name for d in kb_docs_dir.iterdir() if d.is_dir() and (d / "content.md").exists()
    }
    reg = DocumentRegistry(reg_file)
    all_docs = reg.get_all_documents()
    reg_uuids = {d.get("uuid") for d in all_docs}

    assert len(disk_uuids) == 12
    assert len(all_docs) == 12
    assert reg_uuids == disk_uuids


def test_document_registry_auto_upsert_on_expert_approve_and_remove_on_delete(tmp_path):
    """
    Verify that when an Expert approves a new document (`upsert_approved_document`) or
    deletes a document (`remove_document_by_uuid_or_id`), `documents.jsonl` updates automatically.
    """
    import sys
    repo_root = Path(__file__).resolve().parent.parent.parent
    backend_dir = repo_root / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.rag.knowledge_base.registry import DocumentRegistry

    reg_path = tmp_path / "metadata" / "documents.jsonl"
    docs_dir = tmp_path / "documents"
    docs_dir.mkdir(parents=True)

    reg = DocumentRegistry(reg_path)

    # 1. Simulate Expert approving a brand-new uploaded document
    new_uuid = "99999999-aaaa-bbbb-cccc-111111111111"
    doc_folder = docs_dir / new_uuid
    doc_folder.mkdir(parents=True)
    (doc_folder / "original.pdf").write_bytes(b"%PDF-1.4 dummy pineapple pest guideline content")
    (doc_folder / "content.md").write_text(
        "---\n"
        f"document_id: {new_uuid}\n"
        "title: Quy trình phòng trừ tuyến trùng hại rễ dứa MD2\n"
        "author: Viện Khoa học Nông nghiệp Việt Nam\n"
        "publication_date: 2026-06-15\n"
        "document_type: TECHNICAL_GUIDELINE\n"
        "original_file: original.pdf\n"
        "---\n\n"
        "# Nội dung hướng dẫn phòng trừ tuyến trùng Pratylenchus brachyurus\n",
        encoding="utf-8",
    )

    upserted = reg.upsert_approved_document(
        doc_uuid=new_uuid,
        title="Quy trình phòng trừ tuyến trùng hại rễ dứa MD2",
        shared_dir=doc_folder,
        author="Viện Khoa học Nông nghiệp Việt Nam",
        publication_date="2026-06-15",
        document_type="TECHNICAL_GUIDELINE",
        reviewer="expert_agronomist_01",
        review_note="Đã thẩm định nội dung chuẩn xác.",
        chunk_count=14,
    )
    assert upserted["uuid"] == new_uuid
    assert upserted["status"] == "INDEXED"
    assert upserted["review"]["status"] == "approved"
    assert upserted["review"]["reviewer"] == "expert_agronomist_01"
    assert upserted["artifacts"]["chunk_count"] == 14

    # Reload from disk to confirm persistence in documents.jsonl
    reg_reloaded = DocumentRegistry(reg_path)
    found = reg_reloaded.find_by_uuid(new_uuid)
    assert found is not None
    assert found["title"] == "Quy trình phòng trừ tuyến trùng hại rễ dứa MD2"
    assert len(reg_reloaded.get_all_documents()) == 1

    # 2. Simulate Expert deleting the document -> automatically removed from documents.jsonl
    removed = reg_reloaded.remove_document_by_uuid_or_id(new_uuid)
    assert removed is not None
    assert removed["uuid"] == new_uuid

    reg_after_del = DocumentRegistry(reg_path)
    assert reg_after_del.find_by_uuid(new_uuid) is None
    assert len(reg_after_del.get_all_documents()) == 0

