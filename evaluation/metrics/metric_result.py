"""
Standardized Metric Result, Execution Mode, Metric Engine, and Case Status Models
for Farm AIoT Evaluation Framework (v2.1).
Ensures strict distinction between valid scores, NOT_APPLICABLE metrics (e.g., Faithfulness in No-RAG
or Empty Claims / Abstention), NOT_EVALUATED metrics, and runtime/judge ERRORs,
while tracking full provenance (`metric_engine`, `ragas_version`, `judge_model`, `execution_mode`).
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import math
import statistics
from typing import Any, Dict, List, Optional, Sequence, Union


class MetricStatus(str, Enum):
    """Lifecycle status of an individual metric evaluation."""
    SUCCESS = "SUCCESS"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_EVALUATED = "NOT_EVALUATED"
    BLOCKED = "BLOCKED"
    ERROR = "ERROR"


class CaseEvaluationStatus(str, Enum):
    """Lifecycle status of a test case evaluation."""
    PASS = "PASS"
    FAIL = "FAIL"
    ERROR = "ERROR"
    NOT_RUN = "NOT_RUN"
    BLOCKED = "BLOCKED"


class ExecutionMode(str, Enum):
    """
    Scientific execution provenance classification (v2.2):
    - LIVE_MODEL_INFERENCE: Live model performed API inference.
    - LIVE_RAGAS_JUDGE: Live Ragas evaluation with real LLM Judge.
    - OFFLINE_REPLAY: Offline evaluation using pre-saved responses.
    - DETERMINISTIC_VALIDATION: Algorithmic/rule-based scoring.
    - MOCK_TOOL_TEST: Simulated tool dispatcher tests.
    - MOCK_JUDGE: Mock/contract judge execution.
    - SANDBOX_INTEGRATION: Full integration in an isolated sandbox.
    - WOKWI_SIMULATION: Firmware simulation in Wokwi.
    - PHYSICAL_HARDWARE: Physical ESP32 hardware device.
    - NOT_EXECUTED: Not run.
    - REAL_EXECUTION / OFFLINE_RECOMPUTED / SIMULATED / SYNTHETIC_TEST / HUMAN_VERIFIED: (Legacy backwards compatibility).
    """
    LIVE_MODEL_INFERENCE = "LIVE_MODEL_INFERENCE"
    LIVE_RAGAS_JUDGE = "LIVE_RAGAS_JUDGE"
    OFFLINE_REPLAY = "OFFLINE_REPLAY"
    DETERMINISTIC_VALIDATION = "DETERMINISTIC_VALIDATION"
    DETERMINISTIC = "DETERMINISTIC"
    MOCK_TOOL_TEST = "MOCK_TOOL_TEST"
    MOCK_JUDGE = "MOCK_JUDGE"
    SANDBOX_INTEGRATION = "SANDBOX_INTEGRATION"
    WOKWI_SIMULATION = "WOKWI_SIMULATION"
    PHYSICAL_HARDWARE = "PHYSICAL_HARDWARE"
    NOT_EXECUTED = "NOT_EXECUTED"

    # Legacy enum values
    REAL_EXECUTION = "REAL_EXECUTION"
    OFFLINE_RECOMPUTED = "OFFLINE_RECOMPUTED"
    SIMULATED = "SIMULATED"
    SYNTHETIC_TEST = "SYNTHETIC_TEST"
    HUMAN_VERIFIED = "HUMAN_VERIFIED"
    NOT_RUN = "NOT_RUN"
    BLOCKED = "BLOCKED"


class MetricEngine(str, Enum):
    """
    Explicitly distinguishes how a metric was computed (v2.1 Section 4.4):
    - RAGAS: Computed via the official `ragas` library + configured LLM Judge / Embeddings.
    - CUSTOM: Custom heuristic / hybrid reference-grounded scorer.
    - DETERMINISTIC: Exact mathematical / lexical / rule-based formula.
    - HUMAN: Human expert annotation.
    """
    RAGAS = "RAGAS"
    CUSTOM = "CUSTOM"
    DETERMINISTIC = "DETERMINISTIC"
    HUMAN = "HUMAN"


def compute_input_hash(*parts: Any) -> str:
    """Computes a deterministic SHA-256 hex digest (first 16 chars) over metric inputs."""
    hasher = hashlib.sha256()
    for part in parts:
        if isinstance(part, (dict, list, tuple)):
            serialized = json.dumps(part, ensure_ascii=False, sort_keys=True)
        elif part is None:
            serialized = "<NONE>"
        else:
            serialized = str(part)
        hasher.update(serialized.encode("utf-8"))
        hasher.update(b"|")
    return hasher.hexdigest()[:16]


@dataclass
class MetricResult:
    """
    Standardized container for a single evaluation metric output (v2.1).
    `score` may be None when status is NOT_APPLICABLE, NOT_EVALUATED, or ERROR.
    """
    metric_name: str
    score: Optional[float]
    status: MetricStatus = MetricStatus.SUCCESS
    reason: str = "OK"
    metric_version: str = "2.1.0"
    metric_engine: Union[MetricEngine, str] = MetricEngine.DETERMINISTIC
    evaluator: str = "deterministic_v2.1"
    ragas_version: Optional[str] = None
    judge_model: Optional[str] = None
    judge_provider: Optional[str] = None
    judge_prompt_version: Optional[str] = None
    input_hash: str = ""
    evaluation_timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    details: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if isinstance(self.status, str):
            self.status = MetricStatus(self.status)
        if isinstance(self.metric_engine, str):
            try:
                self.metric_engine = MetricEngine(self.metric_engine)
            except ValueError:
                self.metric_engine = MetricEngine.CUSTOM
        if self.status != MetricStatus.SUCCESS:
            # Non-SUCCESS metrics must never silently masquerade as 0.0 or 1.0
            self.score = None
        elif self.score is not None:
            if math.isnan(self.score) or math.isinf(self.score):
                self.score = None
                self.status = MetricStatus.ERROR
                self.reason = "Metric produced NaN or Inf score."
            else:
                self.score = round(float(self.score), 4)

    @property
    def evaluation_details(self) -> Dict[str, Any]:
        """Alias for `details` required by v2.1 Section 4.4."""
        return self.details

    def to_dict(self) -> Dict[str, Any]:
        engine_val = (
            self.metric_engine.value
            if isinstance(self.metric_engine, MetricEngine)
            else str(self.metric_engine)
        )
        return {
            "metric_name": self.metric_name,
            "score": self.score,
            "status": self.status.value,
            "reason": self.reason,
            "metric_version": self.metric_version,
            "metric_engine": engine_val,
            "evaluator": self.evaluator,
            "ragas_version": self.ragas_version,
            "judge_model": self.judge_model,
            "judge_provider": self.judge_provider,
            "judge_prompt_version": self.judge_prompt_version,
            "input_hash": self.input_hash,
            "evaluation_timestamp": self.evaluation_timestamp,
            "details": self.details,
            "evaluation_details": self.details,
        }


def aggregate_metric_results(
    results: Sequence[Union[MetricResult, Dict[str, Any], Optional[float]]],
    metric_name: str = "unknown_metric",
) -> Dict[str, Any]:
    """
    Aggregates a collection of MetricResult objects (or dicts) without polluting means
    with NOT_APPLICABLE, NOT_EVALUATED, or ERROR entries.
    """
    valid_scores: List[float] = []
    error_count = 0
    not_applicable_count = 0
    not_evaluated_count = 0
    total_count = len(results)
    engines_seen: List[str] = []

    for item in results:
        if isinstance(item, MetricResult):
            status = item.status
            score = item.score
            eng = item.metric_engine.value if isinstance(item.metric_engine, MetricEngine) else str(item.metric_engine)
            if eng not in engines_seen:
                engines_seen.append(eng)
        elif isinstance(item, dict):
            raw_status = item.get("status", MetricStatus.SUCCESS.value)
            status = MetricStatus(raw_status) if raw_status in MetricStatus._value2member_map_ else MetricStatus.ERROR
            score = item.get("score")
            eng = item.get("metric_engine")
            if eng and str(eng) not in engines_seen:
                engines_seen.append(str(eng))
        elif item is None:
            status = MetricStatus.NOT_APPLICABLE
            score = None
        elif isinstance(item, (int, float)):
            if math.isnan(item) or math.isinf(item):
                status = MetricStatus.ERROR
                score = None
            else:
                status = MetricStatus.SUCCESS
                score = float(item)
        else:
            status = MetricStatus.ERROR
            score = None

        if status == MetricStatus.SUCCESS and score is not None:
            valid_scores.append(float(score))
        elif status == MetricStatus.ERROR:
            error_count += 1
        elif status == MetricStatus.NOT_APPLICABLE:
            not_applicable_count += 1
        elif status == MetricStatus.NOT_EVALUATED:
            not_evaluated_count += 1
        else:
            error_count += 1

    valid_n = len(valid_scores)
    applicable_n = total_count - not_applicable_count
    completion_rate = (float(valid_n) / float(applicable_n)) if applicable_n > 0 else None

    if valid_n == 0:
        return {
            "metric_name": metric_name,
            "metric_engine": engines_seen[0] if len(engines_seen) == 1 else (engines_seen or None),
            "mean": None,
            "median": None,
            "std": None,
            "min": None,
            "max": None,
            "total_count": total_count,
            "valid_sample_count": 0,
            "error_count": error_count,
            "not_applicable_count": not_applicable_count,
            "not_evaluated_count": not_evaluated_count,
            "completion_rate": round(completion_rate, 4) if completion_rate is not None else None,
            "status": (
                MetricStatus.NOT_APPLICABLE.value
                if not_applicable_count == total_count and total_count > 0
                else (MetricStatus.ERROR.value if error_count > 0 else MetricStatus.NOT_EVALUATED.value)
            ),
        }

    mean_val = sum(valid_scores) / float(valid_n)
    median_val = statistics.median(valid_scores)
    std_val = statistics.stdev(valid_scores) if valid_n > 1 else 0.0

    return {
        "metric_name": metric_name,
        "metric_engine": engines_seen[0] if len(engines_seen) == 1 else (engines_seen or None),
        "mean": round(mean_val, 4),
        "median": round(float(median_val), 4),
        "std": round(float(std_val), 4),
        "min": round(min(valid_scores), 4),
        "max": round(max(valid_scores), 4),
        "total_count": total_count,
        "valid_sample_count": valid_n,
        "error_count": error_count,
        "not_applicable_count": not_applicable_count,
        "not_evaluated_count": not_evaluated_count,
        "completion_rate": round(completion_rate, 4) if completion_rate is not None else 1.0,
        "status": MetricStatus.SUCCESS.value,
    }
