"""Export only phase identities/timing from recent persisted farm.list turns."""
import asyncio
import json
from pathlib import Path

from sqlalchemy import select
from app.core.database import engine, get_session_context
from app.models.chat_history import ChatMessage


async def main():
    engine.echo = False
    async with get_session_context() as db:
        rows = (await db.execute(select(ChatMessage.trace_data, ChatMessage.metrics)
                                .where(ChatMessage.role == "assistant")
                                .order_by(ChatMessage.created_at.desc()).limit(100))).all()
    allowed = {"phase", "event_id", "request_id", "tool_call_id", "step", "tool",
               "action", "status", "latency_ms", "duration_ms", "catalog_latency_ms",
               "search_latency_ms", "stop_reason", "reason"}
    traces = [{"metrics": {k: v for k, v in (metrics or {}).items()
                            if k in {"total_duration_seconds", "llm_calls", "tool_count", "stop_reason"}},
               "trace": [{k: v for k, v in t.items() if k in allowed} for t in trace]}
              for trace, metrics in rows if isinstance(trace, list)
              and any(t.get("tool") == "farm.list" for t in trace)]
    target = Path("reports/farm_trace_history_redacted.json")
    target.write_text(json.dumps(traces, ensure_ascii=False, indent=2), encoding="utf-8")
    for entry in traces[:12]:
        print(json.dumps(entry, ensure_ascii=False), flush=True)
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
