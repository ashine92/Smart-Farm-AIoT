"""
Observability API Router (AI Traces, Latency, and Metrics).
"""

from fastapi import APIRouter, Query
from typing import Any, Dict, List, Optional

from app.core.observability import get_all_traces, get_observability_stats

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get("/stats")
async def get_stats() -> Dict[str, Any]:
    """Returns real-time aggregated metrics for AI operations."""
    return get_observability_stats()


@router.get("/traces")
async def get_traces(
    limit: int = Query(50, ge=1, le=200),
    model: Optional[str] = Query(None),
) -> List[Dict[str, Any]]:
    """Returns recent distributed traces with span breakdowns."""
    traces = get_all_traces()
    if model:
        traces = [t for t in traces if t.get("model") == model]
    return traces[-limit:]

