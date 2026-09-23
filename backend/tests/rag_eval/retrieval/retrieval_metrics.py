"""
Deterministic retrieval metric functions for RAG evaluation.
All metrics are computed from ground truth chunk IDs and retrieved chunk IDs.
No LLM is used in any computation here.
"""

import math
from typing import Dict, List, Set

K_VALUES = [1, 3, 5, 10]


def recall_at_k(
    relevant_ids: Set[str],
    retrieved_ids: List[str],
    k: int,
) -> float:
    """
    Recall@k = |relevant ∩ retrieved@k| / |relevant|

    Args:
        relevant_ids: Set of ground truth relevant chunk IDs.
        retrieved_ids: Ordered list of retrieved chunk IDs (rank order).
        k: Cutoff position.

    Returns:
        Recall value in [0.0, 1.0]. Returns 0.0 if no relevant documents exist.
    """
    if not relevant_ids:
        return 0.0
    top_k = set(retrieved_ids[:k])
    hits = relevant_ids & top_k
    return len(hits) / len(relevant_ids)


def precision_at_k(
    relevant_ids: Set[str],
    retrieved_ids: List[str],
    k: int,
) -> float:
    """
    Precision@k = |relevant ∩ retrieved@k| / k

    Args:
        relevant_ids: Set of ground truth relevant chunk IDs.
        retrieved_ids: Ordered list of retrieved chunk IDs (rank order).
        k: Cutoff position.

    Returns:
        Precision value in [0.0, 1.0]. Returns 0.0 if k is 0.
    """
    if k <= 0:
        return 0.0
    top_k = set(retrieved_ids[:k])
    hits = relevant_ids & top_k
    return len(hits) / k


def reciprocal_rank(
    relevant_ids: Set[str],
    retrieved_ids: List[str],
) -> float:
    """
    Reciprocal Rank = 1 / rank_of_first_relevant_document

    Args:
        relevant_ids: Set of ground truth relevant chunk IDs.
        retrieved_ids: Ordered list of retrieved chunk IDs (rank order).

    Returns:
        Reciprocal rank in (0.0, 1.0] or 0.0 if no relevant document found.
    """
    if not relevant_ids:
        return 0.0
    for rank_idx, chunk_id in enumerate(retrieved_ids):
        if chunk_id in relevant_ids:
            return 1.0 / (rank_idx + 1)
    return 0.0


def mrr(per_query_rrs: List[float]) -> float:
    """
    Mean Reciprocal Rank = (1/N) * Σ(1/rank_i)

    Args:
        per_query_rrs: List of reciprocal rank values, one per query.

    Returns:
        MRR value in [0.0, 1.0]. Returns 0.0 if list is empty.
    """
    if not per_query_rrs:
        return 0.0
    return sum(per_query_rrs) / len(per_query_rrs)


def _dcg_at_k(relevance_grades: List[int], k: int) -> float:
    """
    Discounted Cumulative Gain at k.
    DCG@k = Σ_{i=1}^{k} (2^rel_i - 1) / log2(i + 1)
    """
    dcg = 0.0
    for i in range(min(k, len(relevance_grades))):
        rel = relevance_grades[i]
        dcg += (2 ** rel - 1) / math.log2(i + 2)  # i+2 because i is 0-indexed
    return dcg


def ndcg_at_k(
    relevance_grades: List[int],
    k: int,
) -> float:
    """
    Normalized Discounted Cumulative Gain at k.
    nDCG@k = DCG@k / IDCG@k

    Args:
        relevance_grades: List of relevance grades in retrieval order.
            Each grade is 0-3 (0=irrelevant, 3=direct answer).
        k: Cutoff position.

    Returns:
        nDCG value in [0.0, 1.0]. Returns 0.0 if IDCG is 0.
    """
    if not relevance_grades or k <= 0:
        return 0.0

    dcg = _dcg_at_k(relevance_grades, k)

    # Ideal ranking: sort all grades descending
    ideal_grades = sorted(relevance_grades, reverse=True)
    idcg = _dcg_at_k(ideal_grades, k)

    if idcg == 0.0:
        return 0.0

    return dcg / idcg


def mean_metric(values: List[float]) -> float:
    """Compute arithmetic mean of a list of metric values."""
    if not values:
        return 0.0
    return sum(values) / len(values)


# ---------------------------------------------------------------------------
# High-level aggregation helpers
# ---------------------------------------------------------------------------

def compute_all_retrieval_metrics(
    relevant_ids: Set[str],
    retrieved_ids: List[str],
    relevance_grades: List[int],
) -> Dict[str, Dict[int, float] | float]:
    """
    Compute all standard retrieval metrics for a single query.

    Args:
        relevant_ids: Set of ground truth chunk IDs (relevance >= 1).
        retrieved_ids: Ordered list of retrieved chunk IDs.
        relevance_grades: Relevance grades in retrieval order (for nDCG).

    Returns:
        Dictionary with keys: recall, precision, reciprocal_rank, ndcg.
    """
    recall_vals = {}
    precision_vals = {}
    ndcg_vals = {}

    for k in K_VALUES:
        recall_vals[k] = recall_at_k(relevant_ids, retrieved_ids, k)
        precision_vals[k] = precision_at_k(relevant_ids, retrieved_ids, k)
        ndcg_vals[k] = ndcg_at_k(relevance_grades, k)

    rr = reciprocal_rank(relevant_ids, retrieved_ids)

    return {
        "recall": recall_vals,
        "precision": precision_vals,
        "reciprocal_rank": rr,
        "ndcg": ndcg_vals,
    }


def match_ground_truth(
    retrieved_chunk_id: str,
    retrieved_doc_id: str,
    ground_truth_chunks: list,
) -> tuple:
    """
    Match a retrieved chunk against ground truth, prioritizing chunk_id over document_id.

    Args:
        retrieved_chunk_id: The chunk_id of the retrieved result.
        retrieved_doc_id: The document_id of the retrieved result.
        ground_truth_chunks: List of GroundTruthChunk objects.

    Returns:
        Tuple of (relevance: int | None, match_type: str | None).
        match_type is "chunk_id", "document_id", or None.
    """
    # Priority 1: chunk_id exact match
    for gt in ground_truth_chunks:
        if gt.chunk_id == retrieved_chunk_id:
            return gt.relevance, "chunk_id"

    # Priority 2: document_id match (fallback, less precise)
    for gt in ground_truth_chunks:
        if gt.document_id == retrieved_doc_id:
            return gt.relevance, "document_id"

    return None, None
