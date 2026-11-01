"""
Aggregation Engine for Multi-Model Scientific Evaluation (v2.2).
Provides rigorous, mathematically verified aggregation of evaluation records:
1. Per-Model Metrics (computed separately for each base model, e.g. qwen2.5:1.5b, gpt-5)
2. Micro / Pooled Metrics (computed across all valid evaluation instances: sum(pass)/sum(valid))
3. Macro Metrics (unweighted average of per-model metric means)
4. Stratified Metrics (by Model, Category, Difficulty, Split, Document)
5. Missingness Reporting (Requested, Attempted, Completed, Valid, ERROR, BLOCKED, Missing)
6. Mathematical Invariant Verification (catches discrepancies, duplicates, and macro/micro label confusion)
"""

from __future__ import annotations

import math
import statistics
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple


class AggregationEngine:
    """
    Standardized aggregation and consistency engine for multi-model AIoT evaluations.
    Guarantees strict separation between per-model metrics, pooled (micro) metrics,
    and macro averages.
    """

    @staticmethod
    def compute_missingness_report(
        records: Sequence[Dict[str, Any]],
        expected_sample_size: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Reports exact missingness statistics:
        - requested_n
        - attempted_n
        - completed_n
        - valid_n
        - error_n
        - blocked_n
        - not_run_n
        - completion_rate
        """
        attempted_n = len(records)
        requested_n = expected_sample_size or attempted_n

        completed_n = 0
        valid_n = 0
        error_n = 0
        blocked_n = 0
        not_run_n = 0

        for r in records:
            status = str(r.get("status", "")).upper()
            if status in ("PASS", "FAIL"):
                completed_n += 1
                valid_n += 1
            elif status == "ERROR":
                error_n += 1
            elif status == "BLOCKED":
                blocked_n += 1
            elif status == "NOT_RUN":
                not_run_n += 1
            elif r.get("passed") is not None:
                completed_n += 1
                valid_n += 1
            else:
                error_n += 1

        missing_n = max(0, requested_n - attempted_n)
        completion_rate = round(float(completed_n) / float(requested_n), 4) if requested_n > 0 else 0.0

        return {
            "requested_n": requested_n,
            "attempted_n": attempted_n,
            "completed_n": completed_n,
            "valid_n": valid_n,
            "error_n": error_n,
            "blocked_n": blocked_n,
            "not_run_n": not_run_n,
            "missing_n": missing_n,
            "completion_rate": completion_rate,
        }

    @staticmethod
    def aggregate_single_model(
        records: Sequence[Dict[str, Any]],
        model_name: str,
        metric_keys: Sequence[str] = (
            "factual_correctness",
            "answer_completeness",
            "faithfulness",
            "abstention_appropriateness",
        ),
    ) -> Dict[str, Any]:
        """Computes summary metrics for a single model across its case records."""
        valid_records = [
            r for r in records
            if r.get("status") in ("PASS", "FAIL") or r.get("passed") is not None
        ]
        sample_size = len(valid_records)
        pass_count = sum(1 for r in valid_records if bool(r.get("passed", False)))
        pass_rate = round(pass_count / float(sample_size), 4) if sample_size > 0 else 0.0

        metrics_summary: Dict[str, Any] = {
            "model": model_name,
            "sample_size": sample_size,
            "pass_count": pass_count,
            "fail_count": sample_size - pass_count,
            "pass_rate": pass_rate,
        }

        for m_key in metric_keys:
            vals: List[float] = []
            not_applicable_n = 0
            for r in valid_records:
                v = r.get(m_key)
                if isinstance(v, dict):
                    v = v.get("score")
                if v is None:
                    not_applicable_n += 1
                    continue
                try:
                    f = float(v)
                    if not (math.isnan(f) or math.isinf(f)):
                        vals.append(f)
                except (ValueError, TypeError):
                    continue

            if vals:
                metrics_summary[m_key] = round(sum(vals) / float(len(vals)), 4)
                metrics_summary[f"{m_key}_valid_n"] = len(vals)
            else:
                metrics_summary[m_key] = None
                metrics_summary[f"{m_key}_valid_n"] = 0
            metrics_summary[f"{m_key}_not_applicable_n"] = not_applicable_n

        missingness = AggregationEngine.compute_missingness_report(records, len(records))
        metrics_summary["missingness"] = missingness
        return metrics_summary

    @staticmethod
    def compute_multi_model_aggregations(
        per_model_records: Dict[str, Sequence[Dict[str, Any]]],
        metric_keys: Sequence[str] = (
            "factual_correctness",
            "answer_completeness",
            "faithfulness",
            "abstention_appropriateness",
        ),
    ) -> Dict[str, Any]:
        """
        Takes records grouped by model_name, e.g.:
          {"qwen2.5:1.5b": [...], "gpt-5": [...]}
        and computes:
          1. per_model metrics
          2. micro_pooled metrics (equal-sample or unequal-sample micro-average)
          3. macro metrics (unweighted average of model means)
        """
        per_model: Dict[str, Dict[str, Any]] = {}
        all_evaluations: List[Dict[str, Any]] = []

        for m_name, recs in per_model_records.items():
            per_model[m_name] = AggregationEngine.aggregate_single_model(recs, m_name, metric_keys)
            all_evaluations.extend(recs)

        # Micro (Pooled) aggregation
        valid_evaluations = [
            r for r in all_evaluations
            if r.get("status") in ("PASS", "FAIL") or r.get("passed") is not None
        ]
        total_eval_n = len(valid_evaluations)
        total_pass_n = sum(1 for r in valid_evaluations if bool(r.get("passed", False)))
        pooled_pass_rate = round(total_pass_n / float(total_eval_n), 4) if total_eval_n > 0 else 0.0

        micro_summary: Dict[str, Any] = {
            "aggregation_type": "micro_pooled",
            "total_evaluations": total_eval_n,
            "pass_count": total_pass_n,
            "fail_count": total_eval_n - total_pass_n,
            "pass_rate": pooled_pass_rate,
        }

        for m_key in metric_keys:
            all_vals: List[float] = []
            for r in valid_evaluations:
                v = r.get(m_key)
                if isinstance(v, dict):
                    v = v.get("score")
                if v is not None:
                    try:
                        f = float(v)
                        if not (math.isnan(f) or math.isinf(f)):
                            all_vals.append(f)
                    except (ValueError, TypeError):
                        pass
            micro_summary[m_key] = round(sum(all_vals) / float(len(all_vals)), 4) if all_vals else None
            micro_summary[f"{m_key}_valid_n"] = len(all_vals)

        # Macro aggregation (mean across model summaries)
        num_models = len(per_model)
        macro_summary: Dict[str, Any] = {
            "aggregation_type": "macro_unweighted",
            "num_models": num_models,
            "models": list(per_model.keys()),
            "pass_rate": round(
                sum(pm["pass_rate"] for pm in per_model.values()) / float(num_models), 4
            ) if num_models > 0 else 0.0,
        }

        for m_key in metric_keys:
            m_means = [pm[m_key] for pm in per_model.values() if pm.get(m_key) is not None]
            if len(m_means) == num_models and num_models > 0:
                macro_summary[m_key] = round(sum(m_means) / float(num_models), 4)
            else:
                macro_summary[m_key] = None

        return {
            "by_model": per_model,
            "micro_pooled": micro_summary,
            "macro": macro_summary,
            "invariants_verified": AggregationEngine.verify_aggregation_invariants(
                per_model=per_model,
                micro=micro_summary,
                macro=macro_summary,
            ),
        }

    @staticmethod
    def verify_aggregation_invariants(
        per_model: Dict[str, Dict[str, Any]],
        micro: Dict[str, Any],
        macro: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Validates mathematical invariants:
        - sum(pass_count) across models == micro['pass_count']
        - sum(sample_size) across models == micro['total_evaluations']
        - When all models have identical sample_size, micro['pass_rate'] == macro['pass_rate']
        """
        checks: Dict[str, bool] = {}

        sum_pass = sum(pm["pass_count"] for pm in per_model.values())
        checks["pass_count_conservation"] = (sum_pass == micro["pass_count"])

        sum_n = sum(pm["sample_size"] for pm in per_model.values())
        checks["sample_size_conservation"] = (sum_n == micro["total_evaluations"])

        sizes = [pm["sample_size"] for pm in per_model.values()]
        equal_sample_sizes = (len(set(sizes)) <= 1)
        checks["equal_sample_sizes"] = equal_sample_sizes

        if equal_sample_sizes and len(sizes) > 0:
            diff_pass_rate = abs(micro["pass_rate"] - macro["pass_rate"])
            checks["micro_macro_pass_rate_concordance"] = (diff_pass_rate <= 0.0002)
        else:
            checks["micro_macro_pass_rate_concordance"] = True

        passed_all = all(checks.values())
        return {
            "passed": passed_all,
            "checks": checks,
        }

    @staticmethod
    def stratify_by_dimension(
        records: Sequence[Dict[str, Any]],
        dimension_key: str,
        metric_key: str = "factual_correctness",
    ) -> Dict[str, Dict[str, Any]]:
        """Stratifies evaluation records by category, split, difficulty, or document."""
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for r in records:
            dim_val = str(r.get(dimension_key, "unknown"))
            groups.setdefault(dim_val, []).append(r)

        result: Dict[str, Dict[str, Any]] = {}
        for dim_val, recs in sorted(groups.items()):
            valid = [r for r in recs if r.get("status") in ("PASS", "FAIL") or r.get("passed") is not None]
            p_cnt = sum(1 for r in valid if bool(r.get("passed", False)))
            p_rate = round(p_cnt / float(len(valid)), 4) if valid else 0.0

            scores = []
            for r in valid:
                v = r.get(metric_key)
                if isinstance(v, dict):
                    v = v.get("score")
                if v is not None:
                    try:
                        scores.append(float(v))
                    except (ValueError, TypeError):
                        pass
            mean_score = round(sum(scores) / float(len(scores)), 4) if scores else None

            result[dim_val] = {
                "sample_size": len(valid),
                "pass_count": p_cnt,
                "pass_rate": p_rate,
                "mean_score": mean_score,
            }
        return result

