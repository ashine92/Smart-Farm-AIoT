"""Three real authenticated chat/SSE turns; redact records, credentials and identity.

Uses the owner of the historical exact query, a fresh session per turn and the
full runtime catalog. No mocked model/tools and no hardware/control requests.
"""
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from uuid import uuid4

import httpx
from scripts.benchmark_qwen_chat_latency import find_subject, QUERY
from app.core.database import engine
from app.core.security import create_access_token

FIELDS = {"event_id", "request_id", "turn_id", "tool_call_id", "execution_id", "phase",
          "phase_label", "phase_category", "step", "status", "tool", "tool_name", "action",
          "duration_ms", "latency_ms", "total_decision_ms", "ttft_ms", "offset_ms",
          "started_offset_ms", "turn_duration_ms", "model_call_id", "query_count", "query_index",
          "operation", "search_latency_ms", "catalog_latency_ms", "retrieval_method",
          "semantic_fallback_reason", "candidates", "completed", "stop_reason", "reason",
          "record_count", "evidence_id", "coverage", "transport"}


def redact(item):
    result = {key: value for key, value in item.items() if key in FIELDS}
    if isinstance(item.get("arguments"), dict):
        result["arguments"] = {k: v for k, v in item["arguments"].items() if k in {"limit", "offset"}}
    return result


async def main():
    engine.echo = False
    uid, role, farm_id, source = await find_subject()
    report = {"query": QUERY, "date": datetime.now(timezone.utc).isoformat(),
              "scope": "real Qwen2.5:1.5b + authenticated HTTP via Nginx + real registry/handler/PostgreSQL",
              "subject_role": role, "subject_resolution": source, "runs": []}
    target = Path("reports/farm_chat_real_3_runs.json")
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
            raise RuntimeError("Backend not ready within startup verification budget")
        for index in range(1, 4):
            sid = (await client.post("/chat/sessions", headers=headers,
                                    json={"title": "[Trace verification] " + str(index)})).json()["data"]["id"]
            request_id = str(uuid4())
            run = {"iteration": index, "request_id": request_id, "events": [], "trace": []}
            started = time.monotonic()
            answer = []
            body = {"session_id": sid, "request_id": request_id, "content": QUERY}
            if farm_id:
                body["farm_id"] = str(farm_id)
            try:
                async with client.stream("POST", "/chat/stream", headers=headers, json=body) as response:
                    response.raise_for_status()
                    current_id = None
                    async for line in response.aiter_lines():
                        if line.startswith("id:"):
                            current_id = line[3:].strip()
                        if not line.startswith("data:"):
                            continue
                        encoded = line[5:].strip()
                        event = {"sse_id": current_id, "received_ms": round((time.monotonic()-started)*1000, 3)}
                        if encoded == "[DONE]":
                            event["done"] = True
                        else:
                            payload = json.loads(encoded)
                            event["phase"] = payload.get("phase")
                            event["event_id"] = payload.get("event_id")
                            event["request_id"] = payload.get("request_id")
                            for key in ("trace_event", "tool_event"):
                                if isinstance(payload.get(key), dict):
                                    event[key] = redact(payload[key])
                            content = payload.get("content", "")
                            if content.startswith("[AGENT_TRACE]"):
                                trace = json.loads(content[len("[AGENT_TRACE]"):-len("[/AGENT_TRACE]")])
                                run["trace"] = [redact(t) for t in trace]
                                event["snapshot"] = run["trace"]
                            elif content and not content.startswith("[AGENT_"):
                                answer.append(content)
                            if payload.get("error"):
                                run["error"] = "SSE_ERROR"
                        run["events"].append(event)
                run["http_total_ms"] = round((time.monotonic()-started)*1000, 3)
                trace = run["trace"]
                run["counts"] = {"qwen_requests": sum(t["phase"] == "model_request" for t in trace),
                    "registry_execute": sum(t["phase"] == "registry" and t.get("status") == "started" for t in trace),
                    "farm_list_handler": sum(t["phase"] == "handler" and t.get("tool") == "farm.list" and t.get("status") == "started" for t in trace),
                    "handler_sql": sum(t["phase"] == "database" for t in trace),
                    "sse_events": len(run["events"])}
                run["answer_sha256"] = hashlib.sha256("".join(answer).encode()).hexdigest()
                run["answer_farm_count"] = "".join(answer).count("ID:")
                run["passed"] = (run["counts"]["qwen_requests"] == 1
                    and run["counts"]["registry_execute"] == run["counts"]["farm_list_handler"] == 1
                    and run["counts"]["handler_sql"] > 0 and 0 < run["answer_farm_count"] <= 10
                    and any(t["phase"] == "response" and t.get("stop_reason") == "ANSWER" for t in trace)
                    and bool(run["events"][-1].get("done")))
            finally:
                cleanup = await client.delete("/chat/sessions/"+sid, headers=headers)
                run["diagnostic_session_cleaned"] = cleanup.status_code == 204
                report["runs"].append(run)
                target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({k: v for k, v in run.items() if k not in {"events", "trace", "answer_sha256"}}), flush=True)
    await engine.dispose()
    if not all(r.get("passed") for r in report["runs"]):
        raise SystemExit("Trace verification incomplete; inspect the report")


if __name__ == "__main__":
    asyncio.run(main())
