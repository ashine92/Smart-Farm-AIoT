"""
AI Observability & OpenTelemetry Distributed Tracing Service.
Implements structured spans, real latency breakdowns, token estimation labeling, and telemetry persistence.
"""

import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# In-memory circular buffer for active observability traces
_observability_traces: List[Dict[str, Any]] = []
MAX_TRACE_HISTORY = 200


class TraceSpan:
    """Represents a single OpenTelemetry-compatible span."""

    def __init__(self, name: str, parent_span_id: Optional[str] = None):
        self.span_id = str(uuid.uuid4())[:8]
        self.name = name
        self.parent_span_id = parent_span_id
        self.start_time = time.perf_counter()
        self.end_time: Optional[float] = None
        self.duration_ms: float = 0.0
        self.attributes: Dict[str, Any] = {}
        self.status: str = "RUNNING"

    def set_attribute(self, key: str, value: Any) -> "TraceSpan":
        self.attributes[key] = value
        return self

    def finish(self, status: str = "OK") -> "TraceSpan":
        self.end_time = time.perf_counter()
        self.duration_ms = round((self.end_time - self.start_time) * 1000, 2)
        self.status = status
        return self

    def to_dict(self) -> Dict[str, Any]:
        return {
            "span_id": self.span_id,
            "name": self.name,
            "parent_span_id": self.parent_span_id,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "attributes": self.attributes,
        }


class AIRequestTrace:
    """Root trace for an AI Agent transaction (chat.request)."""

    def __init__(
        self,
        request_id: str,
        conversation_id: str,
        user_id: Optional[str] = None,
        farm_id: Optional[str] = None,
        model: str = "qwen2.5:1.5b",
        provider: str = "ollama",
    ):
        self.trace_id = str(uuid.uuid4())
        self.request_id = request_id
        self.conversation_id = conversation_id
        self.user_id = user_id
        self.farm_id = farm_id
        self.model = model
        self.provider = provider
        self.created_at = datetime.now(timezone.utc).isoformat()
        self.spans: List[TraceSpan] = []
        self.t0 = time.perf_counter()
        self.total_duration_ms: float = 0.0

        # Token metrics
        self.prompt_tokens: int = 0
        self.completion_tokens: int = 0
        self.total_tokens: int = 0
        self.token_provenance: str = "MEASURED"  # "MEASURED" or "ESTIMATED"

        # Latency metrics
        self.ttft_ms: Optional[float] = None
        self.tool_search_latency_ms: float = 0.0
        self.tool_execution_latency_ms: float = 0.0
        self.llm_latency_ms: float = 0.0

        # Execution flags
        self.tools_invoked: List[str] = []
        self.guardrail_violations: List[str] = []
        self.fallback_triggered: bool = False

    def start_span(self, name: str, parent_span_id: Optional[str] = None) -> TraceSpan:
        span = TraceSpan(name=name, parent_span_id=parent_span_id)
        self.spans.append(span)
        return span

    def finish(self, status: str = "COMPLETED") -> Dict[str, Any]:
        self.total_duration_ms = round((time.perf_counter() - self.t0) * 1000, 2)
        trace_data = self.to_dict()
        trace_data["status"] = status

        # Append to circular buffer
        global _observability_traces
        _observability_traces.append(trace_data)
        if len(_observability_traces) > MAX_TRACE_HISTORY:
            _observability_traces = _observability_traces[-MAX_TRACE_HISTORY:]

        return trace_data

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "request_id": self.request_id,
            "conversation_id": self.conversation_id,
            "user_id": self.user_id,
            "farm_id": self.farm_id,
            "model": self.model,
            "provider": self.provider,
            "created_at": self.created_at,
            "total_duration_ms": self.total_duration_ms,
            "ttft_ms": self.ttft_ms,
            "tokens": {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
                "provenance": self.token_provenance,
            },
            "latency_breakdown": {
                "tool_search_ms": self.tool_search_latency_ms,
                "tool_execution_ms": self.tool_execution_latency_ms,
                "llm_inference_ms": self.llm_latency_ms,
                "total_ms": self.total_duration_ms,
            },
            "tools_invoked": self.tools_invoked,
            "guardrail_violations": self.guardrail_violations,
            "fallback_triggered": self.fallback_triggered,
            "spans": [s.to_dict() for s in self.spans],
        }


def get_all_traces() -> List[Dict[str, Any]]:
    return list(_observability_traces)


def get_observability_stats() -> Dict[str, Any]:
    """Computes aggregated observability metrics over recent traces."""
    traces = list(_observability_traces)
    total_reqs = len(traces)
    if total_reqs == 0:
        return {
            "total_requests": 0,
            "average_latency_ms": 0.0,
            "p50_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "fallback_rate_pct": 0.0,
            "guardrail_violation_count": 0,
            "tool_call_count": 0,
            "total_tokens_billed": 0,
            "models_breakdown": {},
        }

    durations = sorted([t.get("total_duration_ms", 0.0) for t in traces])
    fallbacks = sum(1 for t in traces if t.get("fallback_triggered"))
    violations = sum(len(t.get("guardrail_violations", [])) for t in traces)
    tool_calls = sum(len(t.get("tools_invoked", [])) for t in traces)
    tokens = sum(t.get("tokens", {}).get("total_tokens", 0) for t in traces)

    models_count: Dict[str, int] = {}
    for t in traces:
        m = t.get("model", "unknown")
        models_count[m] = models_count.get(m, 0) + 1

    p50_idx = int(0.50 * total_reqs)
    p95_idx = min(int(0.95 * total_reqs), total_reqs - 1)

    return {
        "total_requests": total_reqs,
        "average_latency_ms": round(sum(durations) / total_reqs, 2),
        "p50_latency_ms": round(durations[p50_idx], 2),
        "p95_latency_ms": round(durations[p95_idx], 2),
        "fallback_rate_pct": round((fallbacks / total_reqs) * 100.0, 1),
        "guardrail_violation_count": violations,
        "tool_call_count": tool_calls,
        "total_tokens_billed": tokens,
        "models_breakdown": models_count,
    }

