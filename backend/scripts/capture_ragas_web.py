"""Export only this run's Web-created sessions from the real database.

No Agent call here. SSE/model and final messages remain original evidence.
"""
import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

ROOT = Path("reports/ragas-web-20261210")
START = datetime(2026, 12, 10, 17, 13, tzinfo=timezone.utc)
SENSITIVE = {"password", "api_key", "access_token", "refresh_token", "authorization", "image_data", "image_url", "action_id", "arguments_hash", "token", "confirmation_token"}


def redact(value):
    if isinstance(value, dict):
        return {k: ("REDACTED" if k.lower() in SENSITIVE else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    return value


async def main():
    from app.core.database import get_session_context
    from app.models.chat_history import ChatMessage, ChatSession
    from app.models.user import User
    from app.models.mcp_tool import ToolExecution
    from app.core.evaluation_budget import BudgetLedger
    from app.core.config import get_settings
    source = json.loads((ROOT / "input-sheets.json").read_text(encoding="utf-8"))
    lookup = {r[4]: str(r[1]).zfill(3) for r in source["100 ca kiem thu"][6:]}
    refs = json.loads((ROOT / "pilot-references-v1.json").read_text(encoding="utf-8"))
    annotations = json.loads((ROOT / "run-annotations.json").read_text(encoding="utf-8")) if (ROOT / "run-annotations.json").exists() else {}
    model_events = json.loads((ROOT / "qwen-model-events.json").read_text(encoding="utf-8")) if (ROOT / "qwen-model-events.json").exists() else {}
    async with get_session_context() as db:
        rows = (await db.execute(select(ChatMessage, ChatSession.user_id).join(ChatSession, ChatSession.id == ChatMessage.session_id).where(ChatMessage.created_at >= START).order_by(ChatMessage.created_at, ChatMessage.id))).all()
        users = {u.id: u for u in (await db.execute(select(User))).scalars().all()}
        executions = (await db.execute(select(ToolExecution).where(ToolExecution.created_at >= START).order_by(ToolExecution.started_at))).scalars().all()
    grouped = {}
    for msg, user_id in rows:
        grouped.setdefault(str(msg.session_id), []).append((msg, user_id))
    records = []
    for sid, entries in grouped.items():
        first = next((m for m, _ in entries if m.role == "user"), None)
        if first is None or first.content not in lookup:
            continue
        cid = lookup[first.content]
        next_user = next((m for m, _ in entries if m.role == "user" and m.id != first.id), None)
        if next_user:
            entries = [(m, u) for m, u in entries if m.created_at < next_user.created_at]
        assistant = next((m for m, _ in reversed(entries) if m.role == "assistant"), None)
        actor = users[entries[0][1]]
        meta = assistant.metrics or {} if assistant else {}
        annotation = annotations.get(sid, {})
        provider = meta.get("provider", annotation.get("provider", "UNKNOWN"))
        run_id = f"WEB-{cid}-{provider}-{sid[:8]}"
        raw = [{"id": str(m.id), "role": m.role, "content": m.content, "trace_data": redact(m.trace_data), "tool_calls": redact(m.tool_calls), "metrics": redact(m.metrics), "created_at": str(m.created_at)} for m, _ in entries]
        artifact = ROOT / f"{run_id}.json"
        if artifact.exists():
            previous = json.loads(artifact.read_text(encoding="utf-8"))
            if previous != raw:
                artifact = ROOT / f"{run_id}-capture-{datetime.now(timezone.utc).strftime('%H%M%S')}.json"
        artifact.write_text(json.dumps(raw, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
        # Keep chronology anchored to the captured tool execution trace.
        # Only actual executions are tool calls, never SQL/model/timing spans.
        messages = [{"role": "user", "content": first.content}]
        trace = assistant.trace_data if assistant and isinstance(assistant.trace_data, list) else []
        if not trace and annotation.get("request_id"):
            trace = model_events.get(annotation["request_id"], [])
        # The registry audit is authoritative when the stream failed before the
        # assistant row was saved. It counts actual tools, not internal spans.
        audited = [t for t in executions if str(t.conversation_id) == sid and (next_user is None or t.created_at < next_user.created_at)]
        executed_calls = [{"tool": t.tool_name, "args": redact(t.input_data or {}), "status": t.status,
                      "execution_id": t.execution_id, "duration_ms": t.duration_ms,
                      "output_data": redact(t.output_data), "error_code": t.error_code} for t in audited]
        tool_calls = []
        for step in trace:
            if not isinstance(step, dict) or not step.get("tool") or not (step.get("phase") == "decision" and step.get("action") == "call_tool"):
                continue
            call = {"name": step["tool"], "args": redact(step.get("proposed_arguments", step.get("args", step.get("arguments", {}))))}
            tool_calls.append(call)
            messages.append({"role": "assistant", "content": "", "tool_calls": [call]})
            # Validation/registry evidence stays in the original trace artifact.
            # Never fabricate a successful ToolMessage from a model proposal.
        if assistant:
            messages.append({"role": "assistant", "content": assistant.content})
        ref = refs.get(cid, {})
        records.append({"case_id": cid, "run_id": run_id, "session_id": sid, "provider": provider,
            "user": actor.username, "role": str(actor.role), "farm_id": str(actor.farm_id),
            "query": first.content, "response": assistant.content if assistant else None,
            "messages": messages, "tool_calls": tool_calls, "executed_tool_calls": executed_calls, "reference_tool_calls": ref.get("tools"),
            "reference_goal": ref.get("goal"), "reference_answer": ref.get("goal"),
            "reference_topics": ["canh tác", "bệnh cây", "IoT", "VietGAP", "báo cáo nông trại", "quản lý farm"],
            "reference_source": ref.get("source"), "fixture": ref.get("fixture"), "rag_applicable": False,
            "reference_hash": hashlib.sha256((ROOT / "pilot-references-v1.json").read_bytes()).hexdigest(),
            "terminal": "CAPTURED" if assistant else "RUNNING_OR_MISSING_TERMINAL",
            "observability": redact(meta), "artifact": str(artifact), "started_at": str(first.created_at)})
    (ROOT / "web-captures.json").write_text(json.dumps(records, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (ROOT / "ledger-snapshot.json").write_text(json.dumps(BudgetLedger(get_settings().ragas_ledger_path).snapshot(), indent=2), encoding="utf-8")
    print(json.dumps([{"case": r["case_id"], "provider": r["provider"], "terminal": r["terminal"], "session": r["session_id"], "tools": len(r["tool_calls"])} for r in records]))


if __name__ == "__main__":
    asyncio.run(main())
