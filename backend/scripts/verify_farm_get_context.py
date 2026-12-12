"""Real Qwen regression: two selected farms in one diagnostic conversation."""
import asyncio
import hashlib
import json
from pathlib import Path
import time
from uuid import uuid4

import httpx
from sqlalchemy import select
from scripts.benchmark_qwen_chat_latency import find_subject
from app.core.database import engine, get_session_context
from app.core.security import create_access_token
from app.models.farm import Farm


async def main():
    engine.echo = False
    uid, role, _, source = await find_subject()
    if role != "ADMIN":
        raise RuntimeError("Diagnostic requires an existing ADMIN subject; no scope escalation")
    async with get_session_context() as db:
        farms = list((await db.execute(select(Farm.id).order_by(Farm.created_at).limit(2))).scalars())
    if len(farms) < 2:
        raise RuntimeError("Two authorized farms required for context-change regression")
    report = {"query": "Xem thông tin chi tiết trang trại đang chọn.", "subject_role": role,
              "subject_resolution": source, "scope": "real Qwen + HTTP/SSE via Nginx + registry/handler/DB",
              "runs": []}
    target = Path("reports/farm_get_context_real.json")
    headers = {"Authorization": "Bearer " + create_access_token({"sub": str(uid), "role": role})}
    async with httpx.AsyncClient(base_url="http://nginx/api/v1", timeout=360) as client:
        deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            try:
                if (await client.get("/auth/google-config", timeout=2)).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            await asyncio.sleep(1)
        else:
            raise RuntimeError("Backend not ready")
        report["llm_status"] = (await client.get("/llm/status", headers=headers)).json()
        created = await client.post("/chat/sessions", headers=headers, json={"title": "[farm.get context regression]"})
        created.raise_for_status()
        sid = created.json()["data"]["id"]
        try:
            for index, fid in enumerate(farms):
                req_id = str(uuid4())
                trace, answer = [], []
                started = time.monotonic()
                count = 0
                async with client.stream("POST", "/chat/stream", headers=headers, json={
                    "session_id": sid, "request_id": req_id, "farm_id": str(fid), "content": report["query"],
                }) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        count += 1
                        encoded = line[5:].strip()
                        if encoded == "[DONE]":
                            continue
                        payload = json.loads(encoded)
                        content = payload.get("content", "")
                        if content.startswith("[AGENT_TRACE]"):
                            trace = json.loads(content[len("[AGENT_TRACE]"):-len("[/AGENT_TRACE]")])
                        elif content and not content.startswith("[AGENT_"):
                            answer.append(content)
                executions = [t for t in trace if t["phase"] == "execution"]
                text = "".join(answer)
                run = {"iteration": index+1, "request_id": req_id,
                       "http_ms": round((time.monotonic()-started)*1000, 3), "sse_events": count,
                       "qwen_calls": sum(t["phase"] == "model_request" for t in trace),
                       "registry_calls": sum(t["phase"] == "registry" and t.get("status") == "started" for t in trace),
                       "handler_calls": sum(t["phase"] == "handler" and t.get("status") == "started" for t in trace),
                       "executed_tools": [t["tool"] for t in executions],
                       "executed_selected_farm": len(executions) == 1 and executions[0].get("arguments", {}).get("farm_id") == str(fid),
                       "answer_contains_selected_farm": str(fid) in text,
                       "answer_contains_previous_farm": index > 0 and str(farms[index-1]) in text,
                       "selected_farm_sha256": hashlib.sha256(str(fid).encode()).hexdigest(),
                       "trace": [{k: v for k, v in t.items() if k in {
                           "phase", "event_id", "request_id", "tool_call_id", "tool", "action", "status", "reason",
                           "duration_ms", "total_decision_ms", "ttft_ms", "query_count", "stop_reason", "candidates"}}
                           for t in trace]}
                run["passed"] = (run["executed_tools"] == ["farm.get"] and run["executed_selected_farm"]
                    and run["registry_calls"] == run["handler_calls"] == 1 and run["answer_contains_selected_farm"]
                    and not run["answer_contains_previous_farm"]
                    and any(t["phase"] == "response" and t.get("stop_reason") == "ANSWER" for t in trace)
                    and not any("UNKNOWN_ARGUMENT" in t.get("reason", "") for t in trace))
                report["runs"].append(run)
                target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
                print(json.dumps({k: v for k, v in run.items() if k != "trace"}), flush=True)
        finally:
            report["diagnostic_session_cleaned"] = (await client.delete("/chat/sessions/"+sid, headers=headers)).status_code == 204
            target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    await engine.dispose()
    if len(report["runs"]) != 2 or not all(r["passed"] for r in report["runs"]):
        raise SystemExit("Context regression failed; inspect report")


if __name__ == "__main__":
    asyncio.run(main())
