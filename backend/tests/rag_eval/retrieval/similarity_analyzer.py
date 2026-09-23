"""
Similarity score analysis for RAG evaluation.
Identifies false positives, false negatives, and provides score distribution
statistics with candidate threshold suggestions (NOT hardcoded thresholds).
"""

import statistics
from typing import Dict, List, Optional

from tests.rag_eval.eval_models import (
    FalseNegativeEntry,
    FalsePositiveEntry,
    QueryEvalResult,
    SimilarityReport,
    ThresholdCandidate,
)


class SimilarityAnalyzer:
    """Analyzes retrieval score calibration without hardcoding thresholds."""

    def analyze(self, eval_results: List[QueryEvalResult]) -> SimilarityReport:
        """
        Analyze score distribution and identify calibration issues.

        Args:
            eval_results: Per-query evaluation results with ground truth annotations.

        Returns:
            SimilarityReport with distribution stats, false positives/negatives,
            and candidate threshold sweep.
        """
        all_scores: List[float] = []
        false_positives: List[FalsePositiveEntry] = []
        false_negatives: List[FalseNegativeEntry] = []
        labeled_scores: List[tuple] = []  # (score, is_relevant)

        for qr in eval_results:
            if qr.test_case.is_negative:
                continue

            gt_chunk_ids = qr.test_case.relevant_chunk_ids
            retrieved_chunk_ids = {c.chunk_id for c in qr.retrieved_chunks}

            for chunk in qr.retrieved_chunks:
                all_scores.append(chunk.retrieval_score)
                gt_rel = chunk.ground_truth_relevance or 0
                is_relevant = gt_rel >= 2

                labeled_scores.append((chunk.retrieval_score, is_relevant))

                # High score but irrelevant
                if chunk.retrieval_score >= 0.6 and gt_rel == 0:
                    false_positives.append(FalsePositiveEntry(
                        chunk_id=chunk.chunk_id,
                        query_id=qr.test_case.id,
                        retrieval_score=chunk.retrieval_score,
                        ground_truth_relevance=gt_rel,
                    ))

            # Ground truth chunks not found in retrieved set
            for gt in qr.test_case.ground_truth_chunks:
                if gt.relevance >= 2 and gt.chunk_id not in retrieved_chunk_ids:
                    false_negatives.append(FalseNegativeEntry(
                        chunk_id=gt.chunk_id,
                        query_id=qr.test_case.id,
                        ground_truth_relevance=gt.relevance,
                    ))

        # Score distribution statistics
        score_dist: Dict[str, float] = {}
        if all_scores:
            sorted_scores = sorted(all_scores)
            score_dist = {
                "count": float(len(all_scores)),
                "mean": round(statistics.mean(all_scores), 4),
                "std": round(statistics.stdev(all_scores), 4) if len(all_scores) > 1 else 0.0,
                "min": round(min(all_scores), 4),
                "max": round(max(all_scores), 4),
                "p25": round(sorted_scores[len(sorted_scores) // 4], 4),
                "p50": round(sorted_scores[len(sorted_scores) // 2], 4),
                "p75": round(sorted_scores[3 * len(sorted_scores) // 4], 4),
            }

        # Threshold sweep (candidate thresholds, NOT recommendations)
        threshold_sweep = self._sweep_thresholds(labeled_scores)

        return SimilarityReport(
            score_distribution=score_dist,
            false_positives=false_positives,
            false_negatives=false_negatives,
            threshold_sweep=threshold_sweep,
        )

    def _sweep_thresholds(
        self, labeled_scores: List[tuple]
    ) -> List[ThresholdCandidate]:
        """
        Sweep candidate thresholds and compute precision/recall at each.
        These are CANDIDATES for experimental validation, not recommendations.
        """
        if not labeled_scores:
            return []

        candidates: List[ThresholdCandidate] = []
        thresholds = [0.3, 0.4, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8]

        total_relevant = sum(1 for _, is_rel in labeled_scores if is_rel)
        if total_relevant == 0:
            return []

        for threshold in thresholds:
            above = [(s, r) for s, r in labeled_scores if s >= threshold]
            if not above:
                candidates.append(ThresholdCandidate(
                    threshold=threshold, precision=0.0, recall=0.0, f1=0.0
                ))
                continue

            tp = sum(1 for _, r in above if r)
            precision = tp / len(above) if above else 0.0
            recall = tp / total_relevant
            f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

            candidates.append(ThresholdCandidate(
                threshold=threshold,
                precision=round(precision, 4),
                recall=round(recall, 4),
                f1=round(f1, 4),
            ))

        return candidates
