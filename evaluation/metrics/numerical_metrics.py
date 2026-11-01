"""
Numerical & Agronomic Scientific Validation Metrics.
Evaluates calculation models (FAO-56, Water Balance) against exact theoretical oracles.
Computes Absolute Error, Relative Error, MAE, RMSE, and Percentage Within Tolerance.
"""

import math
from typing import Dict, List, Optional, Sequence, Union


def absolute_error(predicted: float, oracle: float) -> float:
    """AE = |Predicted - Oracle|"""
    return abs(float(predicted) - float(oracle))


def relative_error(predicted: float, oracle: float) -> Optional[float]:
    """RE = |Predicted - Oracle| / |Oracle| (returns None if Oracle is 0.0)"""
    if abs(float(oracle)) < 1e-12:
        return None
    return abs(float(predicted) - float(oracle)) / abs(float(oracle))


def mean_absolute_error(predictions: Sequence[float], oracles: Sequence[float]) -> float:
    """MAE = (1 / N) * Σ |y_pred - y_true|"""
    if not predictions or not oracles or len(predictions) != len(oracles):
        raise ValueError("Predictions and oracles must be non-empty and of equal length.")
    errors = [abs(float(p) - float(o)) for p, o in zip(predictions, oracles)]
    return sum(errors) / float(len(errors))


def root_mean_squared_error(predictions: Sequence[float], oracles: Sequence[float]) -> float:
    """RMSE = sqrt( (1 / N) * Σ (y_pred - y_true)^2 )"""
    if not predictions or not oracles or len(predictions) != len(oracles):
        raise ValueError("Predictions and oracles must be non-empty and of equal length.")
    squared_errors = [math.pow(float(p) - float(o), 2.0) for p, o in zip(predictions, oracles)]
    return math.sqrt(sum(squared_errors) / float(len(squared_errors)))


def percentage_within_tolerance(
    predictions: Sequence[float],
    oracles: Sequence[float],
    tolerances: Union[float, Sequence[float]]
) -> float:
    """
    Computes percentage of predictions that lie within allowed tolerance bound:
    |predicted - oracle| <= tolerance
    """
    if not predictions or not oracles or len(predictions) != len(oracles):
        raise ValueError("Predictions and oracles must be non-empty and of equal length.")

    if isinstance(tolerances, (int, float)):
        tol_list = [float(tolerances)] * len(predictions)
    else:
        tol_list = [float(t) for t in tolerances]
        if len(tol_list) != len(predictions):
            raise ValueError("Tolerances list must match predictions length.")

    within = 0
    for p, o, tol in zip(predictions, oracles, tol_list):
        if abs(float(p) - float(o)) <= tol + 1e-9:
            within += 1

    return (float(within) / float(len(predictions))) * 100.0


def compute_numerical_validation_summary(
    predictions: Sequence[float],
    oracles: Sequence[float],
    tolerances: Union[float, Sequence[float]]
) -> Dict[str, float]:
    """Generates complete scientific error summary for numerical models."""
    return {
        "mae": mean_absolute_error(predictions, oracles),
        "rmse": root_mean_squared_error(predictions, oracles),
        "pct_within_tolerance": percentage_within_tolerance(predictions, oracles, tolerances),
        "sample_size": len(predictions),
    }
