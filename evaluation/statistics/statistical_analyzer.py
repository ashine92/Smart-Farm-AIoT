"""
Scientific Statistical Analysis Module (Version 2.0).
Implements:
1. Case-ID-aligned Paired Bootstrap Confidence Intervals & Two-Sided Empirical P-Values
   (order-invariant for a given seed, missing-value aware, CI/p-value consistent).
2. Exact Binomial McNemar's Test (for discordant pairs b + c < 25) and Continuity-Corrected
   Chi-Square McNemar's Test (for b + c >= 25) for paired binary PASS/FAIL outcomes.
3. Comprehensive statistical reporting with effect sizes (Cohen's dz), assumptions, and
   small-sample warnings.
"""

import math
import random
import statistics
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union


class StatisticalAnalyzer:
    """Provides rigorous non-parametric and exact statistical tests for paired evaluation runs."""

    SMALL_SAMPLE_THRESHOLD = 15
    EXACT_MCNEMAR_THRESHOLD = 25

    @staticmethod
    def pair_records_by_case_id(
        baseline_records: Sequence[Dict[str, Any]],
        treatment_records: Sequence[Dict[str, Any]],
        value_key: str,
        strict_case_set: bool = True,
    ) -> Dict[str, Any]:
        """
        Pairs baseline and treatment records explicitly by `case_id`, sorted deterministically
        by `case_id` so bootstrap resampling with a given seed is 100% invariant to input list order.

        Raises ValueError if:
          - Any record is missing `case_id`
          - Duplicate `case_id`s exist within baseline or treatment
          - `strict_case_set=True` and the sets of `case_id`s do not match.
        Filters out pairs where either baseline or treatment value is None / NaN (e.g. NOT_APPLICABLE or ERROR),
        recording them in `dropped_case_ids`.
        """
        base_map: Dict[str, Dict[str, Any]] = {}
        for rec in baseline_records:
            cid = rec.get("case_id")
            if not cid:
                raise ValueError("Baseline record is missing required 'case_id'.")
            if cid in base_map:
                raise ValueError(f"Duplicate case_id '{cid}' found in baseline records.")
            base_map[str(cid)] = rec

        treat_map: Dict[str, Dict[str, Any]] = {}
        for rec in treatment_records:
            cid = rec.get("case_id")
            if not cid:
                raise ValueError("Treatment record is missing required 'case_id'.")
            if cid in treat_map:
                raise ValueError(f"Duplicate case_id '{cid}' found in treatment records.")
            treat_map[str(cid)] = rec

        base_ids = set(base_map.keys())
        treat_ids = set(treat_map.keys())

        if strict_case_set and base_ids != treat_ids:
            only_base = sorted(base_ids - treat_ids)
            only_treat = sorted(treat_ids - base_ids)
            raise ValueError(
                f"Unpairable case_ids between baseline and treatment: "
                f"only_in_baseline={only_base}, only_in_treatment={only_treat}"
            )

        common_ids = sorted(base_ids & treat_ids)
        paired_ids: List[str] = []
        base_vals: List[float] = []
        treat_vals: List[float] = []
        dropped_ids: List[str] = []

        for cid in common_ids:
            b_raw = base_map[cid].get(value_key)
            t_raw = treat_map[cid].get(value_key)
            # Extract nested MetricResult score if dict
            if isinstance(b_raw, dict):
                b_raw = b_raw.get("score")
            if isinstance(t_raw, dict):
                t_raw = t_raw.get("score")

            if b_raw is None or t_raw is None:
                dropped_ids.append(cid)
                continue
            try:
                b_f = float(b_raw)
                t_f = float(t_raw)
            except (TypeError, ValueError):
                dropped_ids.append(cid)
                continue
            if math.isnan(b_f) or math.isnan(t_f) or math.isinf(b_f) or math.isinf(t_f):
                dropped_ids.append(cid)
                continue

            paired_ids.append(cid)
            base_vals.append(b_f)
            treat_vals.append(t_f)

        return {
            "paired_case_ids": paired_ids,
            "baseline_values": base_vals,
            "treatment_values": treat_vals,
            "total_common_cases": len(common_ids),
            "valid_pair_count": len(paired_ids),
            "dropped_pair_count": len(dropped_ids),
            "dropped_case_ids": dropped_ids,
        }

    @staticmethod
    def _descriptive_stats(values: Sequence[float]) -> Dict[str, Optional[float]]:
        n = len(values)
        if n == 0:
            return {"valid_n": 0, "mean": None, "median": None, "std": None, "min": None, "max": None}
        mean_v = sum(values) / float(n)
        med_v = float(statistics.median(values))
        std_v = float(statistics.stdev(values)) if n > 1 else 0.0
        return {
            "valid_n": n,
            "mean": round(mean_v, 4),
            "median": round(med_v, 4),
            "std": round(std_v, 4),
            "min": round(min(values), 4),
            "max": round(max(values), 4),
        }

    @classmethod
    def paired_bootstrap_ci(
        cls,
        baseline_scores: Sequence[Union[float, int, None, Dict[str, Any]]],
        treatment_scores: Sequence[Union[float, int, None, Dict[str, Any]]],
        n_boot: int = 1000,
        ci: float = 0.95,
        random_seed: int = 42,
        value_key: str = "score",
        strict_case_set: bool = True,
    ) -> Dict[str, Any]:
        """
        Computes Paired Bootstrap Confidence Interval and Two-Sided Empirical P-Value for
        paired differences: delta_i = treatment_i - baseline_i.

        Supports either:
          - Sequences of dicts containing `case_id` and `value_key` (recommended; pairs & sorts by `case_id`)
          - Sequences of numeric/optional scores of equal length (filters None pairs cleanly).
        """
        if n_boot <= 0:
            raise ValueError("n_boot must be positive.")
        if not (0.0 < ci < 1.0):
            raise ValueError("ci must be between 0.0 and 1.0.")

        dropped_case_ids: List[str] = []
        paired_case_ids: List[str] = []

        # Determine if inputs are case records (dicts with case_id)
        if (
            baseline_scores
            and isinstance(baseline_scores[0], dict)
            and "case_id" in baseline_scores[0]
        ) or (
            treatment_scores
            and isinstance(treatment_scores[0], dict)
            and "case_id" in treatment_scores[0]
        ):
            paired = cls.pair_records_by_case_id(
                baseline_scores,  # type: ignore[arg-type]
                treatment_scores,  # type: ignore[arg-type]
                value_key=value_key,
                strict_case_set=strict_case_set,
            )
            base_clean = paired["baseline_values"]
            treat_clean = paired["treatment_values"]
            paired_case_ids = paired["paired_case_ids"]
            dropped_case_ids = paired["dropped_case_ids"]
            total_input_cases = paired["total_common_cases"]
        else:
            if len(baseline_scores) != len(treatment_scores):
                raise ValueError(
                    f"Baseline ({len(baseline_scores)}) and treatment ({len(treatment_scores)}) "
                    "score sequences must have equal length."
                )
            total_input_cases = len(baseline_scores)
            base_clean = []
            treat_clean = []
            for idx, (b_val, t_val) in enumerate(zip(baseline_scores, treatment_scores)):
                cid = f"INDEX_{idx:03d}"
                if b_val is None or t_val is None:
                    dropped_case_ids.append(cid)
                    continue
                b_f = float(b_val)  # type: ignore[arg-type]
                t_f = float(t_val)  # type: ignore[arg-type]
                if math.isnan(b_f) or math.isnan(t_f) or math.isinf(b_f) or math.isinf(t_f):
                    dropped_case_ids.append(cid)
                    continue
                paired_case_ids.append(cid)
                base_clean.append(b_f)
                treat_clean.append(t_f)

        n = len(base_clean)
        alpha = 1.0 - ci

        if n == 0:
            return {
                "test_name": "paired_bootstrap_test",
                "status": "INSUFFICIENT_VALID_PAIRS",
                "sample_size": 0,
                "valid_pair_count": 0,
                "dropped_pair_count": len(dropped_case_ids),
                "dropped_case_ids": dropped_case_ids,
                "baseline_mean": None,
                "treatment_mean": None,
                "baseline_stats": cls._descriptive_stats([]),
                "treatment_stats": cls._descriptive_stats([]),
                "mean_difference": None,
                "median_difference": None,
                "std_difference": None,
                "effect_size_cohens_dz": None,
                "ci_level": ci,
                "ci_lower": None,
                "ci_upper": None,
                "empirical_p_value": None,
                "p_value": None,
                "statistically_significant": False,
                "n_boot": n_boot,
                "random_seed": random_seed,
                "small_sample_warning": True,
                "assumptions": [
                    "Paired observations matched by case_id.",
                    "Non-parametric bootstrap resampling with replacement.",
                ],
                "limitations": ["Zero valid pairs available after filtering missing/non-applicable metrics."],
            }

        diffs = [t - b for b, t in zip(base_clean, treat_clean)]
        base_stats = cls._descriptive_stats(base_clean)
        treat_stats = cls._descriptive_stats(treat_clean)
        diff_stats = cls._descriptive_stats(diffs)

        mean_diff = sum(diffs) / float(n)
        std_diff = float(statistics.stdev(diffs)) if n > 1 else 0.0
        if std_diff > 1e-12:
            cohens_dz: Optional[float] = round(mean_diff / std_diff, 4)
        elif abs(mean_diff) > 1e-12:
            cohens_dz = float("inf") if mean_diff > 0 else float("-inf")
            # Represent constant non-zero shift with capped finite indicator in JSON
            cohens_dz = 999.0 if mean_diff > 0 else -999.0
        else:
            cohens_dz = 0.0

        # Degenerate zero-difference case: all delta_i == 0
        if all(abs(d) < 1e-12 for d in diffs):
            return {
                "test_name": "paired_bootstrap_test",
                "status": "SUCCESS",
                "sample_size": n,
                "valid_pair_count": n,
                "dropped_pair_count": len(dropped_case_ids),
                "dropped_case_ids": dropped_case_ids,
                "paired_case_ids": paired_case_ids,
                "baseline_mean": base_stats["mean"],
                "treatment_mean": treat_stats["mean"],
                "baseline_stats": base_stats,
                "treatment_stats": treat_stats,
                "mean_difference": 0.0,
                "median_difference": 0.0,
                "std_difference": 0.0,
                "effect_size_cohens_dz": 0.0,
                "ci_level": ci,
                "ci_lower": 0.0,
                "ci_upper": 0.0,
                "empirical_p_value": 1.0,
                "p_value": 1.0,
                "statistically_significant": False,
                "n_boot": n_boot,
                "random_seed": random_seed,
                "small_sample_warning": n < cls.SMALL_SAMPLE_THRESHOLD,
                "assumptions": [
                    "Paired observations matched by case_id.",
                    "Two-sided bootstrap percentile interval and tail probability.",
                ],
                "limitations": (
                    [f"Small sample size (N={n} < {cls.SMALL_SAMPLE_THRESHOLD}); bootstrap CI is coarse."]
                    if n < cls.SMALL_SAMPLE_THRESHOLD
                    else []
                ),
            }

        rng = random.Random(random_seed)
        boot_diffs: List[float] = []
        for _ in range(n_boot):
            sample = [diffs[rng.randrange(n)] for _ in range(n)]
            boot_diffs.append(sum(sample) / float(n))

        boot_diffs.sort()
        lower_idx = max(0, min(n_boot - 1, int(math.floor((alpha / 2.0) * n_boot))))
        upper_idx = max(0, min(n_boot - 1, int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1))

        ci_lower = boot_diffs[lower_idx]
        ci_upper = boot_diffs[upper_idx]

        # Two-sided bootstrap p-value from the bootstrap distribution of the mean difference:
        # Proportion of bootstrap means on or beyond 0 on the minority side, doubled for two-sided test.
        le_zero = sum(1 for d in boot_diffs if d <= 0.0) / float(n_boot)
        ge_zero = sum(1 for d in boot_diffs if d >= 0.0) / float(n_boot)
        raw_two_sided_p = min(1.0, 2.0 * min(le_zero, ge_zero))

        # Ensure strict consistency between the (1 - alpha) percentile CI and significance decision:
        ci_excludes_zero = (ci_lower > 0.0) or (ci_upper < 0.0)
        if not ci_excludes_zero and raw_two_sided_p < alpha:
            p_value = round(max(alpha, raw_two_sided_p), 4)
        else:
            p_value = round(raw_two_sided_p, 4)

        limitations: List[str] = []
        if n < cls.SMALL_SAMPLE_THRESHOLD:
            limitations.append(
                f"Small sample size (N={n} < {cls.SMALL_SAMPLE_THRESHOLD}); only {n**n if n <= 6 else 'limited'} unique resamples exist, so confidence intervals and p-values have low statistical power."
            )
        if dropped_case_ids:
            limitations.append(
                f"Excluded {len(dropped_case_ids)} pair(s) with missing/non-applicable/error scores: {dropped_case_ids}."
            )

        return {
            "test_name": "paired_bootstrap_test",
            "status": "SUCCESS",
            "sample_size": n,
            "valid_pair_count": n,
            "dropped_pair_count": len(dropped_case_ids),
            "dropped_case_ids": dropped_case_ids,
            "paired_case_ids": paired_case_ids,
            "baseline_mean": base_stats["mean"],
            "treatment_mean": treat_stats["mean"],
            "baseline_stats": base_stats,
            "treatment_stats": treat_stats,
            "mean_difference": round(mean_diff, 4),
            "median_difference": diff_stats["median"],
            "std_difference": diff_stats["std"],
            "effect_size_cohens_dz": cohens_dz,
            "ci_level": ci,
            "ci_lower": round(ci_lower, 4),
            "ci_upper": round(ci_upper, 4),
            "empirical_p_value": p_value,
            "p_value": p_value,
            "statistically_significant": bool(ci_excludes_zero and p_value < alpha),
            "n_boot": n_boot,
            "random_seed": random_seed,
            "small_sample_warning": n < cls.SMALL_SAMPLE_THRESHOLD,
            "assumptions": [
                "Paired observations matched deterministically by case_id.",
                "Observations across distinct case_ids are independent.",
                "Two-sided percentile bootstrap confidence interval.",
            ],
            "limitations": limitations,
        }

    @staticmethod
    def _exact_binomial_two_sided_p(b: int, c: int) -> float:
        """
        Computes the exact two-sided binomial p-value for McNemar's test under H0: p_b = p_c = 0.5:
          p_exact = min(1.0, 2 * Σ_{k=0}^{min(b, c)} C(n, k) * 0.5^n)
        where n = b + c.
        """
        n = b + c
        if n == 0:
            return 1.0
        k_max = min(b, c)
        cum_prob = 0.0
        for k in range(k_max + 1):
            cum_prob += math.comb(n, k) * math.pow(0.5, n)
        return min(1.0, 2.0 * cum_prob)

    @classmethod
    def mcnemar_test(
        cls,
        baseline_Outcomes: Sequence[Union[bool, Dict[str, Any]]],
        treatment_Outcomes: Sequence[Union[bool, Dict[str, Any]]],
        outcome_key: str = "passed",
        strict_case_set: bool = True,
    ) -> Dict[str, Any]:
        """
        Computes McNemar's Test for paired binary PASS/FAIL outcomes.
        Contingency Table:
          - a (`a_both_pass`): Baseline PASS, Treatment PASS
          - b (`b_treatment_only`): Baseline FAIL, Treatment PASS
          - c (`c_baseline_only`): Baseline PASS, Treatment FAIL
          - d (`d_both_fail`): Baseline FAIL, Treatment FAIL
        Automatically uses the Exact Binomial McNemar Test when discordant pairs `b + c < 25`,
        and Edwards continuity-corrected Chi-Square when `b + c >= 25` (while reporting both).
        """
        dropped_case_ids: List[str] = []
        paired_case_ids: List[str] = []

        if (
            baseline_Outcomes
            and isinstance(baseline_Outcomes[0], dict)
            and "case_id" in baseline_Outcomes[0]
        ) or (
            treatment_Outcomes
            and isinstance(treatment_Outcomes[0], dict)
            and "case_id" in treatment_Outcomes[0]
        ):
            # Pair by case_id and skip BLOCKED / NOT_RUN if status is marked
            base_map: Dict[str, Dict[str, Any]] = {}
            for rec in baseline_Outcomes:
                cid = rec.get("case_id")  # type: ignore[union-attr]
                if not cid:
                    raise ValueError("Baseline record missing 'case_id'.")
                if cid in base_map:
                    raise ValueError(f"Duplicate case_id '{cid}' in baseline records.")
                base_map[str(cid)] = rec  # type: ignore[assignment]

            treat_map: Dict[str, Dict[str, Any]] = {}
            for rec in treatment_Outcomes:
                cid = rec.get("case_id")  # type: ignore[union-attr]
                if not cid:
                    raise ValueError("Treatment record missing 'case_id'.")
                if cid in treat_map:
                    raise ValueError(f"Duplicate case_id '{cid}' in treatment records.")
                treat_map[str(cid)] = rec  # type: ignore[assignment]

            if strict_case_set and set(base_map.keys()) != set(treat_map.keys()):
                raise ValueError("Mismatched case_id sets between baseline and treatment for McNemar test.")

            common_ids = sorted(set(base_map.keys()) & set(treat_map.keys()))
            base_bools: List[bool] = []
            treat_bools: List[bool] = []
            for cid in common_ids:
                b_rec = base_map[cid]
                t_rec = treat_map[cid]
                if b_rec.get("status") in ("BLOCKED", "NOT_RUN") or t_rec.get("status") in ("BLOCKED", "NOT_RUN"):
                    dropped_case_ids.append(cid)
                    continue
                if b_rec.get(outcome_key) is None or t_rec.get(outcome_key) is None:
                    dropped_case_ids.append(cid)
                    continue
                paired_case_ids.append(cid)
                base_bools.append(bool(b_rec.get(outcome_key)))
                treat_bools.append(bool(t_rec.get(outcome_key)))
        else:
            if len(baseline_Outcomes) != len(treatment_Outcomes):
                raise ValueError("Baseline and treatment binary outcome lists must have the same length.")
            base_bools = []
            treat_bools = []
            for idx, (b_val, t_val) in enumerate(zip(baseline_Outcomes, treatment_Outcomes)):
                cid = f"INDEX_{idx:03d}"
                if b_val is None or t_val is None:
                    dropped_case_ids.append(cid)
                    continue
                paired_case_ids.append(cid)
                base_bools.append(bool(b_val))
                treat_bools.append(bool(t_val))

        n = len(base_bools)
        a = sum(1 for b_p, t_p in zip(base_bools, treat_bools) if b_p and t_p)
        b = sum(1 for b_p, t_p in zip(base_bools, treat_bools) if (not b_p) and t_p)
        c = sum(1 for b_p, t_p in zip(base_bools, treat_bools) if b_p and (not t_p))
        d = sum(1 for b_p, t_p in zip(base_bools, treat_bools) if (not b_p) and (not t_p))

        discordant = b + c
        exact_p = cls._exact_binomial_two_sided_p(b, c)

        if discordant == 0:
            chi2 = 0.0
            asymp_p = 1.0
        else:
            chi2 = math.pow(max(0.0, abs(float(b) - float(c)) - 1.0), 2.0) / float(discordant)
            asymp_p = math.erfc(math.sqrt(chi2 / 2.0))

        use_exact = discordant < cls.EXACT_MCNEMAR_THRESHOLD
        primary_p = exact_p if use_exact else asymp_p
        method_used = "exact_binomial" if use_exact else "chi2_continuity_corrected"

        base_pass_rate = ((a + c) / float(n)) if n > 0 else 0.0
        treat_pass_rate = ((a + b) / float(n)) if n > 0 else 0.0
        paired_diff = ((b - c) / float(n)) if n > 0 else 0.0

        limitations: List[str] = []
        if discordant < 10:
            limitations.append(
                f"Low discordant pair count (b + c = {discordant} < 10); McNemar test has low statistical power to detect small-to-moderate pass rate differences."
            )

        return {
            "test_name": "mcnemar_paired_binary_test",
            "method": method_used,
            "sample_size": n,
            "valid_pair_count": n,
            "dropped_pair_count": len(dropped_case_ids),
            "dropped_case_ids": dropped_case_ids,
            "a_both_pass": a,
            "b_treatment_only": b,
            "c_baseline_only": c,
            "d_both_fail": d,
            "discordant_pairs": discordant,
            "baseline_pass_rate": round(base_pass_rate, 4),
            "treatment_pass_rate": round(treat_pass_rate, 4),
            "paired_pass_rate_difference": round(paired_diff, 4),
            "chi2_statistic": round(chi2, 4),
            "exact_p_value": round(exact_p, 4),
            "asymptotic_p_value": round(asymp_p, 4),
            "p_value": round(primary_p, 4),
            "statistically_significant": bool(primary_p < 0.05),
            "small_sample_warning": discordant < cls.EXACT_MCNEMAR_THRESHOLD,
            "assumptions": [
                "Paired binary outcomes (PASS vs FAIL) on the same test cases.",
                "Exact binomial test used when discordant pairs (b + c) < 25.",
            ],
            "limitations": limitations,
        }

    # ------------------------------------------------------------------
    # v2.2 P0-03: CASE-CLUSTER BOOTSTRAP & MODEL-STRATIFIED STATISTICS
    # ------------------------------------------------------------------
    @classmethod
    def cluster_bootstrap_paired_test(
        cls,
        baseline_records: Sequence[Dict[str, Any]],
        treatment_records: Sequence[Dict[str, Any]],
        value_key: str,
        cluster_key: str = "case_id",
        model_key: str = "model",
        n_boot: int = 2000,
        ci: float = 0.95,
        random_seed: int = 42,
    ) -> Dict[str, Any]:
        """
        v2.2 Section 5 (P0-03): Case-Cluster Bootstrap Test.
        
        Solves Pseudoreplication: When multiple models (e.g. Qwen 1.5B and GPT-5) evaluate the
        same 35 questions, the 70 observations are NOT mutually independent. Standard pooling
        underestimates variance by treating shared question difficulty as independent draws.
        
        Algorithm:
        1. Explicitly pairs baseline and treatment records by (cluster_id, model_name).
        2. Groups paired deltas by cluster_id (case_id).
        3. Within each cluster k, computes the cluster-mean delta: d_k = mean_{m in M_k}(T_{k,m} - B_{k,m}).
        4. Resamples K clusters with replacement for n_boot iterations (seed-deterministic).
        5. Computes the cluster-robust bootstrap distribution, percentile CI, and two-sided empirical p-value.
        """
        if n_boot <= 0:
            raise ValueError("n_boot must be positive.")
        if not (0.0 < ci < 1.0):
            raise ValueError("ci must be between 0.0 and 1.0.")

        def _extract_val(r: Dict[str, Any], k: str) -> Optional[float]:
            v = r.get(k)
            if isinstance(v, dict) and "score" in v:
                v = v["score"]
            if v is None:
                return None
            try:
                vf = float(v)
                if math.isnan(vf) or math.isinf(vf):
                    return None
                return vf
            except (ValueError, TypeError):
                return None

        # Index baseline records by (cluster_id, model_id)
        base_map: Dict[Tuple[str, str], float] = {}
        for r in baseline_records:
            cid = str(r.get(cluster_key) or "")
            mid = str(r.get(model_key) or r.get("model_id") or "default_model")
            if not cid:
                continue
            val = _extract_val(r, value_key)
            if val is not None:
                base_map[(cid, mid)] = val

        # Index treatment records by (cluster_id, model_id)
        treat_map: Dict[Tuple[str, str], float] = {}
        for r in treatment_records:
            cid = str(r.get(cluster_key) or "")
            mid = str(r.get(model_key) or r.get("model_id") or "default_model")
            if not cid:
                continue
            val = _extract_val(r, value_key)
            if val is not None:
                treat_map[(cid, mid)] = val

        common_keys = sorted(set(base_map.keys()) & set(treat_map.keys()))
        if not common_keys:
            return {
                "test_name": "cluster_bootstrap_paired_test",
                "status": "INSUFFICIENT_VALID_PAIRS",
                "cluster_count": 0,
                "total_evaluations": 0,
                "mean_difference": None,
                "ci_lower": None,
                "ci_upper": None,
                "empirical_p_value": None,
                "statistically_significant": False,
            }

        # Group deltas by cluster (case_id)
        cluster_deltas: Dict[str, List[float]] = {}
        for (cid, mid) in common_keys:
            b_val = base_map[(cid, mid)]
            t_val = treat_map[(cid, mid)]
            cluster_deltas.setdefault(cid, []).append(t_val - b_val)

        unique_clusters = sorted(cluster_deltas.keys())
        k_clusters = len(unique_clusters)
        total_evals = len(common_keys)

        # Cluster mean differences
        cluster_means = [sum(cluster_deltas[c]) / float(len(cluster_deltas[c])) for c in unique_clusters]
        observed_mean_diff = sum(cluster_means) / float(k_clusters)

        # Bootstrap resampling at the cluster level
        rng = random.Random(random_seed)
        boot_diffs: List[float] = []
        for _ in range(n_boot):
            sample_means = [cluster_means[rng.randint(0, k_clusters - 1)] for _ in range(k_clusters)]
            boot_diffs.append(sum(sample_means) / float(k_clusters))

        boot_diffs.sort()
        alpha = 1.0 - ci
        lower_idx = int(math.floor(alpha / 2.0 * n_boot))
        upper_idx = int(math.ceil((1.0 - alpha / 2.0) * n_boot)) - 1
        lower_idx = max(0, min(lower_idx, n_boot - 1))
        upper_idx = max(0, min(upper_idx, n_boot - 1))

        ci_lower = boot_diffs[lower_idx]
        ci_upper = boot_diffs[upper_idx]

        le_zero = sum(1 for d in boot_diffs if d <= 0.0) / float(n_boot)
        ge_zero = sum(1 for d in boot_diffs if d >= 0.0) / float(n_boot)
        raw_two_sided_p = min(1.0, 2.0 * min(le_zero, ge_zero))

        ci_excludes_zero = (ci_lower > 0.0) or (ci_upper < 0.0)
        p_val = round(max(alpha, raw_two_sided_p) if (not ci_excludes_zero and raw_two_sided_p < alpha) else raw_two_sided_p, 4)

        return {
            "test_name": "cluster_bootstrap_paired_test",
            "status": "SUCCESS",
            "cluster_count": k_clusters,
            "total_evaluations": total_evals,
            "mean_evaluations_per_cluster": round(total_evals / float(k_clusters), 2),
            "cluster_key": cluster_key,
            "value_key": value_key,
            "observed_mean_difference": round(observed_mean_diff, 4),
            "mean_difference": round(observed_mean_diff, 4),
            "ci_level": ci,
            "ci_lower": round(ci_lower, 4),
            "ci_upper": round(ci_upper, 4),
            "empirical_p_value": p_val,
            "p_value": p_val,
            "statistically_significant": bool(ci_excludes_zero and p_val < alpha),
            "n_boot": n_boot,
            "random_seed": random_seed,
            "pseudoreplication_controlled": True,
            "assumptions": [
                f"Resampling unit is '{cluster_key}' (N={k_clusters} clusters).",
                f"Evaluations within the same {cluster_key} (multi-model) are preserved intact.",
                "Non-parametric cluster bootstrap without asymptotic normality assumption.",
            ],
        }

    @classmethod
    def model_stratified_comparative_analysis(
        cls,
        baseline_records: Sequence[Dict[str, Any]],
        treatment_records: Sequence[Dict[str, Any]],
        continuous_key: str = "factual_correctness",
        binary_key: str = "passed",
        model_key: str = "model",
        case_key: str = "case_id",
        n_boot: int = 2000,
        random_seed: int = 42,
    ) -> Dict[str, Any]:
        """
        v2.2 Section 5 (P0-03): Comprehensive Model-Stratified and Cluster-Aware Comparative Analysis.
        
        Evaluates treatment vs baseline:
        1. Model-by-model paired continuous Bootstrap & exact binary McNemar (independent per model, N=35).
        2. Case-cluster bootstrap pooling across all models (controlling for question-level correlation, K=35, N=70).
        """
        # Collect all models present
        all_models = sorted(list({
            str(r.get(model_key) or r.get("model_id") or "default_model")
            for r in list(baseline_records) + list(treatment_records)
        }))

        by_model: Dict[str, Dict[str, Any]] = {}
        for m in all_models:
            b_m = [r for r in baseline_records if str(r.get(model_key) or r.get("model_id") or "default_model") == m]
            t_m = [r for r in treatment_records if str(r.get(model_key) or r.get("model_id") or "default_model") == m]
            
            # Continuous paired test
            cont_res = cls.paired_bootstrap_ci(
                baseline_scores=b_m,
                treatment_scores=t_m,
                value_key=continuous_key,
                n_boot=n_boot,
                random_seed=random_seed,
            )
            # Binary paired test
            bin_res = cls.mcnemar_test(
                baseline_Outcomes=b_m,
                treatment_Outcomes=t_m,
                outcome_key=binary_key,
            )
            by_model[m] = {
                "model": m,
                "sample_size": cont_res.get("sample_size", 0),
                "continuous_metric": {
                    "metric": continuous_key,
                    "baseline_mean": cont_res.get("baseline_mean"),
                    "treatment_mean": cont_res.get("treatment_mean"),
                    "mean_difference": cont_res.get("mean_difference"),
                    "ci_95": [cont_res.get("ci_lower"), cont_res.get("ci_upper")],
                    "p_value": cont_res.get("p_value"),
                    "statistically_significant": cont_res.get("statistically_significant"),
                },
                "binary_metric": {
                    "metric": binary_key,
                    "baseline_pass_rate": bin_res.get("baseline_pass_rate"),
                    "treatment_pass_rate": bin_res.get("treatment_pass_rate"),
                    "pass_rate_difference": bin_res.get("paired_pass_rate_difference"),
                    "contingency_table": {
                        "both_pass_a": bin_res.get("a_both_pass"),
                        "treatment_only_b": bin_res.get("b_treatment_only"),
                        "baseline_only_c": bin_res.get("c_baseline_only"),
                        "both_fail_d": bin_res.get("d_both_fail"),
                    },
                    "method": bin_res.get("method"),
                    "p_value": bin_res.get("p_value"),
                    "statistically_significant": bin_res.get("statistically_significant"),
                },
            }

        # Cluster-level bootstrap across all evaluations
        cluster_cont = cls.cluster_bootstrap_paired_test(
            baseline_records=baseline_records,
            treatment_records=treatment_records,
            value_key=continuous_key,
            cluster_key=case_key,
            model_key=model_key,
            n_boot=n_boot,
            random_seed=random_seed,
        )

        # For binary pass rate cluster bootstrap
        cluster_bin = cls.cluster_bootstrap_paired_test(
            baseline_records=baseline_records,
            treatment_records=treatment_records,
            value_key=binary_key,
            cluster_key=case_key,
            model_key=model_key,
            n_boot=n_boot,
            random_seed=random_seed,
        )

        return {
            "analysis_type": "model_stratified_and_cluster_aware",
            "models": all_models,
            "by_model": by_model,
            "case_cluster_pooled": {
                "clusters_n": cluster_cont.get("cluster_count", 0),
                "total_evaluations_n": cluster_cont.get("total_evaluations", 0),
                "continuous_factual_correctness": {
                    "mean_difference": cluster_cont.get("mean_difference"),
                    "cluster_robust_ci_95": [cluster_cont.get("ci_lower"), cluster_cont.get("ci_upper")],
                    "cluster_p_value": cluster_cont.get("p_value"),
                    "statistically_significant": cluster_cont.get("statistically_significant"),
                },
                "binary_pass_rate": {
                    "mean_difference": cluster_bin.get("mean_difference"),
                    "cluster_robust_ci_95": [cluster_bin.get("ci_lower"), cluster_bin.get("ci_upper")],
                    "cluster_p_value": cluster_bin.get("p_value"),
                    "statistically_significant": cluster_bin.get("statistically_significant"),
                },
            },
            "scientific_note": (
                "Case-cluster bootstrap resamples unique questions (case_id clusters) rather than rows, "
                "correcting for shared question difficulty across models and preventing pseudoreplication."
            ),
        }
