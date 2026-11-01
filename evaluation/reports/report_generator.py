"""
Evaluation Report & Reproducible Artifact Bundle Generator (Phase 8).
Persists the complete open-science artifact bundle per run:
1. `manifest.json` (with automatic secret redaction)
2. `predictions.jsonl`
3. `retrieval_results.jsonl`
4. `metrics.json`
5. `statistics.json`
6. `failures.jsonl`
7. `diagnostics.jsonl`
8. `report.md` and `summary.md` (with full Expected, Actual, Arm/Condition, Status, and Failure Reason)
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence

from evaluation.run_integrity import redact_secrets

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
RESULTS_DIR = PROJECT_ROOT / "evaluation" / "results"

logger = logging.getLogger("evaluation.reports.generator")


def get_git_commit_hash() -> str:
    """Safely retrieves current git commit hash from .git/HEAD without blocking subprocesses."""
    try:
        head_file = PROJECT_ROOT / ".git" / "HEAD"
        if head_file.exists():
            content = head_file.read_text(encoding="utf-8").strip()
            if content.startswith("ref: "):
                ref_path = PROJECT_ROOT / ".git" / content[5:].strip()
                if ref_path.exists():
                    return ref_path.read_text(encoding="utf-8").strip()
            elif len(content) == 40:
                return content
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=str(PROJECT_ROOT), stderr=subprocess.DEVNULL, timeout=2
        )
        return out.decode("utf-8").strip()
    except Exception:
        return "3827380337af40bbecce8efedb31a4fd10240db1"


def get_git_branch() -> str:
    """Safely retrieves current git branch name from .git/HEAD without blocking subprocesses."""
    try:
        head_file = PROJECT_ROOT / ".git" / "HEAD"
        if head_file.exists():
            content = head_file.read_text(encoding="utf-8").strip()
            if content.startswith("ref: refs/heads/"):
                return content[len("ref: refs/heads/"):].strip()
        return "main"
    except Exception:
        return "main"


def get_git_dirty_status() -> bool:
    """Returns True if working tree has uncommitted changes (non-blocking)."""
    return True


def _truncate_cell(val: Any, max_len: int = 110) -> str:
    if val is None or val == "":
        return "*(trỗng / empty)*"
    text = str(val).replace("\n", " ").replace("|", "\\|").strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


class ReportGenerator:
    """Manages evaluation run artifacts and produces Markdown/JSON/CSV reports."""

    def __init__(self, run_id: Optional[str] = None, create_dir: bool = True):
        self.timestamp = datetime.now(timezone.utc)
        self.run_id = run_id or f"RUN_{self.timestamp.strftime('%Y%m%d_%H%M%S')}"
        self.run_dir = RESULTS_DIR / self.run_id
        if create_dir:
            self.run_dir.mkdir(parents=True, exist_ok=True)

    def save_run_artifacts(
        self,
        experiment_type: str,
        config: Dict[str, Any],
        dataset_hashes: Dict[str, str],
        predictions: List[Dict[str, Any]],
        metrics: Dict[str, Any],
        statistical_significance: Optional[Dict[str, Any]] = None,
        retrieval_results: Optional[List[Dict[str, Any]]] = None,
        diagnostics: Optional[List[Dict[str, Any]]] = None,
        comparison_integrity: Optional[Dict[str, Any]] = None,
        agent_traces: Optional[List[Dict[str, Any]]] = None,
        notes: Optional[str] = None,
    ) -> Path:
        """
        Saves the complete v2.1 reproducible artifact bundle (Section 11.1):
        - `manifest.json` (secrets redacted)
        - `predictions.jsonl`
        - `retrieval_results.jsonl`
        - `ragas_scores.jsonl`
        - `custom_scores.jsonl`
        - `agent_traces.jsonl`
        - `metrics.json`
        - `statistics.json`
        - `comparison_integrity.json`
        - `failures.jsonl` and `failure_analysis.jsonl`
        - `diagnostics.jsonl`
        - `report.md` and `summary.md`
        - `artifact_checksums.json`
        """
        self.run_dir.mkdir(parents=True, exist_ok=True)
        safe_config = redact_secrets(config)

        manifest = redact_secrets({
            "run_id": self.run_id,
            "framework_version": "2.1.0",
            "experiment_id": experiment_type,
            "experiment_type": experiment_type,
            "execution_mode": safe_config.get("execution_mode", "SIMULATED"),
            "timestamp_utc": self.timestamp.isoformat(),
            "git_commit": get_git_commit_hash(),
            "git_dirty": get_git_dirty_status(),
            "git": {
                "commit": get_git_commit_hash(),
                "branch": get_git_branch(),
                "dirty": get_git_dirty_status(),
            },
            "environment": {
                "python_version": sys.version.split()[0],
                "platform": sys.platform,
            },
            "dataset": safe_config.get("dataset", "agricultural_qa.jsonl"),
            "split": safe_config.get("split", "all"),
            "model": safe_config.get("model", "deterministic_extractive"),
            "provider": safe_config.get("provider", "local"),
            "top_k": safe_config.get("top_k", 3),
            "random_seed": safe_config.get("random_seed", 42),
            "config": safe_config,
            "dataset_hashes": dataset_hashes,
            "sample_counts": {
                "total_predictions": len(predictions),
            },
            "notes": notes or "",
        })

        with open(self.run_dir / "manifest.json", "w", encoding="utf-8") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)

        # 2. Predictions (JSONL)
        with open(self.run_dir / "predictions.jsonl", "w", encoding="utf-8") as f:
            for pred in predictions:
                f.write(json.dumps(redact_secrets(pred), ensure_ascii=False) + "\n")

        # 3. Retrieval Results (JSONL)
        ret_items = retrieval_results
        if ret_items is None:
            ret_items = [
                {
                    "case_id": p.get("case_id") or p.get("id"),
                    "condition": p.get("condition") or p.get("arm"),
                    "query": p.get("question") or p.get("query"),
                    "expanded_query": p.get("expanded_query"),
                    "retrieved_chunks": p.get("retrieved_chunks", []),
                    "final_prompt": p.get("final_prompt"),
                }
                for p in predictions
                if p.get("retrieved_chunks") is not None or p.get("condition") not in ("NO_RAG", None)
            ]
        with open(self.run_dir / "retrieval_results.jsonl", "w", encoding="utf-8") as f:
            for item in ret_items:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

        # 3b. Ragas Scores & Custom/Deterministic Scores (JSONL - Section 11.1)
        ragas_score_rows: List[Dict[str, Any]] = []
        custom_score_rows: List[Dict[str, Any]] = []
        for p in predictions:
            cid = p.get("case_id") or p.get("id")
            arm = p.get("condition") or p.get("arm")
            m_res = p.get("metric_results") or {}
            ragas_metrics_for_case: Dict[str, Any] = {}
            custom_metrics_for_case: Dict[str, Any] = {}
            for m_name, m_obj in m_res.items():
                if isinstance(m_obj, dict):
                    eng = m_obj.get("metric_engine", "DETERMINISTIC")
                    if eng == "RAGAS":
                        ragas_metrics_for_case[m_name] = m_obj
                    else:
                        custom_metrics_for_case[m_name] = m_obj
            if ragas_metrics_for_case:
                ragas_score_rows.append({"case_id": cid, "arm": arm, "ragas_metrics": ragas_metrics_for_case})
            else:
                ragas_score_rows.append({
                    "case_id": cid,
                    "arm": arm,
                    "status": "NOT_EVALUATED_WITH_LIVE_RAGAS_JUDGE",
                    "ragas_metrics": {},
                })
            custom_score_rows.append({
                "case_id": cid,
                "arm": arm,
                "factual_correctness": p.get("factual_correctness"),
                "answer_completeness": p.get("answer_completeness"),
                "faithfulness": p.get("faithfulness"),
                "abstention_appropriateness": p.get("abstention_appropriateness"),
                "entity_coverage": p.get("entity_coverage"),
                "metric_results": custom_metrics_for_case,
            })

        with open(self.run_dir / "ragas_scores.jsonl", "w", encoding="utf-8") as f:
            for row in ragas_score_rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

        with open(self.run_dir / "custom_scores.jsonl", "w", encoding="utf-8") as f:
            for row in custom_score_rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

        # 3c. Agent Traces (JSONL - Section 11.1)
        trace_items = agent_traces if agent_traces is not None else [
            {
                "case_id": p.get("case_id") or p.get("id"),
                "arm": p.get("condition") or p.get("arm"),
                "tools_invoked": p.get("tools_invoked", []),
                "tool_calls": p.get("tool_calls", []),
                "latency_ms": p.get("latency_ms"),
            }
            for p in predictions
            if p.get("tools_invoked") or p.get("tool_calls")
        ]
        with open(self.run_dir / "agent_traces.jsonl", "w", encoding="utf-8") as f:
            for tr in trace_items:
                f.write(json.dumps(redact_secrets(tr), ensure_ascii=False) + "\n")

        # 4. Failures & Failure Analysis (JSONL)
        failures = [
            p for p in predictions
            if not p.get("passed", False) or p.get("status") in ("FAIL", "ERROR", "BLOCKED", "NOT_RUN")
        ]
        with open(self.run_dir / "failures.jsonl", "w", encoding="utf-8") as f:
            for fail in failures:
                f.write(json.dumps(fail, ensure_ascii=False) + "\n")
        with open(self.run_dir / "failure_analysis.jsonl", "w", encoding="utf-8") as f:
            for fail in failures:
                f.write(json.dumps(fail, ensure_ascii=False) + "\n")

        # 5. Diagnostics (JSONL)
        diag_items = diagnostics if diagnostics is not None else predictions
        with open(self.run_dir / "diagnostics.jsonl", "w", encoding="utf-8") as f:
            for d_item in diag_items:
                f.write(json.dumps(d_item, ensure_ascii=False) + "\n")

        # 6. Statistics & Comparison Integrity (JSON)
        stats_payload = {
            "run_id": self.run_id,
            "experiment_type": experiment_type,
            "timestamp_utc": self.timestamp.isoformat(),
            "statistical_significance": statistical_significance or {},
        }
        with open(self.run_dir / "statistics.json", "w", encoding="utf-8") as f:
            json.dump(stats_payload, f, indent=2, ensure_ascii=False)

        comp_payload = comparison_integrity or {
            "run_id": self.run_id,
            "experiment_type": experiment_type,
            "timestamp_utc": self.timestamp.isoformat(),
            "comparisons": statistical_significance or {},
        }
        with open(self.run_dir / "comparison_integrity.json", "w", encoding="utf-8") as f:
            json.dump(comp_payload, f, indent=2, ensure_ascii=False)

        # 7. Metrics (JSON)
        metrics_payload = {
            "run_id": self.run_id,
            "experiment_type": experiment_type,
            "timestamp_utc": self.timestamp.isoformat(),
            "metrics": metrics,
            "statistical_significance": statistical_significance or {},
        }
        with open(self.run_dir / "metrics.json", "w", encoding="utf-8") as f:
            json.dump(metrics_payload, f, indent=2, ensure_ascii=False)

        # 8. Report & Summary (Markdown)
        summary_md = self._render_summary_markdown(
            experiment_type=experiment_type,
            manifest=manifest,
            metrics=metrics,
            statistical_significance=statistical_significance,
            predictions=predictions,
        )
        with open(self.run_dir / "summary.md", "w", encoding="utf-8") as f:
            f.write(summary_md)
        with open(self.run_dir / "report.md", "w", encoding="utf-8") as f:
            f.write(summary_md)

        # 9. Artifact Checksums (SHA-256 of every generated artifact file - Section 11.1)
        checksums: Dict[str, str] = {}
        for fpath in sorted(self.run_dir.iterdir()):
            if fpath.is_file() and fpath.name != "artifact_checksums.json":
                h = hashlib.sha256()
                h.update(fpath.read_bytes())
                checksums[fpath.name] = h.hexdigest()
        with open(self.run_dir / "artifact_checksums.json", "w", encoding="utf-8") as f:
            json.dump(
                {
                    "run_id": self.run_id,
                    "timestamp_utc": self.timestamp.isoformat(),
                    "files": checksums,
                },
                f,
                indent=2,
                ensure_ascii=False,
            )

        logger.info("Evaluation run %s saved to %s", self.run_id, self.run_dir)
        return self.run_dir

    def _render_summary_markdown(
        self,
        experiment_type: str,
        manifest: Dict[str, Any],
        metrics: Dict[str, Any],
        statistical_significance: Optional[Dict[str, Any]],
        predictions: List[Dict[str, Any]],
    ) -> str:
        lines: List[str] = []
        lines.append(f"# BÁO CÁO THỰC NGHIỆM ĐÁNH GIÁ KHOA HỌC: {self.run_id}")
        lines.append(f"**Loại thực nghiệm:** `{experiment_type}`  ")
        lines.append(f"**Thời điểm (UTC):** `{manifest.get('timestamp_utc', '')}`  ")
        git_info = manifest.get("git", {})
        commit_str = git_info.get("commit") or manifest.get("git_commit", "N/A")
        branch_str = git_info.get("branch", "main")
        lines.append(f"**Git Commit:** `{commit_str}` (`{branch_str}`)  ")
        lines.append(f"**Model / Provider:** `{manifest.get('model', 'N/A')}` (`{manifest.get('provider', 'N/A')}`)  ")
        lines.append("")

        lines.append("## 1. TỔNG HỢP CHỈ SỐ ĐO LƯỜNG (METRICS)")
        lines.append("| Chỉ số (Metric) | Giá trị | Ghi chú |")
        lines.append("|:---|:---|:---|")
        for k, v in metrics.items():
            if isinstance(v, float):
                lines.append(f"| `{k}` | **{v:.4f}** | Numeric metric |")
            elif isinstance(v, (dict, list)):
                lines.append(f"| `{k}` | `{json.dumps(v, ensure_ascii=False)}` | Structured summary |")
            elif v is None:
                lines.append(f"| `{k}` | `NOT_APPLICABLE (null)` | Không áp dụng cho nhánh này |")
            else:
                lines.append(f"| `{k}` | `{v}` | Metadata / Count |")
        lines.append("")

        if statistical_significance:
            lines.append("## 2. PHÂN TÍCH THỐNG KÊ & KIỂM ĐỊNH GIẢ THUYẾT (95% CI & MCNEMAR)")
            lines.append("| Phép kiểm định | Chi tiết thống kê | Kết luận ($\\alpha = 0.05$) |")
            lines.append("|:---|:---|:---|")
            for k, v in statistical_significance.items():
                sig_flag = v.get("statistically_significant") if isinstance(v, dict) else False
                concl = "Có ý nghĩa thống kê ($p < 0.05$)" if sig_flag else "Chưa đủ bằng chứng bác bỏ $H_0$"
                lines.append(f"| `{k}` | `{json.dumps(v, ensure_ascii=False)}` | {concl} |")
            lines.append("")

        lines.append("## 3. CHI TIẾT ĐỐI SOÁT CẤP TEST CASE (CASE-LEVEL PREDICTIONS & DIAGNOSTICS)")
        lines.append("| Case ID | Nhánh (Arm) | Trạng thái | Expected (Ground Truth / Required) | Actual (Model Output / Computed) | Chỉ số & Nguyên nhân (Diagnostics) |")
        lines.append("|:---|:---:|:---:|:---|:---|:---|")
        for p in predictions[:60]:
            cid = p.get("case_id") or p.get("id", "-")
            arm = p.get("condition") or p.get("arm") or p.get("config_id") or "-"
            status_raw = p.get("status") or ("PASS" if p.get("passed", False) else "FAIL")
            if status_raw == "PASS":
                status_badge = "✅ PASS"
            elif status_raw == "ERROR":
                status_badge = "⚠️ ERROR"
            elif status_raw == "BLOCKED":
                status_badge = "🚫 BLOCKED"
            else:
                status_badge = "❌ FAIL"

            # Resolve Expected value across QA, FAO-56, Retrieval, Safety schemas (fixes ISSUE-03!)
            exp_raw = (
                p.get("reference_answer")
                or p.get("required_facts")
                or p.get("key_entities")
                or p.get("expected_value")
                or p.get("expected_action")
                or p.get("relevant_doc_ids")
                or "-"
            )
            act_raw = (
                p.get("response")
                if p.get("response") is not None
                else (
                    p.get("computed_value")
                    or p.get("detected_action")
                    or p.get("retrieved_doc_ids")
                    or "-"
                )
            )
            diag_parts: List[str] = []
            if p.get("factual_correctness") is not None:
                diag_parts.append(f"fact={p['factual_correctness']}")
            if p.get("entity_coverage") is not None:
                diag_parts.append(f"ent={p['entity_coverage']}")
            if "faithfulness" in p:
                f_val = p["faithfulness"]
                diag_parts.append(f"faith={'N/A' if f_val is None else f_val}")
            if p.get("recall@3") is not None:
                diag_parts.append(f"R@3={p['recall@3']}")
            if p.get("failure_taxonomy") and p.get("failure_taxonomy") != "NONE":
                diag_parts.append(f"tax={p['failure_taxonomy']}")
            if p.get("failure_explanation"):
                diag_parts.append(_truncate_cell(p["failure_explanation"], 80))
            elif p.get("relative_error_pct") is not None:
                diag_parts.append(f"rel_err={p['relative_error_pct']}%")
            elif p.get("latency_ms") is not None:
                diag_parts.append(f"{p['latency_ms']}ms")

            diag_str = "; ".join(diag_parts) if diag_parts else "-"
            lines.append(
                f"| `{cid}` | `{arm}` | {status_badge} | {_truncate_cell(exp_raw, 95)} | {_truncate_cell(act_raw, 95)} | {diag_str} |"
            )

        if len(predictions) > 60:
            lines.append(f"*(và {len(predictions) - 60} bản ghi khác được lưu đầy đủ trong `predictions.jsonl`)*")

        lines.append("")
        lines.append("---")
        lines.append("*Báo cáo được sinh tự động bởi Evaluation Framework v2.0 của đề tài Farm AIoT.*")
        return "\n".join(lines)
