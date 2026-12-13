"""Cultivation requirements must use documents; observed readings must keep IoT tools."""

from unittest.mock import patch

import pytest

from app.agents.intent_router import (
    Intent, IntentRouter, Lane, is_agronomic_conditions_query, is_agronomic_knowledge_query,
)
from app.agents.skill_router import SkillRouter
from app.agents.mcp_plugin import MCPBridgePlugin, build_native_mcp_plugin
from app.agents.farm_agent import FarmAgent
from app.mcp.core.types import MCPTool


KNOWLEDGE_QUERIES = [
    "Đất trồng dứa cần độ pH bao nhiêu và độ dốc thế nào là phù hợp?",
    "Độ ẩm đất bao nhiêu là thích hợp cho dứa?",
    "Nhiệt độ lý tưởng để trồng dứa là bao nhiêu?",
    "pH đất trồng dứa nên ở mức nào?",
    "Độ dốc đất trồng dứa bao nhiêu là phù hợp?",
    "How should pineapple shoots be classified, weighed, and selected before planting?",
    "How should pineapple shoots be classified, weighed, and selected before planting?&#x20;",
    "What weight should pineapple suckers have before planting?",
    "Which pineapple slips and crowns should be selected for planting?",
    "What soil pH and slope are suitable for growing pineapple?",
    "What is the ideal soil moisture for pineapple cultivation?",
    "How should MD2 pineapple be fertilized?",
    "What are the symptoms of pineapple mealybug wilt disease?",
    "Explain CAM photosynthesis in pineapple.",
    "Trồng dứa có cần lên luống cao không, hay cứ cày bằng rồi cắm chồi xuống?",
    "How many days after planting should I check the field to prop up fallen plants and replace dead shoots?",
    "Mùa khô nắng hạn kéo dài thì bao nhiêu ngày phải tưới dứa một lần, tưới bao lâu thì vừa?",
    "Chu kỳ tưới và định mức tưới cho cây dứa vào mùa khô như thế nào?",
    "How often should pineapple be irrigated during dry season?",
]

FIELD_QUERIES = [
    "pH đất hiện tại trạm SENSOR_2 bao nhiêu?",
    "Độ ẩm đất hiện tại là bao nhiêu?",
    "Lịch sử nhiệt độ đất 24 giờ qua",
    "So sánh pH đất đo được ở SENSOR_2 với mức phù hợp cho dứa",
    "What is the current soil moisture for pineapple at SENSOR_2?",
    "Compare measured soil pH at SENSOR_2 with the ideal pH for pineapple.",
]


@pytest.mark.parametrize("query", KNOWLEDGE_QUERIES)
def test_cultivation_requirements_route_to_research(query):
    route = IntentRouter.route(query)
    assert route.intent == Intent.KNOWLEDGE_SEARCH
    assert route.lane == Lane.KNOWLEDGE
    assert route.confidence == "high"
    decision = SkillRouter.route_query(query, include_reflections=False)
    assert decision.selected_skill == "farm-research"


@pytest.mark.parametrize("query", KNOWLEDGE_QUERIES)
def test_ollama_resolves_knowledge_even_if_sensor_is_top_bm25_candidate(query):
    sensor = MCPTool(name="database.query_sensors", description="Actual readings", pin=True)
    with (
        patch("app.agents.farm_agent.tool_registry.has_tool", return_value=True),
        patch("app.mcp.search.tool_shortlist_builder.get_shortlist", return_value=([sensor], {})),
    ):
        decision = FarmAgent.__new__(FarmAgent)._resolve_deterministic_tool_decision(
            IntentRouter.route(query), query, "farm-test"
        )
    assert decision["tool_name"] == "knowledge.search"
    assert decision["arguments"] == {"query": query}


@pytest.mark.parametrize("query", FIELD_QUERIES)
def test_observations_and_mixed_queries_keep_sensor_access(query):
    assert not is_agronomic_conditions_query(query)
    assert not is_agronomic_knowledge_query(query)
    sensor = MCPTool(name="database.query_sensors", description="Actual sensor readings")
    knowledge = MCPTool(name="knowledge.search", description="Cultivation documents")
    plugin = build_native_mcp_plugin(active_tools=[sensor, knowledge], user_query=query)
    assert "database_query_sensors" in plugin.functions
    assert "knowledge_search" in plugin.functions


@pytest.mark.parametrize("query", KNOWLEDGE_QUERIES)
def test_native_tool_catalog_excludes_pinned_sensor_and_restores_knowledge(query):
    sensor = MCPTool(name="database.query_sensors", description="Actual readings", pin=True)
    knowledge = MCPTool(name="knowledge.search", description="Cultivation documents")
    with patch("app.agents.mcp_plugin.tool_registry.get_tool", return_value=knowledge):
        plugin = build_native_mcp_plugin(active_tools=[sensor], user_query=query)
    assert "database_query_sensors" not in plugin.functions
    assert "knowledge_search" in plugin.functions


def test_explicit_empty_catalog_does_not_expose_all_registered_tools():
    with patch("app.agents.mcp_plugin.tool_registry.list_tools") as list_tools:
        plugin = build_native_mcp_plugin(active_tools=[])
    list_tools.assert_not_called()
    assert set(plugin.functions) == {"call_mcp_tool"}


def test_generic_bridge_cannot_bypass_agronomic_tool_scope():
    bridge = MCPBridgePlugin(allowed_tools=["knowledge.search"])
    with patch("app.agents.mcp_plugin.tool_registry.execute") as execute:
        # Rejection must finish before any asynchronous tool or external I/O is awaited.
        rejected_call = bridge.call_mcp_tool("database.query_sensors")
        with pytest.raises(StopIteration) as completed:
            rejected_call.send(None)
    execute.assert_not_called()
    assert "knowledge.search" in completed.value.value


@pytest.mark.parametrize("query", [
    "How do I select a stock portfolio?",
    "How do I turn on the pump for pineapple irrigation?",
    "What is the weather forecast for the pineapple farm?",
    "Predict pineapple harvest yield next month.",
    "Hello",
])
def test_english_non_knowledge_requests_are_not_forced_to_rag(query):
    assert not is_agronomic_knowledge_query(query)


def test_english_shoot_query_preserves_subject_and_all_selection_steps():
    from app.rag.retrieval.query_processor import QueryProcessor

    query = "How should pineapple shoots be classified, weighed, and selected before planting?"
    processor = QueryProcessor(enabled=True)
    context = processor._extract_context(query)
    assert context["crop"] == "pineapple"
    assert context["growth_stage"] == "planting"
    assert processor.is_complex_query(query)
    # The heuristic decomposition has no external awaits; inspect its complete result.
    decomposition = processor._decompose_with_llm(query, context)
    with pytest.raises(StopIteration) as completed:
        decomposition.send(None)
    sub_queries = completed.value.value
    assert len(sub_queries) == 1
    assert sub_queries[0].query == query
    assert sub_queries[0].growth_stage == "planting"


def test_english_photosynthesis_is_not_filtered_as_soil_ph():
    from app.rag.retrieval.query_processor import QueryProcessor

    context = QueryProcessor(enabled=False)._extract_context("Explain CAM photosynthesis in pineapple.")
    assert context["topic"] is None


def test_english_shoot_question_discovers_registered_knowledge_tool():
    from uuid import uuid4
    from app.mcp.core.context import ToolExecutionContext
    from app.mcp.core.tool_registry import ToolRegistry
    from app.mcp.search.search_service import ToolSearchService
    from app.mcp.tools.rag_tool import register_rag_tools

    registry = ToolRegistry()
    with patch("app.mcp.tools.rag_tool.tool_registry", registry):
        register_rag_tools()
    tools = registry.list_tools() + [
        MCPTool(name="database.query_sensors", description="Query actual current sensor readings", pin=True),
        MCPTool(name="classify_pineapple_disease", description="Classify pineapple disease from an image"),
    ]
    context = ToolExecutionContext(user_id=uuid4(), user_role="farmer", permissions={"kb.view"})
    ranked, _ = ToolSearchService().search_tools(
        "How should pineapple shoots be classified, weighed, and selected before planting?",
        all_tools=tools, context=context, top_k=1,
    )
    assert ranked[0].name == "knowledge.search"


@pytest.mark.parametrize("query", [
    "Hôm nay vườn dứa MD2 khu A có cần tưới không?",
    "Có cần tưới nước cho dứa không?",
    "Cân bằng nước FAO-56 hôm nay",
    "Cây dứa có bị thiếu nước không?",
])
def test_operational_irrigation_queries_stay_on_fao56_tool(query):
    route = IntentRouter.route(query)
    assert route.intent == Intent.IRRIGATION_ANALYSIS
    decision = SkillRouter.route_query(query, include_reflections=False)
    assert decision.selected_skill == "farm-scientific-advisor"


def test_seasonal_irrigation_guideline_excludes_fao56_from_native_plugin():
    query = "Mùa khô nắng hạn kéo dài thì bao nhiêu ngày phải tưới dứa một lần, tưới bao lâu thì vừa?"
    fao56 = MCPTool(name="irrigation.analyze_need", description="Daily FAO-56 water balance")
    knowledge = MCPTool(name="knowledge.search", description="Cultivation documents")
    plugin = build_native_mcp_plugin(active_tools=[fao56, knowledge], user_query=query)
    assert "irrigation_analyze_need" not in plugin.functions
    assert "knowledge_search" in plugin.functions


def test_fao56_formatter_explicitly_guards_null_duration_against_hallucination():
    sample_fao56 = {
        "farm_name": "Nông trại Dứa HCM",
        "plot_id": "MD2_ZONE_01",
        "target_date": "2026-12-03",
        "recommendation": {
            "decision_status": "POSSIBLE_WATER_STRESS",
            "urgency": "HIGH",
            "rationale_vi": "Cây dứa MD2 đang chịu hạn.",
            "root_zone_depletion_mm": 18.79,
            "readily_available_water_mm": 13.92,
            "total_available_water_mm": 22.5,
            "water_stress_coefficient_ks": 0.201,
            "forecast_rain_mm": 1.1,
            "sensor_notes": "Cảm biến đo: 23.5% VWC.",
            "irrigation_quantity": {
                "net_depth_mm": 18.79,
                "gross_depth_mm": 22.11,
                "application_efficiency": 0.85,
                "duration_minutes": None,
            },
        },
    }
    formatted = FarmAgent._format_tool_evidence_for_qwen(
        "irrigation.analyze_need", str(sample_fao56), sample_fao56
    )
    assert "CHƯA XÁC ĐỊNH" in formatted
    assert "TUYỆT ĐỐI KHÔNG tự ước tính" in formatted
    assert "KHÔNG chứa quy định chu kỳ bao nhiêu ngày tưới 1 lần" in formatted


@pytest.mark.asyncio
@pytest.mark.parametrize("query", [
    "Thông số cảm biến nông trại hiện tại",
    "Thông số cảm biến nông trại hiện tại thế nào?",
    "Cho tôi xem thông số cảm biến nông trại hiện tại",
    "Thông số môi trường nông trại hiện tại",
    "Độ ẩm đất đo tại trạm acf22440-d448-11f1-bab1-0dcd09e3d48b của Nông trại Dứa HCM trong 24 giờ qua thế nào?",
])
async def test_current_farm_sensor_queries_use_database_query_sensors_not_knowledge_search(query):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from uuid import uuid4

    from app.agents.action_contract import current_action_contract
    from app.agents.completion_contract import required_outcome
    from app.mcp.core.context import ToolExecutionContext
    from app.mcp.core.tool_registry import ToolRegistry
    from app.mcp.search.search_service import ToolSearchService
    from app.mcp.tools.database_tool import register_database_tools
    from app.mcp.tools.rag_tool import register_rag_tools

    route = IntentRouter.route(query)
    assert route.intent in (Intent.LATEST_TELEMETRY, Intent.TELEMETRY_HISTORY)

    contract = current_action_contract([query])
    assert contract.acts == {"sensor_read"}
    assert contract.accepts("sensor_read")
    assert not contract.accepts("document_lookup")
    assert required_outcome(query) == "sensor_read"

    registry = ToolRegistry()
    with (
        patch("app.mcp.tools.database_tool.tool_registry", registry),
        patch("app.mcp.tools.rag_tool.tool_registry", registry),
    ):
        register_database_tools()
        register_rag_tools()

    tools = registry.list_tools()
    ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role="farmer",
        permissions={"telemetry.view", "kb.view", "device.view"},
    )
    # Even if dense embeddings favor knowledge.search, hybrid ranking must select database.query_sensors #1.
    semantic = SimpleNamespace(
        rank=AsyncMock(
            return_value={
                t.name: (0.95 if t.name == "knowledge.search" else 0.7 if t.name == "database.query_sensors" else 0.4)
                for t in tools
            }
        )
    )
    service = ToolSearchService(semantic_index=semantic)
    ranked_bm25, _ = service.search_tools(query, all_tools=tools, context=ctx, top_k=3, include_pinned=False)
    assert ranked_bm25[0].name == "database.query_sensors"

    ranked_hybrid, _ = await service.search_tools_hybrid(query, all_tools=tools, context=ctx, top_k=3)
    assert ranked_hybrid[0].name == "database.query_sensors"
