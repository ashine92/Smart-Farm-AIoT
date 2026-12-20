"""RAG fallback and actual search-result URL provenance, without external network calls."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.knowledge_fallback import maybe_fallback_to_web, parse_tool_result
from app.agents.mcp_plugin import MCPBridgePlugin, build_native_mcp_plugin, current_native_tool_traces
from app.citations.manager import CentralizedCitationManager
from app.citations.web_sources import normalize_web_payload, valid_source_url
from app.mcp.core.types import MCPTool, MCPToolResult


def complete(coroutine):
    with pytest.raises(StopIteration) as finished:
        coroutine.send(None)
    return finished.value.value


WEB_URL = "https://www.fao.org/pineapple/planting?lang=en"
WEB_PAYLOAD = {"status": "success", "results": [{
    "title": "Pineapple planting", "url": WEB_URL,
    "snippet": "Select healthy pineapple shoots of uniform size before planting.",
}]}


@pytest.mark.parametrize("payload", [
    {"status": "no_results"}, {"status": "below_threshold"},
    {"status": "retrieval_error"}, {"has_sufficient_evidence": False},
    {"status": "success", "documents": [], "evidence": []},
])
def test_insufficient_rag_calls_web_once_and_preserves_real_url(payload):
    trace = [{"tool": "knowledge.search", "output_data": payload}]
    with patch("app.agents.knowledge_fallback.tool_registry.execute", new_callable=AsyncMock,
               return_value=MCPToolResult.json_result(WEB_PAYLOAD)) as execute:
        tool, args, result = complete(maybe_fallback_to_web(
            "knowledge.search", {"query": "shoot selection", "doc_ids": ["private-doc"]},
            MCPToolResult.json_result(payload), trace,
        ))
    execute.assert_awaited_once_with("web.search", {"query": "shoot selection", "max_results": 5}, timeout=25.0)
    assert tool == "web.search"
    assert parse_tool_result(result)[1]["results"][0]["url"] == WEB_URL
    assert [t["tool"] for t in trace] == ["knowledge.search", "web.search"]
    assert trace[-1]["fallback_from"] == "knowledge.search"


@pytest.mark.parametrize("tool,payload,is_error", [
    ("knowledge.search", {"status": "success", "documents": [{"content": "Verified cultivation evidence"}]}, False),
    ("knowledge.search", {"status": "error", "message": "Permission denied"}, True),
    ("database.query_sensors", {"status": "no_results"}, False),
])
def test_sufficient_evidence_and_permission_failures_do_not_fallback(tool, payload, is_error):
    result = MCPToolResult(content=[{"type": "text", "text": json.dumps(payload)}], isError=is_error)
    with patch("app.agents.knowledge_fallback.tool_registry.execute", new_callable=AsyncMock) as execute:
        effective_tool, _, effective_result = complete(maybe_fallback_to_web(tool, {"query": "q"}, result, []))
    execute.assert_not_awaited()
    assert effective_tool == tool
    assert effective_result is result


def test_cancellation_prevents_web_call():
    with patch("app.agents.knowledge_fallback.tool_registry.execute", new_callable=AsyncMock) as execute:
        complete(maybe_fallback_to_web("knowledge.search", {"query": "q"},
                 MCPToolResult.json_result({"status": "no_results"}), [], stop_event=SimpleNamespace(is_set=lambda: True)))
    execute.assert_not_awaited()


def test_web_timeout_returns_failure_without_inventing_sources():
    trace = []
    with patch("app.agents.knowledge_fallback.tool_registry.execute", new_callable=AsyncMock, side_effect=TimeoutError):
        tool, _, result = complete(maybe_fallback_to_web("knowledge.search", {"query": "q"},
                                  MCPToolResult.json_result({"status": "no_results"}), trace))
    assert tool == "web.search"
    assert result.isError
    assert trace[-1]["status"] == "error"
    assert CentralizedCitationManager.collect_evidence_from_trace(trace) == []


@pytest.mark.parametrize("payload", [
    {"status": "blocked_by_safety_policy", "message": "Blocked"},
    {"status": "no_results", "results": []},
    {"status": "success", "results": [{"title": "No URL", "snippet": "Unsupported claim"}]},
])
def test_unavailable_or_unsourced_web_results_never_become_evidence(payload):
    trace = []
    with patch("app.agents.knowledge_fallback.tool_registry.execute", new_callable=AsyncMock,
               return_value=MCPToolResult.json_result(payload)):
        _, _, result = complete(maybe_fallback_to_web("knowledge.search", {"query": "q"},
                               MCPToolResult.json_result({"status": "below_threshold"}), trace))
    assert parse_tool_result(result)[1]["status"] != "success"
    assert CentralizedCitationManager.collect_evidence_from_trace(trace) == []


@pytest.mark.parametrize("url", ["", "https://", "javascript:alert(1)", "https://user:pass@example.com/doc", "https://example.com/bad path"])
def test_invalid_source_urls_are_rejected(url):
    assert not valid_source_url(url)


def test_web_links_come_from_used_tool_evidence_and_fake_links_are_removed():
    trace = [{"tool": "web.search", "output_data": WEB_PAYLOAD}]
    candidates = CentralizedCitationManager.collect_evidence_from_trace(trace)
    assert WEB_URL in CentralizedCitationManager.format_evidence_for_llm(candidates)
    answer = "Select healthy pineapple shoots of uniform size before planting [1]. See [fake](https://invented.example/bogus)."
    checked = CentralizedCitationManager.validate_and_map_citations(answer, candidates)
    assert len(checked.citations) == 1
    assert checked.citations[0].url == WEB_URL
    assert f"](<{WEB_URL}>)" in checked.sanitized_response
    assert "invented.example" not in checked.sanitized_response


@pytest.mark.parametrize("native", [False, True])
def test_native_and_generic_bridges_run_same_fallback_and_trace(native):
    trace = []
    token = current_native_tool_traces.set(trace)
    try:
        with patch("app.agents.mcp_plugin.tool_registry.execute", new_callable=AsyncMock, side_effect=[
            MCPToolResult.json_result({"status": "below_threshold", "has_sufficient_evidence": False}),
            MCPToolResult.json_result(WEB_PAYLOAD),
        ]) as execute:
            if native:
                plugin = build_native_mcp_plugin(active_tools=[MCPTool(name="knowledge.search", description="Evidence")])
                output = complete(plugin.functions["knowledge_search"].method(query="shoot selection"))
            else:
                output = complete(MCPBridgePlugin(allowed_tools=["knowledge.search"]).call_mcp_tool(
                    "knowledge.search", '{"query":"shoot selection"}',
                ))
        assert execute.await_count == 2
        assert json.loads(output)["results"][0]["url"] == WEB_URL
        assert [t["tool"] for t in trace] == ["knowledge.search", "web.search"]
    finally:
        current_native_tool_traces.reset(token)


@pytest.mark.asyncio
async def test_web_tool_preserves_provider_url_and_does_not_trust_domain_in_path():
    from app.mcp.tools.web_search import search_web

    provider = [{"href": WEB_URL, "title": "Pineapple planting", "body": "Healthy pineapple shoots."},
                {"href": "https://untrusted.example/fao.org/article", "title": "Other", "body": "Another snippet."},
                {"href": "https://", "title": "Invalid", "body": "No usable source."}]
    # The provider runs in an executor via _search_provider; patch that seam so no real network is used.
    with patch("app.mcp.tools.web_search._search_provider", return_value=provider):
        payload = parse_tool_result(await search_web("pineapple planting"))[1]
    assert payload["results"][0]["url"] == WEB_URL
    assert payload["results"][0]["is_trusted_source"] is True
    assert payload["results"][1]["is_trusted_source"] is False
    assert payload["count"] == 2


def test_qwen_execution_actually_reaches_web_fallback():
    from app.agents.farm_agent import FarmAgent
    from app.agents.intent_router import IntentRouter

    query = "How should pineapple shoots be selected before planting?"
    route = IntentRouter.route(query)
    decision = SimpleNamespace(selected_skill="farm-research", route_result=route,
                               auxiliary_skills=[], few_shot_reflection_prompt="")
    agent = FarmAgent.__new__(FarmAgent)
    agent.settings = SimpleNamespace(qwen_tool_search_mode="pre_routed")
    agent._choose_ollama_tool = AsyncMock(return_value={"action": "call_tool", "tool_name": "knowledge.search", "arguments": {"query": query}})
    stop = SimpleNamespace(is_set=lambda: False)
    with (
        patch("app.agents.skill_router.SkillRouter.route_query_with_experiences", new_callable=AsyncMock, return_value=decision),
        patch("app.agents.skill_loader.SkillLoader.load_skill", return_value=None),
        patch("app.agents.handlers.check_and_prompt_missing_tool_params", new_callable=AsyncMock, return_value=None),
        patch("app.agents.farm_agent.tool_registry.has_tool", return_value=True),
        patch("app.agents.farm_agent.tool_registry.get_tool", side_effect=lambda name: MCPTool(name=name, description="Test tool")),
        patch("app.agents.farm_agent.tool_registry.execute", new_callable=AsyncMock, side_effect=[
            MCPToolResult.json_result({"status": "below_threshold", "has_sufficient_evidence": False}),
            MCPToolResult.json_result(WEB_PAYLOAD),
        ]) as execute,
    ):
        stream = agent._ollama_deterministic_chat(query, "test-session", "user", "farm", None, [], stop)
        first = complete(stream.__anext__())
        assert "knowledge.search" in first
        fallback_notice = complete(stream.__anext__())
        assert "URL" in fallback_notice
        assert [c.args[0] for c in execute.await_args_list] == ["knowledge.search", "web.search"]
        complete(stream.aclose())
