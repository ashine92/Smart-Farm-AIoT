"""
Hybrid retrieval pathway comparison (Dense vs Sparse vs Hybrid).
Computes separate metrics for each pathway and delta values to
support ablation experiments.
"""

from typing import Dict, List, Set

from tests.rag_eval.eval_models import (
    HybridReport,
    PathwayMetrics,
    RetrievalSnapshot,
)
from tests.rag_eval.retrieval.retrieval_metrics import (
    K_VALUES,
    mean_metric,
    mrr as compute_mrr,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)


class HybridAnalyzer:
    """Compares dense, sparse, and hybrid retrieval pathways."""

    def compare(
        self,
        snapshots: List[RetrievalSnapshot],
        ground_truths: Dict[str, Set[str]],
        relevance_map: Dict[str, Dict[str, int]],
    ) -> HybridReport:
        """
        Compute per-pathway metrics and deltas.

        Args:
            snapshots: List of RetrievalSnapshot (one per query).
            ground_truths: {query_id: set of relevant chunk_ids}.
            relevance_map: {query_id: {chunk_id: relevance_grade}}.

        Returns:
            HybridReport with dense/sparse/hybrid metrics and deltas.
        """
        dense_rrs, sparse_rrs, hybrid_rrs = [], [], []
        dense_recalls: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        sparse_recalls: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        hybrid_recalls: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        dense_precisions: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        sparse_precisions: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        hybrid_precisions: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        dense_ndcgs: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        sparse_ndcgs: Dict[int, List[float]] = {k: [] for k in K_VALUES}
        hybrid_ndcgs: Dict[int, List[float]] = {k: [] for k in K_VALUES}

        only_dense_set: Set[str] = set()
        only_sparse_set: Set[str] = set()

        for snap in snapshots:
            gt = ground_truths.get(snap.query_id, set())
            rel_map = relevance_map.get(snap.query_id, {})

            if not gt:
                continue

            dense_ids = [c.chunk_id for c in snap.dense_results]
            sparse_ids = [c.chunk_id for c in snap.sparse_results]
            hybrid_ids = [c.chunk_id for c in snap.hybrid_results]

            # Build graded relevance lists for nDCG
            dense_grades = [rel_map.get(cid, 0) for cid in dense_ids]
            sparse_grades = [rel_map.get(cid, 0) for cid in sparse_ids]
            hybrid_grades = [rel_map.get(cid, 0) for cid in hybrid_ids]

            # Reciprocal ranks
            dense_rrs.append(reciprocal_rank(gt, dense_ids))
            sparse_rrs.append(reciprocal_rank(gt, sparse_ids))
            hybrid_rrs.append(reciprocal_rank(gt, hybrid_ids))

            for k in K_VALUES:
                dense_recalls[k].append(recall_at_k(gt, dense_ids, k))
                sparse_recalls[k].append(recall_at_k(gt, sparse_ids, k))
                hybrid_recalls[k].append(recall_at_k(gt, hybrid_ids, k))

                dense_precisions[k].append(precision_at_k(gt, dense_ids, k))
                sparse_precisions[k].append(precision_at_k(gt, sparse_ids, k))
                hybrid_precisions[k].append(precision_at_k(gt, hybrid_ids, k))

                dense_ndcgs[k].append(ndcg_at_k(dense_grades, k))
                sparse_ndcgs[k].append(ndcg_at_k(sparse_grades, k))
                hybrid_ndcgs[k].append(ndcg_at_k(hybrid_grades, k))

            # Track unique findings
            dense_found = set(dense_ids) & gt
            sparse_found = set(sparse_ids) & gt
            only_dense_set.update(dense_found - sparse_found)
            only_sparse_set.update(sparse_found - dense_found)

        # Build pathway metrics
        def _build_pathway(recalls, precisions, rrs, ndcgs) -> PathwayMetrics:
            return PathwayMetrics(
                recall={k: round(mean_metric(recalls[k]), 4) for k in K_VALUES},
                precision={k: round(mean_metric(precisions[k]), 4) for k in K_VALUES},
                mrr=round(compute_mrr(rrs), 4),
                ndcg={k: round(mean_metric(ndcgs[k]), 4) for k in K_VALUES},
            )

        dense_metrics = _build_pathway(dense_recalls, dense_precisions, dense_rrs, dense_ndcgs)
        sparse_metrics = _build_pathway(sparse_recalls, sparse_precisions, sparse_rrs, sparse_ndcgs)
        hybrid_metrics = _build_pathway(hybrid_recalls, hybrid_precisions, hybrid_rrs, hybrid_ndcgs)

        # Deltas
        delta_recall = {
            k: round(hybrid_metrics.recall.get(k, 0) - dense_metrics.recall.get(k, 0), 4)
            for k in K_VALUES
        }
        delta_mrr = round(hybrid_metrics.mrr - dense_metrics.mrr, 4)

        return HybridReport(
            dense=dense_metrics,
            sparse=sparse_metrics,
            hybrid=hybrid_metrics,
            delta_recall=delta_recall,
            delta_mrr=delta_mrr,
            only_dense_found=sorted(only_dense_set),
            only_sparse_found=sorted(only_sparse_set),
        )
