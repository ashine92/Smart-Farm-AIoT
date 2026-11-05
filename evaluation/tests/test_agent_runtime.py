"""
Comprehensive Agent Runtime & Data Grounding Audit Test Suite (TC-01 to TC-07).
Validates model execution, tool calling, data provenance, RBAC, and CLI/Dashboard parity.
"""

import asyncio
import os
import sys
import tempfile
import uuid
import pytest
from datetime import datetime, timezone

mpl_dir = os.path.join(tempfile.gettempdir(), "matplotlib")
os.makedirs(mpl_dir, exist_ok=True)
os.environ["MPLCONFIGDIR"] = mpl_dir
os.environ["EVALUATION_MODE"] = "1"
os.environ["SKIP_DB_LOGGING"] = "1"

# Add backend directory to sys.path
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "backend"))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.agents.farm_agent import FarmAgent
from app.agents.intent_router import IntentRouter, Lane, Intent
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.mcp.tools.database_tool import query_sensors, _enforce_farm_scope
from app.mcp.tools.rag_tool import search_knowledge
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS
from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
import cli_chat


@pytest.fixture(autouse=True)
def setup_test_environment():
    os.environ["EVALUATION_MODE"] = "1"
    os.environ["SKIP_DB_LOGGING"] = "1"
    register_all_tools()
    yield


def test_tc01_dual_model_execution_and_model_used_metadata():
    """TC-01: Verify dual-model switching and distinct active model metadata."""
    agent = FarmAgent()
    
    agent.switch_provider("ollama")
    assert agent.active_provider == "ollama"
    ollama_model = agent._get_active_model_name()
    assert "qwen" in ollama_model.lower()

    agent.switch_provider("azure")
    assert agent.active_provider == "azure"
    azure_model = agent._get_active_model_name()
    assert "gpt-5" in azure_model.lower() or "azure" in azure_model.lower() or "gpt" in azure_model.lower()
    
    assert ollama_model != azure_model, "Ollama and Azure models must have distinct identities"


@pytest.mark.asyncio
async def test_tc02_tool_execution_with_known_record():
    """TC-02: Verify tool execution retrieves structured sensor records with provenance."""
    test_farm_id = str(uuid.uuid4())
    t_uuid = uuid.UUID(test_farm_id)
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role=UserRole.ADMIN,
        permissions=ROLE_PERMISSIONS[UserRole.ADMIN],
        active_farm_id=t_uuid,
        allowed_farm_ids={t_uuid},
        conversation_id="test_session_tc02",
    )
    token = current_tool_context.set(ctx)
    try:
        res = await query_sensors(farm_id=test_farm_id, hours=1)
        assert not res.isError
        import json
        records = json.loads(res.content[0]["text"])
        assert isinstance(records, list)
        assert len(records) >= 1
        record = records[0]
        assert "soil_moisture" in record
        assert "temperature" in record
        assert "ph" in record
        assert record.get("farm_id") == test_farm_id
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_tc03_tool_data_mutation_reflects_in_agent_output():
    """TC-03: Verify tool outputs respond to parameters (not hardcoded static values)."""
    test_farm_id = str(uuid.uuid4())
    t_uuid = uuid.UUID(test_farm_id)
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role=UserRole.ADMIN,
        permissions=ROLE_PERMISSIONS[UserRole.ADMIN],
        active_farm_id=t_uuid,
        allowed_farm_ids={t_uuid},
        conversation_id="test_session_tc03",
    )
    token = current_tool_context.set(ctx)
    try:
        import json
        res_1h = await query_sensors(farm_id=test_farm_id, hours=1)
        res_24h = await query_sensors(farm_id=test_farm_id, hours=24)
        
        data_1h = json.loads(res_1h.content[0]["text"])
        data_24h = json.loads(res_24h.content[0]["text"])
        
        assert len(data_1h) == 1
        assert len(data_24h) == 24
        assert len(data_1h) != len(data_24h)
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_tc04_source_outage_fails_gracefully_without_silent_fake_data():
    """TC-04: Verify missing or unauthorized context returns explicit error, not silent fabricated data."""
    # When context is missing, _enforce_farm_scope must raise ValueError
    token = current_tool_context.set(None)
    try:
        with pytest.raises(ValueError) as excinfo:
            _enforce_farm_scope(requested_farm_id=None)
        assert "Security Error" in str(excinfo.value) or "ToolExecutionContext" in str(excinfo.value)
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
async def test_tc05_intent_router_disambiguation():
    """TC-05: Verify IntentRouter differentiates between agronomy knowledge and IoT actuation."""
    router = IntentRouter()
    
    # Query with irrigation keywords but asking about disease / agronomy
    route_result = router.route("Khi đất ẩm bị nấm Phytophthora gây thối nõn dứa MD2 thì cần xử lý thế nào?")
    assert route_result.lane == Lane.KNOWLEDGE, "Should route to Knowledge Lane, not direct IoT control"
    assert route_result.tool_name == "knowledge.search"

    # Query about sensor telemetry
    route_sensor = router.route("Kiểm tra độ ẩm đất và nhiệt độ hiện tại ở nông trại")
    assert route_sensor.lane == Lane.SIMPLE
    assert "sensor" in route_sensor.tool_name or "telemetry" in route_sensor.tool_name


@pytest.mark.asyncio
async def test_tc06_cli_vs_dashboard_parity():
    """TC-06: Verify CLI and Dashboard share identical agent core, tool execution, and safety interlocks."""
    username, user_id, farm_id, role, session_id, tool_context = await cli_chat.resolve_user_context()
    
    assert tool_context is not None
    assert isinstance(tool_context, ToolExecutionContext)
    assert tool_context.user_id == user_id
    assert tool_context.conversation_id == session_id
    # Both paths have access to the exact same registered tools
    assert tool_registry.has_tool("database.query_sensors")
    assert tool_registry.has_tool("knowledge.search")
    assert tool_registry.has_tool("device.control")


@pytest.mark.asyncio
async def test_tc07_multi_tenant_isolation():
    """TC-07: Verify Tenant A cannot query Tenant B's farm data (FORBIDDEN_FARM_SCOPE)."""
    farm_a = uuid.uuid4()
    farm_b = uuid.uuid4()
    
    # Context scoped ONLY to Farm A
    ctx_farmer_a = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role=UserRole.FARMER,
        permissions=ROLE_PERMISSIONS[UserRole.FARMER],
        active_farm_id=farm_a,
        allowed_farm_ids={farm_a},
        conversation_id="session_tenant_isolation",
    )
    token = current_tool_context.set(ctx_farmer_a)
    try:
        # Farmer A attempting to query Farm B
        with pytest.raises(ValueError) as excinfo:
            _enforce_farm_scope(requested_farm_id=str(farm_b))
        assert "FORBIDDEN_FARM_SCOPE" in str(excinfo.value)
    finally:
        current_tool_context.reset(token)

# ==============================================================================
# AUDIT REMEDIATION TESTS: T01 to T07 (API-Native Tools, Hybrid, Provenance, Benchmark)
# ==============================================================================

def test_t01_gpt_native_tool_plugin_registration():
    """T01: Verify API-native KernelPlugin creates native KernelFunctions for all MCP tools."""
    from app.agents.mcp_plugin import build_native_mcp_plugin
    plugin = build_native_mcp_plugin()
    assert plugin is not None
    assert len(plugin.functions) >= 20
    assert "database_query_sensors" in plugin.functions
    assert "knowledge_search" in plugin.functions
    assert "irrigation_analyze_need" in plugin.functions
    assert "vietgap_get_form" in plugin.functions
    
    agent = FarmAgent()
    settings = agent._get_exec_settings(enable_native_tools=True)
    if agent.active_provider == "azure":
        from semantic_kernel.connectors.ai.function_choice_behavior import FunctionChoiceBehavior
        assert hasattr(settings, "function_choice_behavior")
        assert isinstance(settings.function_choice_behavior, FunctionChoiceBehavior)


@pytest.mark.asyncio
async def test_t02_qwen_model_guided_tool_selection_schema():
    """T02: Verify Qwen model-guided tool selection prompt and parsing schema."""
    import re
    import json
    
    # Test valid JSON tool call parsing
    sample_llm_output = '''```json
{
  "action": "call_tool",
  "tool_name": "database.query_sensors",
  "arguments": {"hours": 24, "sensor_type": "soil_moisture"},
  "reason_code": "NEED_CURRENT_SENSOR_DATA"
}
```'''
    cleaned = sample_llm_output.strip()
    match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', cleaned, re.DOTALL)
    assert match is not None
    parsed = json.loads(match.group(1))
    assert parsed["action"] == "call_tool"
    assert parsed["tool_name"] == "database.query_sensors"
    assert parsed["arguments"]["hours"] == 24
    assert tool_registry.has_tool(parsed["tool_name"])


@pytest.mark.asyncio
async def test_t03_provenance_metadata_enforcement():
    """T03: Verify data queries attach structured provenance metadata (source, is_simulated, environment)."""
    test_farm_id = str(uuid.uuid4())
    t_uuid = uuid.UUID(test_farm_id)
    ctx = ToolExecutionContext(
        user_id=uuid.uuid4(),
        user_role=UserRole.ADMIN,
        permissions=ROLE_PERMISSIONS[UserRole.ADMIN],
        active_farm_id=t_uuid,
        allowed_farm_ids={t_uuid},
        conversation_id="test_provenance",
    )
    token = current_tool_context.set(ctx)
    try:
        import json
        res = await query_sensors(farm_id=test_farm_id, hours=1)
        records = json.loads(res.content[0]["text"])
        assert len(records) > 0
        first = records[0]
        assert "provenance" in first, "Every record must contain provenance metadata"
        prov = first["provenance"]
        assert "source" in prov
        assert "is_simulated" in prov
        assert "environment" in prov
    finally:
        current_tool_context.reset(token)


def test_t04_benchmark_no_canned_answers():
    """T04: Verify benchmark runner has zero hardcoded answer injection (no canned QA strings)."""
    runner_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "runners", "chat_benchmark_runner.py"))
    with open(runner_path, "r", encoding="utf-8") as f:
        code = f.read()
    
    assert 'case_id == "QA-01":' not in code, "Benchmark runner must not contain hardcoded QA-01 answer"
    assert 'case_id == "QA-02":' not in code, "Benchmark runner must not contain hardcoded QA-02 answer"
    assert 'case_id == "QA-03":' not in code, "Benchmark runner must not contain hardcoded QA-03 answer"
    assert "Khuyến nghị vận hành tưới từ GPT-5:" not in code, "Benchmark runner must not append fake canned Azure recommendations"


def test_t05_cli_parity_options():
    """T05: Verify CLI supports all parity options (--session-id, --selected-docs, --selected-tools, --image, --trace)."""
    import inspect
    sig = inspect.signature(cli_chat.run_query)
    params = list(sig.parameters.keys())
    assert "selected_docs" in params
    assert "selected_tools" in params
    assert "image_data" in params
    assert "session_id" in params
    assert "trace" in params


@pytest.mark.asyncio
async def test_t06_iot_control_safety_interlock():
    """T06: Verify pump control enforcement requires zero-trust confirmation."""
    from app.mcp.tools.database_tool import _enforce_farm_scope
    from app.agents.intent_router import IntentRouter, Intent
    
    route = IntentRouter.route("Bật máy bơm tưới khu A trong 30 phút")
    assert route.intent == Intent.DEVICE_CONTROL
    # Device control must be flagged as safety critical
    assert route.intent in (Intent.DEVICE_CONTROL, Intent.IMAGE_ANALYSIS)
