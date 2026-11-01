"""
Pure Deterministic Mathematical Retrieval Metrics.
Computes Precision@K, Recall@K, HitRate@K, Mean Reciprocal Rank (MRR), and NDCG@K.
Verified via unit tests with closed-form mathematical solutions.
"""

import math
from typing import Any, Dict, List, Sequence, Set, Union


def precision_at_k(relevant_ids: Set[str], retrieved_ids: Sequence[str], k: int) -> float:
    """
    Precision@K = |Relevant ∩ Retrieved[:K]| / K
    Returns 0.0 if k <= 0 or retrieved_ids is empty.
    """
    if k <= 0 or not retrieved_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    hits = len(relevant_ids & top_k)
    return hits / float(k)


def recall_at_k(relevant_ids: Set[str], retrieved_ids: Sequence[str], k: int) -> float:
    """
    Recall@K = |Relevant ∩ Retrieved[:K]| / |Relevant|
    Returns 0.0 if relevant_ids is empty.
    """
    if not relevant_ids:
        return 0.0
    if k <= 0 or not retrieved_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    hits = len(relevant_ids & top_k)
    return hits / float(len(relevant_ids))


def hit_rate_at_k(relevant_ids: Set[str], retrieved_ids: Sequence[str], k: int) -> float:
    """
    HitRate@K (Binary indicator: 1.0 if at least one relevant document in top-K, else 0.0)
    """
    if k <= 0 or not retrieved_ids or not relevant_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    return 1.0 if bool(relevant_ids & top_k) else 0.0


def reciprocal_rank(relevant_ids: Set[str], retrieved_ids: Sequence[str]) -> float:
    """
    Reciprocal Rank = 1 / rank_of_first_relevant_document (1-indexed).
    Returns 0.0 if no relevant document appears in retrieved_ids.
    """
    if not relevant_ids or not retrieved_ids:
        return 0.0
    for rank_idx, doc_id in enumerate(retrieved_ids, 1):
        if doc_id in relevant_ids:
            return 1.0 / float(rank_idx)
    return 0.0


def mean_reciprocal_rank(per_query_rr: Sequence[float]) -> float:
    """MRR = (1 / N) * Σ (RR_i)"""
    if not per_query_rr:
        return 0.0
    return float(sum(per_query_rr)) / float(len(per_query_rr))


def dcg_at_k(relevance_grades: Sequence[Union[int, float]], k: int) -> float:
    """
    Discounted Cumulative Gain:
    DCG@K = Σ_{i=1}^{K} (2^{rel_i} - 1) / log2(i + 1)
    """
    if k <= 0 or not relevance_grades:
        return 0.0
    dcg = 0.0
    for i in range(min(k, len(relevance_grades))):
        rel = float(relevance_grades[i])
        dcg += (math.pow(2.0, rel) - 1.0) / math.log2(i + 2.0)
    return dcg


def ndcg_at_k(relevance_grades: Sequence[Union[int, float]], k: int) -> float:
    """
    Normalized Discounted Cumulative Gain:
    nDCG@K = DCG@K / IDCG@K
    Returns 0.0 if ideal DCG is 0.0.
    """
    if k <= 0 or not relevance_grades:
        return 0.0
    actual_dcg = dcg_at_k(relevance_grades, k)
    ideal_grades = sorted(relevance_grades, reverse=True)
    ideal_dcg = dcg_at_k(ideal_grades, k)
    if ideal_dcg == 0.0:
        return 0.0
    return actual_dcg / ideal_dcg


def compute_query_retrieval_metrics(
    relevant_ids: Set[str],
    retrieved_ids: Sequence[str],
    relevance_grades: Sequence[Union[int, float]],
    k_list: Sequence[int] = (1, 3, 5, 10),
) -> Dict[str, Any]:
    """Computes full retrieval metric profile for a single query across multiple cutoffs K."""
    metrics: Dict[str, Any] = {
        "reciprocal_rank": reciprocal_rank(relevant_ids, retrieved_ids)
    }
    for k in k_list:
        metrics[f"precision@{k}"] = precision_at_k(relevant_ids, retrieved_ids, k)
        metrics[f"recall@{k}"] = recall_at_k(relevant_ids, retrieved_ids, k)
        metrics[f"hit_rate@{k}"] = hit_rate_at_k(relevant_ids, retrieved_ids, k)
        metrics[f"ndcg@{k}"] = ndcg_at_k(relevance_grades, k)
    return metrics
