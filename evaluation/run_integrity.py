"""
Experiment Registry, Run Integrity Checker (`COMPARISON_BLOCKED`), Secret Redactor,
and Offline Replay Engine (Phase 7 & Phase 8).
"""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from evaluation.datasets.dataset_manager import DatasetManager
from evaluation.metrics.metric_result import (
    CaseEvaluationStatus,
    MetricResult,
    MetricStatus,
    aggregate_metric_results,
)
from evaluation.metrics.ragas_adapter import RagasEvaluationAdapter
from evaluation.metrics.scoring_policy import FailureTaxonomy, ScoringPolicy
from evaluation.rag_ablation_engine import (
    ABLATION_CONFIGS,
    ConfigurableRAGEngine,
)
from evaluation.statistics.statistical_analyzer import StatisticalAnalyzer

SECRET_KEY_PATTERNS = re.compile(
    r"(api[_-]?key|secret|password|passwd|auth[_-]?token|access[_-]?token|bearer|private[_-]?key)",
    re.IGNORECASE,
)


def redact_secrets(data: Any) -> Any:
    """Recursively redacts sensitive keys/tokens before persisting manifests or logs."""
    if isinstance(data, dict):
        cleaned: Dict[str, Any] = {}
        for k, v in data.items():
            if SECRET_KEY_PATTERNS.search(str(k)):
                cleaned[k] = "***REDACTED***"
            else:
                cleaned[k] = redact_secrets(v)
        return cleaned
    if isinstance(data, list):
        return [redact_secrets(item) for item in data]
    if isinstance(data, str):
        # Preserve 64-character lowercase hexadecimal SHA-256 dataset/artifact hashes
        if re.fullmatch(r"[0-9a-f]{64}", data):
            return data
        # Redact long Azure/OpenAI-like hex/alphanumeric keys if embedded
        if len(data) >= 48 and re.match(r"^[A-Za-z0-9]{48,}$", data):
            return "***REDACTED_KEY***"
    return data


EXPERIMENT_REGISTRY: Dict[str, Dict[str, Any]] = {
    "EXP-01_NO_RAG_VS_BASIC_RAG": {
        "experiment_id": "EXP-01_NO_RAG_VS_BASIC_RAG",
        "title": "Thí nghiệm Đối chứng No-RAG vs Basic RAG",
        "hypothesis": (
            "H1: Basic RAG được gắn kết với kho tri thức nông nghiệp dứa MD2 giúp tăng Factual Correctness, "
            "Answer Completeness và Pass Rate so với No-RAG (Zero-shot LLM), đồng thời giảm tỷ lệ bịa đặt số liệu."
        ),
        "arms": ["NO_RAG", "BASIC_RAG"],
        "primary_endpoints": ["factual_correctness", "answer_completeness", "completed_pass_rate"],
        "secondary_endpoints": ["response_relevancy", "latency_ms", "evaluation_completion_rate"],
        "rag_only_endpoints": ["faithfulness", "unsupported_claim_rate", "citation_correctness", "context_precision", "context_recall"],
        "diagnostic_endpoints": ["entity_coverage"],
        "statistical_tests": ["paired_bootstrap_test", "mcnemar_paired_binary_test"],
    },
    "EXP-02_RAG_ABLATION_STUDY": {
        "experiment_id": "EXP-02_RAG_ABLATION_STUDY",
        "title": "Thí nghiệm Ablation Tối ưu hóa Đường ống Truy xuất & Ngữ cảnh (Basic RAG Optimization)",
        "hypothesis": (
            "H2: Việc bổ sung tài liệu FAO-56 thiếu (Config_B), kết hợp tìm kiếm từ khóa BM25 (Config_C), "
            "lai ghép Dense+Sparse bằng RRF kèm mở rộng truy vấn (Config_D), và xếp hạng lại kèm bảo toàn toàn vẹn ngữ cảnh 2200 ký tự (Config_E) "
            "cải thiện có ý nghĩa các chỉ số Recall@3, MRR, NDCG@3 và Factual Correctness so với Baseline cắt cụt 400 ký tự (Config_A)."
        ),
        "arms": list(ABLATION_CONFIGS.keys()),
        "primary_endpoints": ["recall@3", "mrr", "ndcg@3", "factual_correctness", "completed_pass_rate"],
        "secondary_endpoints": ["precision@3", "hit_rate@3", "faithfulness", "answer_completeness"],
        "statistical_tests": ["paired_bootstrap_test", "mcnemar_paired_binary_test"],
    },
    "EXP-03_BASIC_RAG_VS_AGENTIC_RAG": {
        "experiment_id": "EXP-03_BASIC_RAG_VS_AGENTIC_RAG",
        "title": "Thí nghiệm Đối chứng Basic RAG vs Agentic RAG (Multi-hop, Tool Calling & Safety Interlocks)",
        "hypothesis": (
            "H3: Agentic RAG với phân rã truy vấn đa bước, công cụ tính toán chuẩn FAO-56 và chốt khóa an toàn (Safety Interlocks) "
            "vượt trội Basic RAG trên các câu hỏi đa nguồn, tính toán số học tưới tiêu và kiểm soát an toàn vận hành."
        ),
        "arms": ["BASIC_RAG", "AGENTIC_RAG"],
        "primary_endpoints": ["factual_correctness", "answer_completeness", "tool_selection_accuracy", "safety_compliance_rate"],
        "secondary_endpoints": ["faithfulness", "citation_correctness", "latency_ms"],
        "statistical_tests": ["paired_bootstrap_test", "mcnemar_paired_binary_test"],
    },
    "EXP-04_CROSS_MODEL_BENCHMARK": {
        "experiment_id": "EXP-04_CROSS_MODEL_BENCHMARK",
        "title": "Thí nghiệm So sánh Đa Mô hình (Local Qwen2.5:1.5b vs Cloud Azure GPT-5)",
        "hypothesis": (
            "H4: Mô hình lớn (GPT-5) khi có RAG đạt độ trung thực với ngữ cảnh (Faithfulness) và khả năng từ chối đúng lúc cao hơn mô hình nhỏ (Qwen2.5:1.5b), "
            "nhưng ở nhánh No-RAG có thể gặp lỗi ngắt token suy luận nếu cấu hình max_completion_tokens không phù hợp."
        ),
        "arms": ["qwen2.5:1.5b", "gpt-5"],
        "primary_endpoints": ["factual_correctness", "faithfulness", "completed_pass_rate", "evaluation_completion_rate"],
        "secondary_endpoints": ["answer_completeness", "latency_ms"],
        "statistical_tests": ["paired_bootstrap_test", "mcnemar_paired_binary_test"],
    },
}


class RunIntegrityChecker:
    """
    Phase 7.3 — Validates whether two evaluation runs or arms can be scientifically compared.
    Returns `COMPARISON_BLOCKED` with explicit reasons if dataset, split, case_ids, or model
    constraints are violated.
    """

    @staticmethod
    def check_compatibility(
        manifest_a: Dict[str, Any],
        manifest_b: Dict[str, Any],
        case_ids_a: Sequence[str],
        case_ids_b: Sequence[str],
        allow_cross_model: bool = False,
        allow_dataset_version_upgrade: bool = False,
    ) -> Dict[str, Any]:
        blocking_reasons: List[str] = []
        warnings: List[str] = []

        ds_a = manifest_a.get("dataset") or manifest_a.get("config", {}).get("dataset")
        ds_b = manifest_b.get("dataset") or manifest_b.get("config", {}).get("dataset")
        if ds_a != ds_b:
            blocking_reasons.append(f"Dataset mismatch: '{ds_a}' vs '{ds_b}'.")

        hash_a = manifest_a.get("dataset_sha256") or manifest_a.get("dataset_hashes", {})
        hash_b = manifest_b.get("dataset_sha256") or manifest_b.get("dataset_hashes", {})
        if hash_a and hash_b and hash_a != hash_b:
            if allow_dataset_version_upgrade:
                warnings.append(f"Dataset version/hash differs ({hash_a} vs {hash_b}); allowed via override.")
            else:
                blocking_reasons.append(f"Dataset hash/version mismatch: '{hash_a}' vs '{hash_b}'.")

        set_a = set(case_ids_a)
        set_b = set(case_ids_b)
        if len(case_ids_a) != len(set_a):
            blocking_reasons.append("Duplicate case_ids detected in Run A.")
        if len(case_ids_b) != len(set_b):
            blocking_reasons.append("Duplicate case_ids detected in Run B.")
        if set_a != set_b:
            only_a = sorted(set_a - set_b)
            only_b = sorted(set_b - set_a)
            blocking_reasons.append(
                f"Mismatched eligible case_ids: only_in_A={only_a}, only_in_B={only_b}."
            )

        model_a = manifest_a.get("model") or manifest_a.get("config", {}).get("model")
        model_b = manifest_b.get("model") or manifest_b.get("config", {}).get("model")
        if not allow_cross_model and model_a and model_b and model_a != model_b:
            blocking_reasons.append(
                f"Model mismatch ('{model_a}' vs '{model_b}') when comparing RAG arms; set allow_cross_model=True only for cross-model benchmarks (EXP-04)."
            )

        status = "COMPARISON_BLOCKED" if blocking_reasons else "COMPATIBLE"
        return {
            "status": status,
            "compatible": len(blocking_reasons) == 0,
            "blocking_reasons": blocking_reasons,
            "warnings": warnings,
            "run_a_id": manifest_a.get("run_id", "RUN_A"),
            "run_b_id": manifest_b.get("run_id", "RUN_B"),
            "common_case_count": len(set_a & set_b),
        }


class ComparisonIntegrityValidator:
    """
    Phase 2 / P0-01 (v2.1 Section 3.2) — Strict scientific comparison validator.
    Ensures that every statistical comparison between a Baseline arm and a Treatment arm
    explicitly declares:
      - `baseline_run_id`, `baseline_arm_id`, `baseline_config_id`
      - `treatment_run_id`, `treatment_arm_id`, `treatment_config_id`
      - `dataset_id`, `dataset_hash`, `split`
      - `metric_name`, `metric_version`, `scoring_policy_version`
      - `valid_pair_count`, `dropped_pair_count`, `paired_case_ids_hash`
    And mathematically asserts that:
      - `mean_difference == round(mean(delta_i), 4)`
      - `abs(mean_difference - (treatment_mean - baseline_mean)) <= 1e-3` on paired valid records
      - No implicit substitution of an intermediate ablation arm (e.g., `Config_B`) for the
        optimized baseline (`Config_E`) can occur silently.
    """

    @staticmethod
    def validate_and_build_comparison_manifest(
        *,
        comparison_id: str,
        baseline_run_id: str,
        baseline_arm_id: str,
        baseline_config_id: str,
        treatment_run_id: str,
        treatment_arm_id: str,
        treatment_config_id: str,
        dataset_id: str,
        dataset_hash: str,
        split: str,
        metric_name: str,
        metric_version: str,
        scoring_policy_version: str,
        baseline_records: Sequence[Dict[str, Any]],
        treatment_records: Sequence[Dict[str, Any]],
        bootstrap_result: Dict[str, Any],
        mcnemar_result: Optional[Dict[str, Any]] = None,
        value_key: str = "score",
    ) -> Dict[str, Any]:
        errors: List[str] = []
        warnings: List[str] = []

        if not baseline_run_id or not baseline_arm_id or not baseline_config_id:
            errors.append("Missing baseline provenance (run_id, arm_id, or config_id).")
        if not treatment_run_id or not treatment_arm_id or not treatment_config_id:
            errors.append("Missing treatment provenance (run_id, arm_id, or config_id).")
        if not dataset_id or not dataset_hash:
            errors.append("Missing dataset_id or dataset_hash.")

        # Pair records via StatisticalAnalyzer
        try:
            paired = StatisticalAnalyzer.pair_records_by_case_id(
                baseline_records=baseline_records,
                treatment_records=treatment_records,
                value_key=value_key,
                strict_case_set=True,
            )
        except ValueError as exc:
            errors.append(f"Case-ID pairing failed: {exc}")
            paired = {
                "paired_case_ids": [],
                "baseline_values": [],
                "treatment_values": [],
                "valid_pair_count": 0,
                "dropped_pair_count": 0,
                "dropped_case_ids": [],
            }

        paired_ids = paired["paired_case_ids"]
        base_vals = paired["baseline_values"]
        treat_vals = paired["treatment_values"]
        valid_n = paired["valid_pair_count"]

        paired_ids_hash = hashlib.sha256(
            json.dumps(paired_ids, ensure_ascii=False).encode("utf-8")
        ).hexdigest()[:16]

        per_case_deltas: List[Dict[str, Any]] = []
        if valid_n > 0:
            deltas = [t - b for b, t in zip(base_vals, treat_vals)]
            exact_base_mean = sum(base_vals) / float(valid_n)
            exact_treat_mean = sum(treat_vals) / float(valid_n)
            exact_mean_diff = sum(deltas) / float(valid_n)

            for cid, b_v, t_v, d_v in zip(paired_ids, base_vals, treat_vals, deltas):
                per_case_deltas.append({
                    "case_id": cid,
                    "baseline_score": round(b_v, 4),
                    "treatment_score": round(t_v, 4),
                    "delta": round(d_v, 4),
                })

            reported_diff = bootstrap_result.get("mean_difference")
            reported_base = bootstrap_result.get("baseline_mean")
            reported_treat = bootstrap_result.get("treatment_mean")

            if reported_diff is not None and abs(float(reported_diff) - exact_mean_diff) > 1e-3:
                errors.append(
                    f"Mean difference mismatch: reported={reported_diff}, exact_mean(delta_i)={round(exact_mean_diff, 4)}."
                )
            if (
                reported_base is not None
                and reported_treat is not None
                and reported_diff is not None
                and abs((float(reported_treat) - float(reported_base)) - float(reported_diff)) > 1e-3
            ):
                errors.append(
                    f"Algebraic inconsistency: treatment_mean ({reported_treat}) - baseline_mean ({reported_base}) != mean_difference ({reported_diff})."
                )
        else:
            warnings.append("Zero valid paired observations available for this metric.")

        if baseline_arm_id == "BASIC_RAG" and "Config_B" in baseline_config_id:
            warnings.append(
                "NOTE: Baseline arm uses intermediate ablation Config_B (Single-pass Dense 2200), "
                "NOT full Optimized Basic RAG Config_E (Hybrid RRF + Rerank + ContextV2)."
            )

        status = "COMPARISON_VALID" if not errors else "COMPARISON_BLOCKED"
        return {
            "comparison_id": comparison_id,
            "status": status,
            "valid": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "baseline_run_id": baseline_run_id,
            "baseline_arm_id": baseline_arm_id,
            "baseline_config_id": baseline_config_id,
            "treatment_run_id": treatment_run_id,
            "treatment_arm_id": treatment_arm_id,
            "treatment_config_id": treatment_config_id,
            "dataset_id": dataset_id,
            "dataset_hash": dataset_hash,
            "split": split,
            "metric_name": metric_name,
            "metric_version": metric_version,
            "scoring_policy_version": scoring_policy_version,
            "valid_pair_count": valid_n,
            "dropped_pair_count": paired["dropped_pair_count"],
            "dropped_case_ids": paired["dropped_case_ids"],
            "paired_case_ids_hash": paired_ids_hash,
            "paired_case_ids": paired_ids,
            "baseline_mean": bootstrap_result.get("baseline_mean") if bootstrap_result.get("baseline_mean") is not None else (round(exact_base_mean, 4) if valid_n > 0 else None),
            "treatment_mean": bootstrap_result.get("treatment_mean") if bootstrap_result.get("treatment_mean") is not None else (round(exact_treat_mean, 4) if valid_n > 0 else None),
            "mean_difference": bootstrap_result.get("mean_difference") if bootstrap_result.get("mean_difference") is not None else (round(exact_mean_diff, 4) if valid_n > 0 else None),
            "bootstrap_ci_95": [bootstrap_result.get("ci_lower"), bootstrap_result.get("ci_upper")],
            "empirical_p_value": bootstrap_result.get("empirical_p_value"),
            "mcnemar_summary": {
                "b_pass_to_fail": mcnemar_result.get("b_pass_to_fail") if mcnemar_result else None,
                "c_fail_to_pass": mcnemar_result.get("c_fail_to_pass") if mcnemar_result else None,
                "p_value": mcnemar_result.get("p_value") if mcnemar_result else None,
            } if mcnemar_result else None,
            "per_case_deltas": per_case_deltas,
        }


class OfflineReplayEngine:
    """
    Phase 8.2 — Recomputes v2 metrics, scoring policy, failure taxonomy, and statistical tests
    directly from saved historical run artifacts (`predictions.jsonl`, `manifest.json`)
    WITHOUT calling any external LLM and WITHOUT modifying the original historical files.
    """

    def __init__(
        self,
        results_dir: Optional[Path] = None,
        dataset_manager: Optional[DatasetManager] = None,
    ):
        self.results_dir = results_dir or (Path(__file__).resolve().parent / "results")
        self.dataset_manager = dataset_manager or DatasetManager()
        self.adapter = RagasEvaluationAdapter()
        self.scoring_policy = ScoringPolicy(adapter=self.adapter)
        # Baseline retrieval engine (Config_A) to reconstruct what chunks were retrieved at commit 3827380
        self.baseline_rag_engine = ConfigurableRAGEngine(ABLATION_CONFIGS["Config_A_Baseline_Naive400"])

    def audit_and_recompute_historical_run(self, run_id: str) -> Dict[str, Any]:
        """
        Loads a historical run (`RUN_20261031_161901` or `RUN_20261031_163613`) read-only,
        recomputes all metrics using the fixed v2 Metrics Engine and Statistical Engine,
        and produces a complete side-by-side comparison of Legacy (v1) vs Corrected (v2) results.
        """
        run_path = self.results_dir / run_id
        if not run_path.exists():
            raise FileNotFoundError(f"Run directory not found: {run_path}")

        manifest_path = run_path / "manifest.json"
        metrics_path = run_path / "metrics.json"
        preds_path = run_path / "predictions.jsonl"

        manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
        legacy_metrics = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
        raw_preds: List[Dict[str, Any]] = []
        if preds_path.exists():
            for line in preds_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    raw_preds.append(json.loads(line))

        # Load current verified gold dataset cases
        gold_records, _ = self.dataset_manager.load_dataset("agricultural_qa", tier="gold", validate=True)
        gold_map = {r["id"]: r for r in gold_records}

        # Historical ground truth as it existed at commit 3827380 (for exact forensic trace)
        historical_gt_entities = {
            "QA_001": ["pH 4.5 - 5.5", "đất thịt nhẹ", "thoát nước tốt"],
            "QA_002": ["tỷ lệ 3:1:4", "Kali cao", "Brix"],
            "QA_003": ["Phytophthora nicotianae", "thối nõn", "rút nõn"],
            "QA_004": ["Dysmicoccus brevipes", "PMWaV", "kiến cộng sinh"],
            "QA_005": ["quang hợp CAM", "khí khổng đóng ban ngày", "tiết kiệm nước"],
        }

        recomputed_cases_no_rag: List[Dict[str, Any]] = []
        recomputed_cases_basic_rag: List[Dict[str, Any]] = []
        case_diagnostics: List[Dict[str, Any]] = []

        # Group raw predictions by case_id and condition
        grouped: Dict[str, Dict[str, Dict[str, Any]]] = {}
        for p in raw_preds:
            cid = p.get("case_id") or p.get("id")
            cond = p.get("condition", "UNKNOWN")
            if cid not in grouped:
                grouped[cid] = {}
            grouped[cid][cond] = p

        for cid in sorted(grouped.keys()):
            pair = grouped[cid]
            no_rag_raw = pair.get("NO_RAG", {})
            basic_rag_raw = pair.get("BASIC_RAG", {})
            gold_case = gold_map.get(cid, {"case_id": cid, "question": no_rag_raw.get("question", ""), "reference_answer": ""})

            # Reconstruct diagnostic retrieval under Config_A (commit 3827380 conditions)
            # Marked explicitly as `DIAGNOSTIC_RECONSTRUCTION` since original predictions.jsonl omitted chunk texts
            diag_ret = self.baseline_rag_engine.retrieve(gold_case.get("question", ""), top_k=3)
            reconstructed_chunks = diag_ret["retrieved_chunks"]

            eval_no_rag = self.scoring_policy.evaluate_case(
                case=gold_case,
                response=no_rag_raw.get("response", ""),
                arm="NO_RAG",
                retrieved_chunks=[],
                context_was_truncated=False,
            )
            eval_basic_rag = self.scoring_policy.evaluate_case(
                case=gold_case,
                response=basic_rag_raw.get("response", ""),
                arm="BASIC_RAG",
                retrieved_chunks=reconstructed_chunks,
                context_was_truncated=True,
            )

            recomputed_cases_no_rag.append({
                "case_id": cid,
                "arm": "NO_RAG",
                "legacy_entity_coverage": no_rag_raw.get("entity_coverage"),
                "legacy_faithfulness": no_rag_raw.get("faithfulness"),
                "legacy_relevancy": no_rag_raw.get("relevancy"),
                "legacy_passed": no_rag_raw.get("passed"),
                "v2_status": eval_no_rag["status"],
                "v2_passed": eval_no_rag["passed"],
                "v2_factual_correctness": eval_no_rag["metrics"]["factual_correctness"]["score"],
                "v2_answer_completeness": eval_no_rag["metrics"]["answer_completeness"]["score"],
                "v2_faithfulness": eval_no_rag["metrics"]["faithfulness"]["score"],
                "v2_faithfulness_status": eval_no_rag["metrics"]["faithfulness"]["status"],
                "v2_response_relevancy": eval_no_rag["metrics"]["response_relevancy"]["score"],
                "v2_entity_coverage": eval_no_rag["metrics"]["entity_coverage"]["score"],
                "failure_taxonomy": eval_no_rag["failure_taxonomy"],
                "failure_explanation": eval_no_rag["failure_explanation"],
                "response": no_rag_raw.get("response", ""),
                "latency_ms": no_rag_raw.get("latency_ms"),
            })

            recomputed_cases_basic_rag.append({
                "case_id": cid,
                "arm": "BASIC_RAG",
                "legacy_entity_coverage": basic_rag_raw.get("entity_coverage"),
                "legacy_faithfulness": basic_rag_raw.get("faithfulness"),
                "legacy_relevancy": basic_rag_raw.get("relevancy"),
                "legacy_passed": basic_rag_raw.get("passed"),
                "v2_status": eval_basic_rag["status"],
                "v2_passed": eval_basic_rag["passed"],
                "v2_factual_correctness": eval_basic_rag["metrics"]["factual_correctness"]["score"],
                "v2_answer_completeness": eval_basic_rag["metrics"]["answer_completeness"]["score"],
                "v2_faithfulness": eval_basic_rag["metrics"]["faithfulness"]["score"],
                "v2_faithfulness_status": eval_basic_rag["metrics"]["faithfulness"]["status"],
                "v2_response_relevancy": eval_basic_rag["metrics"]["response_relevancy"]["score"],
                "v2_entity_coverage": eval_basic_rag["metrics"]["entity_coverage"]["score"],
                "failure_taxonomy": eval_basic_rag["failure_taxonomy"],
                "failure_explanation": eval_basic_rag["failure_explanation"],
                "response": basic_rag_raw.get("response", ""),
                "latency_ms": basic_rag_raw.get("latency_ms"),
                "recorded_evidence_count": basic_rag_raw.get("evidence_count") or basic_rag_raw.get("retrieved_chunks_count"),
                "recorded_top_score": basic_rag_raw.get("top_score"),
            })

            resolved_model = (
                manifest.get("model")
                or manifest.get("config", {}).get("model")
                or legacy_metrics.get("metrics", {}).get("model")
                or legacy_metrics.get("model")
                or "qwen2.5:1.5b"
            )
            case_diagnostics.append({
                "case_id": cid,
                "run_id": run_id,
                "model": resolved_model,
                "question": gold_case.get("question"),
                "reference_answer": gold_case.get("reference_answer"),
                "historical_key_entities_v1": historical_gt_entities.get(cid, []),
                "verified_required_facts_v2": gold_case.get("required_facts", []),
                "no_rag": recomputed_cases_no_rag[-1],
                "basic_rag": recomputed_cases_basic_rag[-1],
                "retrieval_evidence_provenance": "MISSING_EVIDENCE_IN_LEGACY_LOG (Reconstructed via Config_A_Baseline_Naive400)",
                "reconstructed_chunks": reconstructed_chunks,
            })

        # Aggregate v2 metrics per arm
        no_rag_fact_agg = aggregate_metric_results(
            [c["v2_factual_correctness"] if c["v2_status"] != "ERROR" else MetricResult("factual_correctness", None, MetricStatus.ERROR) for c in recomputed_cases_no_rag],
            "factual_correctness",
        )
        basic_rag_fact_agg = aggregate_metric_results(
            [c["v2_factual_correctness"] if c["v2_status"] != "ERROR" else MetricResult("factual_correctness", None, MetricStatus.ERROR) for c in recomputed_cases_basic_rag],
            "factual_correctness",
        )
        no_rag_faith_agg = aggregate_metric_results(
            [MetricResult("faithfulness", None, MetricStatus.NOT_APPLICABLE) for _ in recomputed_cases_no_rag],
            "faithfulness",
        )
        basic_rag_faith_agg = aggregate_metric_results(
            [c["v2_faithfulness"] if c["v2_status"] != "ERROR" else MetricResult("faithfulness", None, MetricStatus.ERROR) for c in recomputed_cases_basic_rag],
            "faithfulness",
        )
        no_rag_ent_agg = aggregate_metric_results(
            [c["v2_entity_coverage"] if c["v2_status"] != "ERROR" else MetricResult("entity_coverage", None, MetricStatus.ERROR) for c in recomputed_cases_no_rag],
            "entity_coverage",
        )
        basic_rag_ent_agg = aggregate_metric_results(
            [c["v2_entity_coverage"] if c["v2_status"] != "ERROR" else MetricResult("entity_coverage", None, MetricStatus.ERROR) for c in recomputed_cases_basic_rag],
            "entity_coverage",
        )

        # Paired Bootstrap & Exact McNemar on v2 Factual Correctness & Pass Outcomes
        boot_fact = StatisticalAnalyzer.paired_bootstrap_ci(
            [{"case_id": c["case_id"], "score": c["v2_factual_correctness"]} for c in recomputed_cases_no_rag],
            [{"case_id": c["case_id"], "score": c["v2_factual_correctness"]} for c in recomputed_cases_basic_rag],
            n_boot=1000,
            random_seed=42,
        )
        boot_ent = StatisticalAnalyzer.paired_bootstrap_ci(
            [{"case_id": c["case_id"], "score": c["v2_entity_coverage"]} for c in recomputed_cases_no_rag],
            [{"case_id": c["case_id"], "score": c["v2_entity_coverage"]} for c in recomputed_cases_basic_rag],
            n_boot=1000,
            random_seed=42,
        )
        mcnemar_v2 = StatisticalAnalyzer.mcnemar_test(
            [{"case_id": c["case_id"], "passed": c["v2_passed"]} for c in recomputed_cases_no_rag],
            [{"case_id": c["case_id"], "passed": c["v2_passed"]} for c in recomputed_cases_basic_rag],
        )

        no_rag_outcomes = ScoringPolicy.summarize_outcomes(
            [{"status": c["v2_status"]} for c in recomputed_cases_no_rag]
        )
        basic_rag_outcomes = ScoringPolicy.summarize_outcomes(
            [{"status": c["v2_status"]} for c in recomputed_cases_basic_rag]
        )

        top_resolved_model = (
            manifest.get("model")
            or manifest.get("config", {}).get("model")
            or legacy_metrics.get("metrics", {}).get("model")
            or legacy_metrics.get("model")
            or "qwen2.5:1.5b"
        )
        top_resolved_provider = (
            manifest.get("provider")
            or manifest.get("config", {}).get("provider")
            or legacy_metrics.get("metrics", {}).get("provider")
            or ("ollama" if top_resolved_model == "qwen2.5:1.5b" else "azure")
        )
        return {
            "run_id": run_id,
            "model": top_resolved_model,
            "provider": top_resolved_provider,
            "git_commit": manifest.get("git_commit") or manifest.get("git", {}).get("commit"),
            "legacy_summary": legacy_metrics,
            "v2_summary": {
                "no_rag": {
                    "outcomes": no_rag_outcomes,
                    "factual_correctness": no_rag_fact_agg,
                    "faithfulness": no_rag_faith_agg,
                    "entity_coverage": no_rag_ent_agg,
                },
                "basic_rag": {
                    "outcomes": basic_rag_outcomes,
                    "factual_correctness": basic_rag_fact_agg,
                    "faithfulness": basic_rag_faith_agg,
                    "entity_coverage": basic_rag_ent_agg,
                },
                "statistical_tests": {
                    "paired_bootstrap_factual_correctness": boot_fact,
                    "paired_bootstrap_entity_coverage": boot_ent,
                    "mcnemar_test": mcnemar_v2,
                },
            },
            "case_diagnostics": case_diagnostics,
        }


def create_reproducible_manifest(
    run_id: str,
    experiment_id: str,
    model_name: str,
    provider: str,
    dataset_name: str,
    dataset_version: str,
    dataset_sha256: str,
    sample_size: int,
    random_seed: int = 42,
    judge_config: Optional[Dict[str, Any]] = None,
    retrieval_config: Optional[Dict[str, Any]] = None,
    extra_metadata: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Creates a standardized v2.1 reproducible manifest with secret redaction."""
    manifest: Dict[str, Any] = {
        "run_id": run_id,
        "experiment_id": experiment_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model": model_name,
        "provider": provider,
        "dataset_id": dataset_name,
        "dataset_version": dataset_version,
        "dataset_sha256": dataset_sha256,
        "sample_size": sample_size,
        "random_seed": random_seed,
        "metric_version": "2.1.0",
        "judge_config": redact_secrets(judge_config or {}),
        "retrieval_config": redact_secrets(retrieval_config or {}),
    }
    if extra_metadata:
        manifest.update(redact_secrets(extra_metadata))
    return manifest
