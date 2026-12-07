"""Unmatched questions reach Qwen, whose tool choices stay within authorized candidates."""

from contextlib import asynccontextmanager
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest

from app.agents.farm_agent import FarmAgent
from app.agents.intent_router import IntentRouter, is_conversational_greeting, is_explicit_out_of_domain_query
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema


def complete_without_io(coroutine):
    """All awaits in these unit tests are immediate mocks; no server/event loop is needed."""
    with pytest.raises(StopIteration) as completed:
        coroutine.send(None)
    return completed.value.value


@pytest.mark.parametrize("query", [
    "Chọn chồi thế nào để cây lên đều?", "Shoot grading", "Growing evenly?",
])
def test_unmatched_questions_reach_qwen(query):
    agent = FarmAgent.__new__(FarmAgent)
    route = IntentRouter.route(query)
    assert route.confidence == "low"
    expected = {"action": "call_tool", "tool_name": "knowledge.search", "arguments": {"query": query}}
    agent._resolve_deterministic_tool_decision = MagicMock(return_value=None)
    agent._qwen_model_guided_tool_selection = AsyncMock(return_value=expected)
    stop = MagicMock(is_set=MagicMock(return_value=False))
    decision = complete_without_io(agent._choose_ollama_tool(route, query, "farm", None, stop))
    assert decision == expected
    agent._qwen_model_guided_tool_selection.assert_awaited_once()


@pytest.mark.parametrize("query", ["Xin chào", "Hi", "Cảm ơn", "Thank you"])
def test_explicit_small_talk_skips_model_selection(query):
    agent = FarmAgent.__new__(FarmAgent)
    agent._qwen_model_guided_tool_selection = AsyncMock()
    stop = MagicMock(is_set=MagicMock(return_value=False))
    decision = complete_without_io(agent._choose_ollama_tool(IntentRouter.route(query), query, "farm", None, stop))
    assert decision["action"] == "direct_answer"
    agent._qwen_model_guided_tool_selection.assert_not_awaited()


def test_known_route_keeps_deterministic_tool():
    agent = FarmAgent.__new__(FarmAgent)
    expected = {"action": "call_tool", "tool_name": "database.query_sensors", "arguments": {}}
    agent._resolve_deterministic_tool_decision = MagicMock(return_value=expected)
    agent._qwen_model_guided_tool_selection = AsyncMock()
    stop = MagicMock(is_set=MagicMock(return_value=False))
    decision = complete_without_io(agent._choose_ollama_tool(
        IntentRouter.route("Độ ẩm đất hiện tại"), "Độ ẩm đất hiện tại", "farm", None, stop,
    ))
    assert decision == expected
    agent._qwen_model_guided_tool_selection.assert_not_awaited()


def test_selection_failure_requests_clarification():
    agent = FarmAgent.__new__(FarmAgent)
    agent._resolve_deterministic_tool_decision = MagicMock(return_value=None)
    agent._qwen_model_guided_tool_selection = AsyncMock(side_effect=TimeoutError)
    stop = MagicMock(is_set=MagicMock(return_value=False))
    decision = complete_without_io(agent._choose_ollama_tool(
        IntentRouter.route("Shoot grading"), "Shoot grading", "farm", None, stop,
    ))
    assert decision["action"] == "clarify"


@asynccontextmanager
async def immediate_timeout(_seconds):
    yield


@pytest.fixture
def selection_environment():
    agent = FarmAgent.__new__(FarmAgent)
    agent.kernel = MagicMock()
    agent.settings = SimpleNamespace(qwen_tool_search_mode="pre_routed", ollama_num_ctx=8192, qwen_tool_selection_num_ctx=4096)
    knowledge = MCPTool(name="knowledge.search", description="Cultivation documents", required_permission="kb.view")
    sensor = MCPTool(name="database.query_sensors", description="Actual sensor readings")
    context = ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions={"kb.view"})
    token = current_tool_context.set(context)
    with (
        patch("app.mcp.search.tool_shortlist_builder.get_hybrid_shortlist", new_callable=AsyncMock, return_value=([sensor], {})),
        patch("app.agents.farm_agent.tool_registry.get_tool", return_value=knowledge),
        patch("app.agents.farm_agent.tool_registry.resolve_name", side_effect=lambda name: name),
        patch("app.agents.farm_agent.asyncio.timeout", immediate_timeout),
    ):
        yield agent
    current_tool_context.reset(token)


@pytest.mark.parametrize("model_json,expected_action,expected_tool", [
    ('{"action":"call_tool","tool_name":"knowledge.search","arguments":{}}', "call_tool", "knowledge.search"),
    ('{"action":"call_tool","tool_name":"database.query_sensors","arguments":{"device_id":"SENSOR_2"}}', "call_tool", "database.query_sensors"),
    ('{"action":"direct_answer"}', "direct_answer", None),
    ('{"action":"clarify"}', "clarify", None),
    ('{"action":"out_of_domain"}', "out_of_domain", None),
])
def test_model_can_choose_authorized_tool_or_conversation(selection_environment, model_json, expected_action, expected_tool):
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(content=model_json)))
    stop = MagicMock(is_set=MagicMock(return_value=False))
    result = complete_without_io(selection_environment._qwen_model_guided_tool_selection("Shoot grading", model, stop))
    assert result["action"] == expected_action
    assert result.get("tool_name") == expected_tool
    assert "knowledge.search" in result["shortlist_metadata"]["candidates"]
    if expected_tool == "knowledge.search":
        assert result["arguments"]["query"] == "Shoot grading"
    call = model.get_chat_message_content.call_args.kwargs
    assert set(call["settings"].format["oneOf"][0]["properties"]["tool_name"]["enum"]) == set(result["shortlist_metadata"]["candidates"])
    assert call["settings"].options["temperature"] == 0
    assert "knowledge.search" in str(call["chat_history"])
    assert '"name":"system.search_tools"' not in str(call["chat_history"])
    model.get_chat_message_content.assert_awaited_once()
    assert len(result["shortlist_metadata"]["candidates"]) <= 3


@pytest.mark.parametrize("model_json", [
    'not json', '[]', '{"action":"invent"}',
    '{"action":"call_tool","tool_name":"device.control","arguments":{}}',
    '{"action":"call_tool","tool_name":"knowledge.search","arguments":[]}',
    '{"action":"call_tool","tool_name":123,"arguments":{}}',
])
def test_invalid_or_out_of_shortlist_selection_is_rejected(selection_environment, model_json):
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(content=model_json)))
    stop = MagicMock(is_set=MagicMock(return_value=False))
    result = complete_without_io(selection_environment._qwen_model_guided_tool_selection("Shoot grading", model, stop))
    assert result is None


def test_knowledge_candidate_does_not_bypass_permissions(selection_environment):
    context = current_tool_context.get()
    context.permissions = set()
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(
        content='{"action":"call_tool","tool_name":"knowledge.search","arguments":{}}',
    )))
    stop = MagicMock(is_set=MagicMock(return_value=False))
    result = complete_without_io(selection_environment._qwen_model_guided_tool_selection("Shoot grading", model, stop))
    assert result is None


def test_default_mode_limits_shortlist_even_when_restoring_knowledge(selection_environment):
    del selection_environment.settings.qwen_tool_search_mode
    others = [MCPTool(name=f"other.{i}", description="Other tool") for i in range(3)]
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(
        content='{"action":"call_tool","tool_name":"knowledge.search","arguments":{}}',
    )))
    with patch("app.mcp.search.tool_shortlist_builder.get_hybrid_shortlist", new_callable=AsyncMock, return_value=(others, {})):
        result = complete_without_io(selection_environment._qwen_model_guided_tool_selection(
            "Shoot grading", model, SimpleNamespace(is_set=lambda: False),
        ))
    assert result["selection_mode"] == "backend_hybrid_shortlist"
    assert result["shortlist_metadata"]["candidates"] == ["other.0", "other.1", "knowledge.search"]
    model.get_chat_message_content.assert_awaited_once()


@pytest.mark.parametrize("query", ["Shoot grading", "Plant selection", "Growing evenly?"])
def test_short_factual_questions_are_not_greetings(query):
    assert not is_conversational_greeting(query)


@pytest.fixture
def discovery_environment():
    from app.mcp.tools.system_search_tool import register_system_search_tool
    from app.mcp.core.tool_registry import ToolRegistry

    registry = ToolRegistry()
    with patch("app.mcp.tools.system_search_tool.tool_registry", registry):
        register_system_search_tool()
    knowledge = MCPTool(name="knowledge.search", description="Cultivation evidence", required_permission="kb.view")
    tools = {"system.search_tools": registry.get_tool("system.search_tools"), "knowledge.search": knowledge}
    agent = FarmAgent.__new__(FarmAgent)
    agent.kernel = MagicMock()
    agent.settings = SimpleNamespace(qwen_tool_search_mode="model_initiated", ollama_num_ctx=8192, qwen_tool_selection_num_ctx=4096)
    token = current_tool_context.set(ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions={"kb.view"}))
    with (
        patch("app.agents.farm_agent.tool_registry.get_tool", side_effect=tools.get),
        patch("app.agents.farm_agent.tool_registry.resolve_name", side_effect=lambda name: name),
        patch("app.agents.farm_agent.tool_registry.execute", new_callable=AsyncMock) as execute,
        patch("app.agents.farm_agent.asyncio.timeout", immediate_timeout),
    ):
        yield agent, tools, execute
    current_tool_context.reset(token)


def test_qwen_discovers_once_then_selects_with_fresh_context(discovery_environment):
    agent, tools, execute = discovery_environment
    execute.return_value = MCPToolResult.json_result({"tools": [{"name": "knowledge.search"}]})
    model = SimpleNamespace(get_chat_message_content=AsyncMock(side_effect=[
        SimpleNamespace(content='{"action":"call_tool","tool_name":"system.search_tools","arguments":{"query":"planting material selection","top_k":999}}'),
        SimpleNamespace(content='{"action":"call_tool","tool_name":"knowledge.search","arguments":{}}'),
    ]))
    stop = MagicMock(is_set=MagicMock(return_value=False))
    result = complete_without_io(agent._qwen_model_guided_tool_selection("Shoot grading", model, stop))
    assert result["tool_name"] == "knowledge.search"
    assert result["selection_mode"] == "model_initiated_tool_search"
    execute.assert_awaited_once_with("system.search_tools", {"query": "planting material selection", "top_k": 3}, timeout=30.0)
    calls = model.get_chat_message_content.call_args_list
    assert len(calls) == 2
    first, second = [call.kwargs["chat_history"] for call in calls]
    assert len(first.messages) == len(second.messages) == 2
    assert '"name":"system.search_tools"' in str(first)
    assert '"name":"knowledge.search"' not in str(first)
    assert '"name":"system.search_tools"' not in str(second)
    assert '"name":"knowledge.search"' in str(second)
    assert "planting material selection" not in str(second)  # discovery response/history is not accumulated
    assert result["shortlist_metadata"]["context_budget"]["prompt_utf8_bytes"] <= 4096 - 512


@pytest.mark.parametrize("second_json", [
    '{"action":"call_tool","tool_name":"system.search_tools","arguments":{"query":"again"}}',
    '{"action":"call_tool","tool_name":"device.control","arguments":{}}',
])
def test_second_pass_cannot_repeat_discovery_or_choose_undiscovered_tool(discovery_environment, second_json):
    agent, tools, execute = discovery_environment
    execute.return_value = MCPToolResult.json_result({"tools": [{"name": "knowledge.search"}]})
    model = SimpleNamespace(get_chat_message_content=AsyncMock(side_effect=[
        SimpleNamespace(content='{"action":"call_tool","tool_name":"system.search_tools","arguments":{}}'),
        SimpleNamespace(content=second_json),
    ]))
    result = complete_without_io(agent._qwen_model_guided_tool_selection("Shoot grading", model, MagicMock(is_set=lambda: False)))
    assert result is None
    execute.assert_awaited_once()


@pytest.mark.parametrize("payload", [{"tools": []}, {"tools": [{"name": "unknown"}]}, {"tools": "bad"}])
def test_empty_or_malformed_discovery_stops_before_second_model_call(discovery_environment, payload):
    agent, tools, execute = discovery_environment
    execute.return_value = MCPToolResult.json_result(payload)
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(
        content='{"action":"call_tool","tool_name":"system.search_tools","arguments":{}}',
    )))
    assert complete_without_io(agent._qwen_model_guided_tool_selection("Shoot grading", model, MagicMock(is_set=lambda: False))) is None
    model.get_chat_message_content.assert_awaited_once()


def test_discovered_schemas_are_rechecked_for_permission(discovery_environment):
    agent, tools, execute = discovery_environment
    current_tool_context.get().permissions = set()
    execute.return_value = MCPToolResult.json_result({"tools": [{"name": "knowledge.search"}]})
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(
        content='{"action":"call_tool","tool_name":"system.search_tools","arguments":{}}',
    )))
    assert complete_without_io(agent._qwen_model_guided_tool_selection("Shoot grading", model, MagicMock(is_set=lambda: False))) is None
    model.get_chat_message_content.assert_awaited_once()


def test_schema_budget_omits_whole_large_tool_without_truncating_json():
    large = MCPTool(name="large.tool", description="Large schema", inputSchema=ToolInputSchema(
        properties={f"param_{i}": {"type": "string", "description": "x" * 1000} for i in range(30)},
    ))
    small = MCPTool(name="knowledge.search", description="Evidence")
    history, visible, budget = FarmAgent._build_qwen_selection_context("Shoot grading", [large, small], "Choose a tool", 2048)
    assert [t.name for t in visible] == ["knowledge.search"]
    assert budget["omitted_tools"] == 1
    assert budget["prompt_utf8_bytes"] <= 2048 - 512
    catalog = history.messages[0].content.split("DANH SÁCH TOOL:\n", 1)[1]
    assert json.loads(catalog)["name"] == "knowledge.search"


def test_compact_selection_preserves_constraints_and_registry_schema():
    tool = MCPTool(name="pump", description="Control the pump", inputSchema=ToolInputSchema(
        properties={"action": {"type": "string", "enum": ["on", "off"], "description": "x" * 1000}},
        required=["action"],
    ))
    history, visible, _ = FarmAgent._build_qwen_selection_context("turn off pump", [tool], "Choose", 2048, compact=True)
    schema = json.loads(history.messages[0].content.split("DANH SÁCH TOOL:\n", 1)[1])["input_schema"]
    assert schema["required"] == ["action"]
    assert schema["properties"]["action"] == {"type": "string", "enum": ["on", "off"]}
    assert visible == [tool]
    assert len(tool.inputSchema.properties["action"]["description"]) == 1000


def test_oversized_user_query_never_reaches_model(discovery_environment):
    agent, tools, execute = discovery_environment
    model = SimpleNamespace(get_chat_message_content=AsyncMock())
    result = complete_without_io(agent._qwen_model_guided_tool_selection("dứa " * 10000, model, MagicMock(is_set=lambda: False)))
    assert result is None
    model.get_chat_message_content.assert_not_awaited()
    execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_discovery_handler_enforces_permissions_and_excludes_itself():
    from app.mcp.tools.system_search_tool import search_tools_handler
    from app.mcp.search.search_service import ToolSearchService

    tools = [MCPTool(name=f"knowledge.tool_{i}", description="Cultivation advice") for i in range(8)]
    tools += [
        MCPTool(name="system.search_tools", description="Cultivation tool search", pin=True),
        MCPTool(name="restricted.tool", description="Cultivation advice", required_permission="admin.only", pin=True),
    ]
    token = current_tool_context.set(ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions={"kb.view"}))
    try:
        with (
            patch("app.mcp.tools.system_search_tool.tool_registry.list_tools", return_value=tools),
            patch("app.mcp.core.catalog.unified_tool_catalog._load_runtime_db_state", AsyncMock(return_value=([], set(), {}))),
            patch("app.mcp.tools.system_search_tool.tool_search_service", ToolSearchService()),
            patch("app.core.config.settings.tool_search_embedding_enabled", False),
        ):
            result = await search_tools_handler("cultivation", top_k=999)
        payload = json.loads(result.content[0]["text"])
        assert payload["count"] == 5
        assert all(t["name"].startswith("knowledge.") for t in payload["tools"])
    finally:
        current_tool_context.reset(token)


@pytest.mark.parametrize("query", ["vật lý là gì", "Vật lý là gì?", "What is physics?", "hóa học là gì"])
def test_general_subject_definition_gets_domain_response_without_tool_search(query):
    agent = FarmAgent.__new__(FarmAgent)
    agent._qwen_model_guided_tool_selection = AsyncMock()
    decision = complete_without_io(agent._choose_ollama_tool(
        IntentRouter.route(query), query, "farm", None, SimpleNamespace(is_set=lambda: False),
    ))
    assert decision["action"] == "out_of_domain"
    agent._qwen_model_guided_tool_selection.assert_not_awaited()
    response = agent._qwen_non_tool_response(decision)
    assert "nông nghiệp" in response
    assert "trạm đo" not in response
    assert "chưa xác định được công cụ" not in response


@pytest.mark.parametrize("query", [
    "Tính chất vật lý của đất trồng dứa là gì?", "Vật lý đất là gì?",
    "How does soil physics affect irrigation?", "Vật lý được ứng dụng thế nào trong nhà kính?",
])
def test_applied_agricultural_physics_is_not_rejected(query):
    assert not is_explicit_out_of_domain_query(query)


def test_model_classifies_other_out_of_domain_query_without_discovery(discovery_environment):
    agent, _, execute = discovery_environment
    model = SimpleNamespace(get_chat_message_content=AsyncMock(return_value=SimpleNamespace(
        content='{"action":"out_of_domain"}',
    )))
    result = complete_without_io(agent._qwen_model_guided_tool_selection(
        "Who won the movie award?", model, SimpleNamespace(is_set=lambda: False),
    ))
    assert result["action"] == "out_of_domain"
    execute.assert_not_awaited()


def test_unclear_question_and_technical_failure_have_distinct_messages():
    unclear = FarmAgent._qwen_non_tool_response({"action": "clarify"})
    failed = FarmAgent._qwen_non_tool_response({"action": "clarify", "reason": "selection_failed"})
    assert unclear != failed
    assert "trạm đo" not in unclear
    assert "thử lại" in failed


def test_timeout_falls_back_to_top_ranked_authorized_knowledge_tool():
    agent = FarmAgent.__new__(FarmAgent)
    agent.kernel = MagicMock()
    agent.settings = SimpleNamespace(
        qwen_tool_search_mode="pre_routed",
        ollama_num_ctx=8192,
        qwen_tool_selection_num_ctx=4096,
        qwen_tool_selection_timeout=30.0,
    )
    knowledge = MCPTool(name="knowledge.search", description="Cultivation documents", required_permission="kb.view")
    web = MCPTool(name="web.search", description="Web search")
    context = ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions={"kb.view"})
    token = current_tool_context.set(context)
    search_meta = {
        "semantic_scores": {"knowledge.search": 0.57},
        "top_scores": {"knowledge.search": 0.032},
    }
    model = SimpleNamespace(get_chat_message_content=AsyncMock(side_effect=TimeoutError))
    try:
        with (
            patch(
                "app.mcp.search.tool_shortlist_builder.get_hybrid_shortlist",
                new_callable=AsyncMock,
                return_value=([knowledge, web], search_meta),
            ),
            patch("app.agents.farm_agent.tool_registry.get_tool", return_value=knowledge),
            patch("app.agents.farm_agent.asyncio.timeout", immediate_timeout),
        ):
            result = complete_without_io(agent._qwen_model_guided_tool_selection(
                "Chọn chồi thế nào để cây lên đều?", model, SimpleNamespace(is_set=lambda: False),
            ))
    finally:
        current_tool_context.reset(token)

    assert result["action"] == "call_tool"
    assert result["tool_name"] == "knowledge.search"
    assert result["selection_mode"] == "hybrid_shortlist_timeout_fallback"
    assert result["arguments"] == {"query": "Chọn chồi thế nào để cây lên đều?"}
