"""One RAG-to-web fallback shared by deterministic and native agent tool execution."""

import json
import time

from app.citations.web_sources import normalize_web_payload
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult


def parse_tool_result(result):
    text = "\n".join(item["text"] for item in result.content
                     if isinstance(item, dict) and isinstance(item.get("text"), str))
    try:
        return text, json.loads(text)
    except (TypeError, ValueError):
        return text, None


async def maybe_fallback_to_web(tool_name, arguments, result, trace, *, stop_event=None):
    """A search result is insufficient evidence, not permission to invent an answer."""
    if tool_registry.resolve_name(tool_name) != "knowledge.search" or result.isError:
        return tool_name, arguments, result
    _, payload = parse_tool_result(result)
    if not isinstance(payload, dict):
        return tool_name, arguments, result
    insufficient = (
        payload.get("status") in {"no_results", "below_threshold", "retrieval_error"}
        or payload.get("has_sufficient_evidence") is False
        or (payload.get("status") == "success" and not (payload.get("documents") or payload.get("evidence")))
    )
    if not insufficient or (stop_event and stop_event.is_set()):
        return tool_name, arguments, result
    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip():
        return tool_name, arguments, result
    web_args = {"query": query, "max_results": 5}
    started = time.monotonic()
    # The registry retains RBAC, timeouts and existing web-search policy enforcement.
    try:
        web_result = await tool_registry.execute("web.search", web_args, timeout=25.0)
    except Exception:
        web_result = MCPToolResult.error("Tìm kiếm web dự phòng không khả dụng; chưa có nguồn URL để kiểm chứng.")
    text, web_payload = parse_tool_result(web_result)
    if not web_result.isError:
        web_payload = normalize_web_payload(web_payload)
        if not isinstance(web_payload, dict):
            web_payload = {"status": "no_results", "results": [], "message": "Kết quả web không có URL nguồn để kiểm chứng."}
        web_payload = {**web_payload, "fallback_from": "knowledge.search", "source_type": "web_search"}
        web_result = MCPToolResult.json_result(web_payload)
        text, _ = parse_tool_result(web_result)
    duration_ms = int((time.monotonic() - started) * 1000)
    trace.append({
        "tool": "web.search", "args": web_args, "arguments": web_args,
        "duration_ms": duration_ms, "duration": duration_ms / 1000,
        "status": "error" if web_result.isError else "success",
        "source": "knowledge_web_fallback", "fallback_from": tool_name,
        "fallback_reason": payload.get("status") or "insufficient_evidence",
        "result_preview": text[:4000], "response": web_payload or text,
        "output_data": web_payload or text,
        "provenance": getattr(web_result, 'provenance', None),
    })
    return "web.search", web_args, web_result
