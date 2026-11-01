"""
Metrics Package for Farm AIoT Evaluation Framework.
"""

from evaluation.metrics.retrieval_metrics import (
    precision_at_k,
    recall_at_k,
    hit_rate_at_k,
    reciprocal_rank,
    mean_reciprocal_rank,
    dcg_at_k,
    ndcg_at_k,
    compute_query_retrieval_metrics,
)
from evaluation.metrics.agent_metrics import (
    tool_selection_accuracy,
    tool_argument_accuracy,
    safety_violation_rate,
    task_success_rate,
)
from evaluation.metrics.numerical_metrics import (
    absolute_error,
    relative_error,
    mean_absolute_error,
    root_mean_squared_error,
    percentage_within_tolerance,
    compute_numerical_validation_summary,
)
from evaluation.metrics.ragas_adapter import RagasEvaluationAdapter

__all__ = [
    "precision_at_k",
    "recall_at_k",
    "hit_rate_at_k",
    "reciprocal_rank",
    "mean_reciprocal_rank",
    "dcg_at_k",
    "ndcg_at_k",
    "compute_query_retrieval_metrics",
    "tool_selection_accuracy",
    "tool_argument_accuracy",
    "safety_violation_rate",
    "task_success_rate",
    "absolute_error",
    "relative_error",
    "mean_absolute_error",
    "root_mean_squared_error",
    "percentage_within_tolerance",
    "compute_numerical_validation_summary",
    "RagasEvaluationAdapter",
]
