"""
Admin Evaluation Dashboard API Router (Phase 9).
Provides real-time access to evaluation runs, datasets, leakage checks,
case-level diagnostics, retrieval inspector, statistical comparisons,
integrity checks (`COMPARISON_BLOCKED`), and report exports (Markdown, JSON, CSV).
"""

import csv
import io
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
REPO_ROOT = Path(__file__).resolve().parents[4] if len(Path(__file__).resolve().parents) > 4 else PROJECT_ROOT
for p in [str(REPO_ROOT), str(PROJECT_ROOT)]:
    if p not in sys.path:
        sys.path.insert(0, p)
for candidate in [Path('/app'), Path('/'), Path('/evaluation').parent, Path('/app/evaluation').parent]:
    if candidate.exists() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

try:
    from evaluation.adapters.ragas_adapter import inspect_ragas_installation
    from evaluation.datasets.dataset_manager import DatasetManager
    from evaluation.reports.report_generator import RESULTS_DIR
    from evaluation.run_integrity import (
        EXPERIMENT_REGISTRY,
        OfflineReplayEngine,
        RunIntegrityChecker,
    )
    from evaluation.statistics.statistical_analyzer import StatisticalAnalyzer
    EVALUATION_MODULES_AVAILABLE = True
except (ImportError, ModuleNotFoundError) as err:
    import logging
    logging.getLogger(__name__).warning("Evaluation modules not found: %s", err)
    EVALUATION_MODULES_AVAILABLE = False
    RESULTS_DIR = REPO_ROOT / "evaluation" / "results"
    EXPERIMENT_REGISTRY = {}
    class DatasetManager:
        def list_available_datasets(self): return []
        def load_dataset(self, *a, **kw): return [], {}
    class RunIntegrityChecker:
        def audit_manifest(self, *a, **kw): return {}
    class OfflineReplayEngine:
        def replay_experiment(self, *a, **kw): return {}
    class StatisticalAnalyzer:
        pass
    def inspect_ragas_installation(): return {"available": False}

router = APIRouter(prefix="/evaluation", tags=["Evaluation & Benchmarks"])


class CompareRunsRequest(BaseModel):
    run_a_id: str
    run_b_id: str
    arm_a: Optional[str] = None
    arm_b: Optional[str] = None
    metric_key: str = "factual_correctness"
    allow_cross_model: bool = False
    allow_dataset_version_upgrade: bool = False


class DatasetReviewRequest(BaseModel):
    case_id: str
    action: str  # "APPROVE" | "REJECT" | "CONFLICT" | "UPDATE"
    reviewer: str
    notes: str = ""
    dataset_type: str = "agricultural_qa"
    tier: str = "gold"


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    items: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                items.append(json.loads(line))
            except Exception:
                continue
    return items


def _load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


@router.get("/overview")
async def get_evaluation_overview() -> Dict[str, Any]:
    """Returns high-level summary of datasets, runs, retrieval metrics, and audit warnings."""
    dm = DatasetManager()
    datasets = dm.list_available_datasets()
    qa_records, qa_meta = dm.load_dataset("agricultural_qa", tier="gold", validate=True)
    leakage = dm.check_data_leakage(qa_records, dataset_type="agricultural_qa")

    runs_list: List[Dict[str, Any]] = []
    runtime_error_total = 0
    legacy_warnings: List[Dict[str, Any]] = []

    if RESULTS_DIR.exists():
        for run_dir in sorted(RESULTS_DIR.iterdir(), reverse=True):
            if not run_dir.is_dir():
                continue
            manifest = _load_json(run_dir / "manifest.json")
            metrics_file = _load_json(run_dir / "metrics.json")
            preds = _load_jsonl(run_dir / "predictions.jsonl")

            err_count = sum(
                1 for p in preds
                if p.get("status") == "ERROR" or (p.get("response") is not None and str(p.get("response")).strip() == "")
            )
            runtime_error_total += err_count

            is_legacy = run_dir.name in ("RUN_20261031_161901", "RUN_20261031_163613")
            if is_legacy:
                legacy_warnings.append({
                    "run_id": run_dir.name,
                    "model": manifest.get("model") or metrics_file.get("metrics", {}).get("model", "qwen2.5:1.5b"),
                    "sample_size": manifest.get("verified_cases_count", 5),
                    "empty_response_errors": err_count,
                    "audit_note": (
                        "Legacy v1 run (N=5): Had 400-char context truncation, missing DOC-005 (FAO-56) index, "
                        "and v1 heuristic bugs (short token drop & empty response faithfulness=1.0). "
                        "See v2 recomputed diagnostics."
                    ),
                })

            runs_list.append({
                "run_id": run_dir.name,
                "experiment_id": manifest.get("experiment_id") or manifest.get("experiment_type", run_dir.name),
                "timestamp_utc": manifest.get("timestamp_utc", ""),
                "git_commit": manifest.get("git_commit") or manifest.get("git", {}).get("commit", ""),
                "model": manifest.get("model") or manifest.get("config", {}).get("model", "unknown"),
                "provider": manifest.get("provider") or manifest.get("config", {}).get("provider", "local"),
                "dataset": manifest.get("dataset") or manifest.get("config", {}).get("dataset", "agricultural_qa.jsonl"),
                "prediction_count": len(preds),
                "error_count": err_count,
                "is_legacy_v1": is_legacy,
                "metrics": metrics_file.get("metrics", metrics_file),
            })

    # Extract latest ablation / optimized retrieval & QA numbers if available
    ablation_metrics = _load_json(RESULTS_DIR / "RUN_EXP02_RAG_ABLATION_V2" / "metrics.json").get("metrics", {})
    agentic_metrics = _load_json(RESULTS_DIR / "RUN_EXP03_BASIC_VS_AGENTIC_V2" / "metrics.json").get("metrics", {})
    v21_ablation_metrics = _load_json(RESULTS_DIR / "RUN_EXP02_V21_SINGLE_VARIABLE_ABLATION" / "metrics.json").get("metrics", {})
    v21_exp03_reconciled = _load_json(RESULTS_DIR / "RUN_EXP03_V21_RECONCILED" / "comparison_integrity.json")
    v21_agent_tool_metrics = _load_json(RESULTS_DIR / "RUN_AGENT_TOOL_BENCHMARK_V21" / "metrics.json").get("metrics", {})
    v21_aiot_e2e_metrics = _load_json(RESULTS_DIR / "RUN_AIOT_E2E_VALIDATION_V21" / "metrics.json").get("metrics", {})

    return {
        "framework_version": "2.1.0",
        "total_runs": len(runs_list),
        "total_datasets": len(datasets),
        "total_verified_qa_cases": qa_meta["verified_count"],
        "verified_by_source_qa_cases": qa_meta.get("verified_by_source_count", 0),
        "human_verified_qa_cases": qa_meta.get("human_verified_count", 0),
        "qa_split_counts": qa_meta["split_counts"],
        "qa_category_counts": qa_meta["category_counts"],
        "data_leakage_check": leakage,
        "ragas_environment_audit": inspect_ragas_installation(),
        "runtime_or_judge_error_count": runtime_error_total,
        "legacy_or_small_sample_warnings": legacy_warnings,
        "latest_ablation_summary": ablation_metrics,
        "latest_agentic_summary": agentic_metrics,
        "v21_single_variable_ablation_summary": v21_ablation_metrics,
        "v21_exp03_reconciled_summary": v21_exp03_reconciled,
        "v21_agent_tool_summary": v21_agent_tool_metrics,
        "v21_aiot_e2e_summary": v21_aiot_e2e_metrics,
        "experiment_registry": EXPERIMENT_REGISTRY,
        "runs": runs_list,
    }


@router.get("/datasets")
async def list_evaluation_datasets(
    dataset_type: str = Query("agricultural_qa"),
    split: Optional[str] = Query(None),
) -> Dict[str, Any]:
    """Returns dataset inventory, records for the selected dataset, and Data Leakage report."""
    dm = DatasetManager()
    inventory = dm.list_available_datasets()
    records, meta = dm.load_dataset(dataset_type, tier="gold", validate=True, split=split)
    leakage = dm.check_data_leakage(dataset_type="agricultural_qa")
    return {
        "inventory": inventory,
        "selected_dataset": meta,
        "leakage_report": leakage,
        "records": records,
    }


@router.post("/datasets/review")
async def review_dataset_case_endpoint(req: DatasetReviewRequest) -> Dict[str, Any]:
    """
    v2.1 Section 6.3 — Human Review Workflow endpoint (`APPROVE` -> `HUMAN_VERIFIED`,
    `REJECT` -> `REJECTED`, `CONFLICT` -> `CONFLICTED`).
    """
    dm = DatasetManager()
    try:
        res = dm.review_dataset_case(
            case_id=req.case_id,
            action=req.action,
            reviewer=req.reviewer,
            notes=req.notes,
            dataset_type=req.dataset_type,
            tier=req.tier,
        )
        return {"status": "SUCCESS", "review_result": res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/runs")
async def list_evaluation_runs() -> Dict[str, Any]:
    overview = await get_evaluation_overview()
    return {"runs": overview["runs"]}


@router.get("/runs/{run_id}")
async def get_evaluation_run_detail(run_id: str) -> Dict[str, Any]:
    """Returns complete artifacts, case-level diagnostics, retrieval inspector, and v2 audit for a run."""
    run_dir = RESULTS_DIR / run_id
    if not run_dir.exists() or not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Evaluation run '{run_id}' not found.")

    manifest = _load_json(run_dir / "manifest.json")
    metrics_data = _load_json(run_dir / "metrics.json")
    stats_data = _load_json(run_dir / "statistics.json")
    predictions = _load_jsonl(run_dir / "predictions.jsonl")
    retrieval_results = _load_jsonl(run_dir / "retrieval_results.jsonl")
    ragas_scores = _load_jsonl(run_dir / "ragas_scores.jsonl")
    custom_scores = _load_jsonl(run_dir / "custom_scores.jsonl")
    agent_traces = _load_jsonl(run_dir / "agent_traces.jsonl")
    failures = _load_jsonl(run_dir / "failures.jsonl")
    diagnostics = _load_jsonl(run_dir / "diagnostics.jsonl")
    comparison_integrity = _load_json(run_dir / "comparison_integrity.json")
    artifact_checksums = _load_json(run_dir / "artifact_checksums.json")

    summary_md = ""
    if (run_dir / "report.md").exists():
        summary_md = (run_dir / "report.md").read_text(encoding="utf-8")
    elif (run_dir / "summary.md").exists():
        summary_md = (run_dir / "summary.md").read_text(encoding="utf-8")

    v2_recomputed = None
    if run_id in ("RUN_20261031_161901", "RUN_20261031_163613"):
        replay = OfflineReplayEngine()
        v2_recomputed = replay.audit_and_recompute_historical_run(run_id)

    return {
        "run_id": run_id,
        "manifest": manifest,
        "metrics": metrics_data.get("metrics", metrics_data),
        "statistical_significance": (
            stats_data.get("statistical_significance")
            or metrics_data.get("statistical_significance", {})
        ),
        "comparison_integrity": comparison_integrity,
        "predictions": predictions,
        "retrieval_results": retrieval_results,
        "ragas_scores": ragas_scores,
        "custom_scores": custom_scores,
        "agent_traces": agent_traces,
        "failures": failures,
        "diagnostics": diagnostics,
        "artifact_checksums": artifact_checksums,
        "summary_markdown": summary_md,
        "v2_recomputed_audit": v2_recomputed,
    }


@router.post("/compare")
async def compare_evaluation_runs(req: CompareRunsRequest) -> Dict[str, Any]:
    """
    Compares two runs (or two arms within/across runs) after verifying scientific compatibility
    via `RunIntegrityChecker` (returns `COMPARISON_BLOCKED` if invalid).
    """
    dir_a = RESULTS_DIR / req.run_a_id
    dir_b = RESULTS_DIR / req.run_b_id
    if not dir_a.exists() or not dir_b.exists():
        raise HTTPException(status_code=404, detail="One or both run_ids do not exist.")

    man_a = _load_json(dir_a / "manifest.json")
    man_b = _load_json(dir_b / "manifest.json")
    preds_a = _load_jsonl(dir_a / "predictions.jsonl")
    preds_b = _load_jsonl(dir_b / "predictions.jsonl")

    if req.arm_a:
        preds_a = [p for p in preds_a if (p.get("condition") or p.get("arm")) == req.arm_a]
    if req.arm_b:
        preds_b = [p for p in preds_b if (p.get("condition") or p.get("arm")) == req.arm_b]

    ids_a = [str(p.get("case_id") or p.get("id")) for p in preds_a]
    ids_b = [str(p.get("case_id") or p.get("id")) for p in preds_b]

    integrity = RunIntegrityChecker.check_compatibility(
        man_a,
        man_b,
        ids_a,
        ids_b,
        allow_cross_model=req.allow_cross_model,
        allow_dataset_version_upgrade=req.allow_dataset_version_upgrade,
    )
    if not integrity["compatible"]:
        return {
            "status": "COMPARISON_BLOCKED",
            "integrity": integrity,
            "paired_bootstrap": None,
            "mcnemar_test": None,
        }

    records_a = [
        {"case_id": str(p.get("case_id") or p.get("id")), "score": p.get(req.metric_key), "passed": p.get("passed"), "status": p.get("status")}
        for p in preds_a
    ]
    records_b = [
        {"case_id": str(p.get("case_id") or p.get("id")), "score": p.get(req.metric_key), "passed": p.get("passed"), "status": p.get("status")}
        for p in preds_b
    ]

    boot = StatisticalAnalyzer.paired_bootstrap_ci(records_a, records_b, n_boot=1000, random_seed=42)
    mcnemar = StatisticalAnalyzer.mcnemar_test(records_a, records_b)

    return {
        "status": "SUCCESS",
        "integrity": integrity,
        "metric_key": req.metric_key,
        "paired_bootstrap": boot,
        "mcnemar_test": mcnemar,
    }


@router.get("/runs/{run_id}/export")
async def export_evaluation_run(
    run_id: str,
    format: str = Query("md", pattern="^(md|json|csv)$"),
) -> Response:
    """Exports real run data in Markdown, JSON, or CSV format."""
    detail = await get_evaluation_run_detail(run_id)
    if format == "md":
        return PlainTextResponse(
            content=detail["summary_markdown"],
            headers={"Content-Disposition": f'attachment; filename="{run_id}_report.md"'},
        )
    if format == "json":
        return Response(
            content=json.dumps(detail, indent=2, ensure_ascii=False),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{run_id}_bundle.json"'},
        )

    # CSV export of case-level predictions
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "case_id",
        "arm",
        "status",
        "passed",
        "factual_correctness",
        "answer_completeness",
        "faithfulness",
        "response_relevancy",
        "entity_coverage",
        "failure_taxonomy",
        "failure_explanation",
        "question",
        "response",
    ])
    for p in detail["predictions"]:
        writer.writerow([
            p.get("case_id") or p.get("id", ""),
            p.get("condition") or p.get("arm", ""),
            p.get("status", "PASS" if p.get("passed") else "FAIL"),
            p.get("passed", False),
            p.get("factual_correctness", ""),
            p.get("answer_completeness", ""),
            p.get("faithfulness", "NOT_APPLICABLE" if p.get("condition") == "NO_RAG" else ""),
            p.get("response_relevancy") or p.get("relevancy", ""),
            p.get("entity_coverage", ""),
            p.get("failure_taxonomy", ""),
            p.get("failure_explanation", ""),
            p.get("question", ""),
            p.get("response", ""),
        ])
    return Response(
        content=output.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{run_id}_predictions.csv"'},
    )



@router.get("/chat-benchmark")
async def get_chat_benchmark_summary(run_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Returns latest FARM_CHAT_BENCHMARK_V1 evaluation results:
    - Overall comparison between Qwen2.5-1.5B (Edge SLM) and GPT-5 (Cloud LLM)
    - 5 complexity groups breakdown
    - 10-case detailed inspection with ground truth, predictions, tool traces, and pass/fail badges
    - Artifact files and integrity checksums
    """
    target_dir = None
    if run_id:
        candidate = RESULTS_DIR / run_id
        if candidate.is_dir():
            target_dir = candidate
    else:
        chat_runs = sorted(
            [d for d in RESULTS_DIR.iterdir() if d.is_dir() and "CHAT_BENCHMARK" in d.name],
            key=lambda d: d.stat().st_mtime,
            reverse=True,
        )
        if chat_runs:
            target_dir = chat_runs[0]

    if not target_dir:
        raise HTTPException(status_code=404, detail="No Farm Chat Benchmark runs found.")

    manifest = _load_json(target_dir / "manifest.json")
    stats = _load_json(target_dir / "comparison_statistics.json")
    latency = _load_json(target_dir / "latency_metrics.json")
    cases = _load_jsonl(target_dir / "case_results.jsonl")
    preds = _load_jsonl(target_dir / "model_predictions.jsonl")
    checksums = _load_json(target_dir / "artifact_checksums.json")

    return {
        "benchmark_id": "FARM_CHAT_BENCHMARK_V1",
        "run_id": target_dir.name,
        "manifest": manifest,
        "statistics": stats,
        "latency": latency,
        "cases": cases,
        "predictions": preds,
        "checksums": checksums,
        "artifacts": [f.name for f in target_dir.iterdir() if f.is_file()],
    }


@router.get("/chat-benchmark/report")
async def get_chat_benchmark_report(run_id: Optional[str] = None) -> PlainTextResponse:
    """Returns markdown report for chat benchmark."""
    target_dir = None
    if run_id:
        candidate = RESULTS_DIR / run_id
        if candidate.is_dir():
            target_dir = candidate
    else:
        chat_runs = sorted(
            [d for d in RESULTS_DIR.iterdir() if d.is_dir() and "CHAT_BENCHMARK" in d.name],
            key=lambda d: d.stat().st_mtime,
            reverse=True,
        )
        if chat_runs:
            target_dir = chat_runs[0]

    if not target_dir or not (target_dir / "report.md").exists():
        raise HTTPException(status_code=404, detail="Chat benchmark report not found.")

    report_content = (target_dir / "report.md").read_text(encoding="utf-8")
    return PlainTextResponse(content=report_content, media_type="text/markdown")
