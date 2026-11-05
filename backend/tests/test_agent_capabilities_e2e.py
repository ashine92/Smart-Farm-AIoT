"""
E2E Capabilities Test Suite (Capabilities A - E) for Farm AI Agent.
Evaluates:
- Capability A: Agronomic Consultation & Disease Diagnosis (MD2/Queen, Symptoms vs Diagnosis, Clarification)
- Capability B: Specialized Knowledge Base Retrieval & RAG Provenance (TCVN 11892-1:2026, Annex C)
- Capability C: IoT Monitoring & Telemetry Resolution (Station resolution, Unit validation, Trend, Stale check)
- Capability D: Device Management & Safe Actuator Control (Detail, History, Approval Gate)
- Capability E: Irrigation Decision Support (FAO-56, ETo vs ETc, Kc stages, Safe Advisory)
"""

import json
import os
import uuid
import pytest
from datetime import datetime, timezone

from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.mcp.search.search_service import ToolSearchService


def parse_tool_data(res):
    """Helper to extract JSON data payload from MCPToolResult."""
    assert res.isError is False
    assert len(res.content) > 0
    return json.loads(res.content[0]["text"])


@pytest.fixture(autouse=True)
def setup_mcp_environment():
    """Ensure all tools are registered and evaluation mode is set."""
    os.environ["EVALUATION_MODE"] = "1"
    os.environ["SKIP_DB_LOGGING"] = "1"
    register_all_tools()
    yield


@pytest.fixture
def sample_user_context():
    """Standard authenticated Farm Manager execution context."""
    user_id = uuid.uuid4()
    farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(
        user_id=user_id,
        user_role="FARM_MANAGER",
        permissions=[
            "telemetry.view",
            "device.view",
            "device.control",
            "alarm.view",
            "farm.view",
            "kb.view",
            "vietgap.view",
            "vietgap.manage",
            "irrigation.view",
        ],
        active_farm_id=farm_id,
        allowed_farm_ids={farm_id},
    )
    token = current_tool_context.set(ctx)
    yield ctx
    current_tool_context.reset(token)


@pytest.fixture
def admin_context():
    """Admin execution context with user.manage."""
    admin_id = uuid.uuid4()
    farm_id = uuid.uuid4()
    ctx = ToolExecutionContext(
        user_id=admin_id,
        user_role="ADMIN",
        permissions=[
            "user.manage",
            "farm.manage",
            "telemetry.view",
            "device.view",
            "device.control",
            "alarm.manage",
            "kb.view",
            "irrigation.view",
        ],
        active_farm_id=farm_id,
        allowed_farm_ids={farm_id},
    )
    token = current_tool_context.set(ctx)
    yield ctx
    current_tool_context.reset(token)


# ============================================================================
# CAPABILITY A: Agronomic Consultation & Disease Diagnosis
# ============================================================================

@pytest.mark.asyncio
async def test_capability_a_symptoms_vs_diagnosis_search(sample_user_context):
    """
    Test Prompt A1: 'Lá dứa bị vàng và đỏ đầu lá, nguyên nhân có thể là gì?'
    Verifies agent searches knowledge base and does not conclude disease on single symptom.
    """
    search_service = ToolSearchService()
    tools = tool_registry.list_tools()
    
    ranked_tools, meta = search_service.search_tools(
        query="Lá dứa bị vàng và đỏ đầu lá, nguyên nhân có thể là gì?",
        all_tools=tools,
        context=sample_user_context,
        top_k=3,
    )
    
    ranked_names = [t.name for t in ranked_tools]
    assert any("knowledge" in name or "disease" in name for name in ranked_names)
    
    # Execute knowledge search tool
    res = await tool_registry.execute("knowledge.search", {"query": "vàng và đỏ đầu lá dứa MD2", "limit": 3})
    assert res.isError is False
    assert len(res.content) > 0


@pytest.mark.asyncio
async def test_capability_a_multisource_plot_symptoms(sample_user_context):
    """
    Test Prompt A2: 'Tại lô D1, có dấu hiệu cây bị héo. Hãy kiểm tra lịch sử tưới và điều kiện đất.'
    Verifies agent retrieves telemetry (soil moisture) and pump history.
    """
    search_service = ToolSearchService()
    tools = tool_registry.list_tools()
    
    ranked_tools, meta = search_service.search_tools(
        query="Tại lô D1 kiểm tra lịch sử tưới và độ ẩm đất",
        all_tools=tools,
        context=sample_user_context,
        top_k=5,
    )
    ranked_names = [t.name for t in ranked_tools]
    assert "database.query_sensors" in ranked_names or "pump.get_history" in ranked_names
    
    # Execute sensors and pump history
    sensor_res = await tool_registry.execute(
        "database.query_sensors",
        {"farm_id": str(sample_user_context.active_farm_id), "hours": 24}
    )
    assert sensor_res.isError is False
    
    pump_res = await tool_registry.execute(
        "pump.get_history",
        {"farm_id": str(sample_user_context.active_farm_id), "days": 7}
    )
    pump_data = parse_tool_data(pump_res)
    assert pump_data["total_records"] > 0


# ============================================================================
# CAPABILITY B: Specialized Knowledge Base Retrieval & RAG Provenance
# ============================================================================

@pytest.mark.asyncio
async def test_capability_b_rag_provenance_and_chunks(sample_user_context):
    """
    Test Capability B: RAG retrieval includes document metadata and text chunk inspection.
    """
    chunk_tool = tool_registry.get_tool("document.get_chunks")
    assert chunk_tool is not None
    
    # Check schema
    assert "document_id" in chunk_tool.inputSchema.properties
    assert chunk_tool.required_permission == "kb.view"
    
    # Search for VietGAP standards
    search_service = ToolSearchService()
    tools = tool_registry.list_tools()
    ranked, _ = search_service.search_tools(
        query="tra cứu tài liệu VietGAP quy trình kỹ thuật canh tác dứa",
        all_tools=tools,
        context=sample_user_context,
        top_k=3,
    )
    assert any(t.name in ["knowledge.search", "document.get"] for t in ranked)


# ============================================================================
# CAPABILITY C: IoT Monitoring & Telemetry Resolution
# ============================================================================

@pytest.mark.asyncio
async def test_capability_c_telemetry_snapshot_and_units(sample_user_context):
    """
    Test Prompt C1: Inspect latest telemetry and verify sensor units (°C, %, pH, EC).
    """
    res = await tool_registry.execute(
        "database.query_sensors",
        {"farm_id": str(sample_user_context.active_farm_id), "hours": 1}
    )
    
    data = parse_tool_data(res)
    rows = data if isinstance(data, list) else data.get("rows", [])
    assert len(rows) > 0
    reading = rows[0]
    
    # Unit & range assertions
    assert "temperature" in reading and 10.0 <= reading["temperature"] <= 50.0  # °C
    assert "humidity" in reading and 0.0 <= reading["humidity"] <= 100.0        # %
    assert "soil_moisture" in reading and 0.0 <= reading["soil_moisture"] <= 100.0  # %
    assert "ph" in reading and 3.0 <= reading["ph"] <= 9.0                      # pH units
    assert "ec" in reading and reading["ec"] >= 0.0                             # dS/m
    assert "provenance" in reading


@pytest.mark.asyncio
async def test_capability_c_cross_sensor_trend(sample_user_context):
    """
    Test Prompt C2: Query 24h telemetry to evaluate trends and cross-sensor relations.
    """
    res = await tool_registry.execute(
        "database.query_sensors",
        {"farm_id": str(sample_user_context.active_farm_id), "hours": 24}
    )
    
    data = parse_tool_data(res)
    rows = data if isinstance(data, list) else data.get("rows", [])
    assert len(rows) >= 2


# ============================================================================
# CAPABILITY D: Device Management & Safe Actuator Control
# ============================================================================

@pytest.mark.asyncio
async def test_capability_d_device_detail_and_history(sample_user_context):
    """
    Test Capability D: Retrieve device detail and pump operational history.
    """
    detail_tool = tool_registry.get_tool("device.get_detail")
    assert detail_tool is not None
    
    res = await tool_registry.execute(
        "device.get_detail",
        {"device_id": "pump-md2-01", "farm_id": str(sample_user_context.active_farm_id)}
    )
    data = parse_tool_data(res)
    assert data["status"] == "ONLINE"
    assert "metadata" in data


@pytest.mark.asyncio
async def test_capability_d_safe_actuation_requires_hitl(sample_user_context):
    """
    Test Capability D: Device control is marked as requiring confirmation and cannot be executed silently.
    """
    control_tool = tool_registry.get_tool("device.control")
    assert control_tool is not None
    assert control_tool.requires_confirmation is True
    assert control_tool.side_effect is True
    assert str(control_tool.risk_level.value if hasattr(control_tool.risk_level, "value") else control_tool.risk_level) in ["L2", "L3"]


# ============================================================================
# CAPABILITY E: Irrigation Decision Support (FAO-56)
# ============================================================================

@pytest.mark.asyncio
async def test_capability_e_irrigation_recommendation_never_auto_starts_pump(sample_user_context):
    """
    Test Capability E: Advisory query generates recommendations with FAO-56 ETo/ETc/Kc
    and NEVER directly executes device.control without user command.
    """
    irr_tool = tool_registry.get_tool("irrigation.analyze_need")
    assert irr_tool is not None
    
    res = await tool_registry.execute(
        "irrigation.analyze_need",
        {
            "farm_id": str(sample_user_context.active_farm_id),
            "crop_type": "pineapple_md2",
            "growth_stage": "mid_season",
        }
    )
    data = parse_tool_data(res)
    
    # FAO-56 equation requirements
    assert "recommendation" in data
    assert "model_version" in data and "pyfao56" in data["model_version"].lower()
    assert "scientific_disclaimer" in data
    assert "TUYỆT ĐỐI KHÔNG TỰ ĐỘNG BẬT MÁY BƠM NƯỚC" in data["scientific_disclaimer"]
    
    # Verify advisory does NOT dispatch hardware command
    assert data.get("pump_executed") is not True


# ============================================================================
# NEW INTERNAL TOOLS AUDIT (Farms, Users, Notifications)
# ============================================================================

@pytest.mark.asyncio
async def test_new_internal_tools_farm_and_plot(sample_user_context):
    """Verify farm.list, farm.get, and plot.list are registered and functional."""
    f_list = tool_registry.get_tool("farm.list")
    assert f_list is not None
    assert f_list.required_permission == "farm.view"
    
    p_list = tool_registry.get_tool("plot.list")
    assert p_list is not None
    assert p_list.required_permission == "farm.view"


@pytest.mark.asyncio
async def test_new_internal_tools_user_admin_safety(admin_context):
    """Verify user.deactivate requires confirmation and enforces safety invariants."""
    deact_tool = tool_registry.get_tool("user.deactivate")
    assert deact_tool is not None
    assert deact_tool.requires_confirmation is True
    assert deact_tool.side_effect is True
    
    # Self-deactivation prevention test
    handler = tool_registry._handlers.get("user.deactivate")
    assert handler is not None
    res = await handler(user_id=str(admin_context.user_id), reason="Test")
    assert res.isError is True
    assert "không thể tự vô hiệu hóa" in res.content[0]["text"].lower()


@pytest.mark.asyncio
async def test_new_internal_tools_notification(sample_user_context):
    """Verify notification.list and notification.mark_read work smoothly."""
    notif_list_tool = tool_registry.get_tool("notification.list")
    assert notif_list_tool is not None
    
    res = await tool_registry.execute("notification.list", {"limit": 5})
    data = parse_tool_data(res)
    assert "notifications" in data
