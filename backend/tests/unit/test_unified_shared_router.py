"""
Comprehensive Test Suite for the Shared Pre-LLM Router, Unified Tool Catalog,
Deterministic Workflows, Security Scope Invariants, and Observability.

Covers all 10 mandatory engineering verification scenarios without invoking
any real external hardware side effects.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

import pytest

from app.agents.mcp_plugin import build_native_mcp_plugin, strip_identity_overrides
from app.agents.shared_orchestrator import build_standardized_observability_metrics
from app.agents.unified_router import (
    DeviceInventoryRecord,
    FarmDeviceInventory,
    FarmInventoryRecord,
    RouteMode,
    SharedPreLLMRouter,
)
from app.agents.workflows import WORKFLOW_REGISTRY, WorkflowRunner
from app.core.permissions import ROLE_PERMISSIONS
from app.mcp.core.catalog import CatalogToolState, UnifiedToolCatalog, sanitize_external_schema
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPTool, MCPToolResult
from app.mcp.tools import register_all_tools
from app.models.enums import UserRole

HCM_FARM_ID = UUID("11497658-c7a1-43a8-a1f2-a973af70537a")
TIEN_GIANG_FARM_ID = UUID("3fbe590c-03d6-4063-bf9d-9a37295b6a29")
SENSOR_2_UUID = UUID("71720c9a-c138-4a7c-9870-a87b58057648")
SENSOR_2_TB_ID = "c33db4c0-cbbb-11f1-8030-1df5d66d741d"
SENSOR_1_UUID = UUID("f240c115-7d73-44c9-b1bb-5fd0a34893f1")
SENSOR_1_TB_ID = "ac358130-c3c4-11f1-890c-f73439e59bea"
PUMP_01_UUID = UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")


@pytest.fixture(scope="module", autouse=True)
def ensure_tools_registered():
    register_all_tools()


@pytest.fixture
def base_inventory() -> FarmDeviceInventory:
    """Realistic multi-farm inventory matching production schema (no pump actuator on HCM farm)."""
    return FarmDeviceInventory(
        farms=[
            FarmInventoryRecord(id=HCM_FARM_ID, name="Nông trại Dứa HCM", location="Huyện Củ Chi"),
            FarmInventoryRecord(id=TIEN_GIANG_FARM_ID, name="Tien Giang Pineapple Farm", location="Tien Giang"),
        ],
        devices=[
            DeviceInventoryRecord(
                id=SENSOR_2_UUID,
                farm_id=HCM_FARM_ID,
                name="SENSOR_2",
                device_type="sensor_node",
                tb_id=SENSOR_2_TB_ID,
                status="online",
            ),
            DeviceInventoryRecord(
                id=SENSOR_1_UUID,
                farm_id=HCM_FARM_ID,
                name="sensor",
                device_type="sensor_node",
                tb_id=SENSOR_1_TB_ID,
                status="online",
            ),
        ],
    )


@pytest.fixture
def hcm_farmer_context() -> ToolExecutionContext:
    return ToolExecutionContext(
        user_id=uuid4(),
        user_role=UserRole.FARMER.value,
        permissions=set(ROLE_PERMISSIONS[UserRole.FARMER]),
        active_farm_id=HCM_FARM_ID,
        allowed_farm_ids={HCM_FARM_ID},
        conversation_id="test-session",
    )


async def build_test_snapshot(
    context: ToolExecutionContext,
    db_tools: list | None = None,
    connected_servers: set[str] | None = None,
    oauth_state: dict[str, bool] | None = None,
):
    return await UnifiedToolCatalog().build_snapshot(
        context=context,
        registry=tool_registry,
        db_tools_override=db_tools if db_tools is not None else [],
        connected_servers_override=connected_servers if connected_servers is not None else set(),
        oauth_state_override=oauth_state if oauth_state is not None else {"notion": False, "google_drive": False},
    )


# ==============================================================================
# SCENARIO 1: "Độ ẩm đất hiện tại ở SENSOR_2?" -> direct_tool when authorized
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_1_current_soil_moisture_sensor2_direct_tool(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    decision = await router.route(
        "Độ ẩm đất hiện tại ở SENSOR_2?",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )

    assert decision.mode == RouteMode.DIRECT_TOOL
    assert decision.primary_tool_name == "database.query_sensors"
    assert decision.resolved_arguments["farm_id"] == str(HCM_FARM_ID)
    assert decision.resolved_arguments["device_id"] == SENSOR_2_TB_ID
    assert "soil_moisture" in decision.requested_metrics
    assert decision.needs_confirmation is False


# ==============================================================================
# SCENARIO 2: "Nhiệt độ SENSOR_2 trong 24 giờ qua?" -> direct_tool, metric & 24h
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_2_temperature_sensor2_24h_direct_tool(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    decision = await router.route(
        "Nhiệt độ SENSOR_2 trong 24 giờ qua?",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )

    assert decision.mode == RouteMode.DIRECT_TOOL
    assert decision.intent == "TELEMETRY_HISTORY"
    assert decision.primary_tool_name == "database.query_sensors"
    assert decision.resolved_arguments["farm_id"] == str(HCM_FARM_ID)
    assert decision.resolved_arguments["device_id"] == SENSOR_2_TB_ID
    assert decision.resolved_arguments["hours"] == 24
    assert any(m in decision.requested_metrics for m in ("soil_temperature", "temperature"))


# ==============================================================================
# SCENARIO 3: "Còn trạm số 2 thì sao?" -> verified context -> direct_tool; missing -> clarify
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_3_ellipsis_followup_requires_verified_context(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    # 3a. No prior context -> MUST clarify, never guess metric
    no_ctx_decision = await router.route(
        "Còn trạm số 2 thì sao?",
        context=hcm_farmer_context,
        conversation_history=[],
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert no_ctx_decision.mode == RouteMode.CLARIFY
    assert no_ctx_decision.reason_code == "ELLIPSIS_MISSING_PRIOR_CONTEXT"
    assert "metric_or_intent" in no_ctx_decision.missing_fields

    # 3b. Greeting-only prior context -> still MUST clarify
    greeting_history = [{"role": "user", "content": "Xin chào"}, {"role": "assistant", "content": "Chào bạn!"}]
    greet_decision = await router.route(
        "Còn trạm số 2 thì sao?",
        context=hcm_farmer_context,
        conversation_history=greeting_history,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert greet_decision.mode == RouteMode.CLARIFY

    # 3c. Verified prior telemetry turn -> inherits soil_moisture and resolves SENSOR_2
    verified_history = [
        {"role": "user", "content": "Độ ẩm đất hiện tại ở trạm sensor?"},
        {"role": "assistant", "content": "Độ ẩm đất tại trạm sensor là 24.5%."},
    ]
    resolved_decision = await router.route(
        "Còn trạm số 2 thì sao?",
        context=hcm_farmer_context,
        conversation_history=verified_history,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert resolved_decision.mode == RouteMode.DIRECT_TOOL
    assert resolved_decision.primary_tool_name == "database.query_sensors"
    assert resolved_decision.resolved_arguments["device_id"] == SENSOR_2_TB_ID
    assert "soil_moisture" in resolved_decision.requested_metrics


# ==============================================================================
# SCENARIO 4: "Độ ẩm phù hợp để trồng dứa?" -> knowledge.search, NOT live sensor
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_4_suitable_moisture_routes_to_knowledge_not_sensor(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    decision = await router.route(
        "Độ ẩm phù hợp để trồng dứa?",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )

    assert decision.mode == RouteMode.DIRECT_TOOL
    assert decision.primary_tool_name == "knowledge.search"
    assert "database.query_sensors" not in decision.candidate_tool_names
    assert decision.resolved_arguments == {"query": "Độ ẩm phù hợp để trồng dứa?"}


# ==============================================================================
# SCENARIO 5: Multi-step workflow vs unmatched multi-intent -> workflow or llm_required
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_5_multi_step_irrigation_workflow_and_unmatched_multi_intent(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    # 5a. Known 3-step irrigation workflow
    wf_decision = await router.route(
        "So sánh hai trạm, xem dự báo mưa và phân tích nhu cầu tưới.",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert wf_decision.mode == RouteMode.DETERMINISTIC_WORKFLOW
    assert wf_decision.workflow_id == "wf.irrigation_decision_bundle"
    assert wf_decision.candidate_tool_names == [
        "database.query_sensors",
        "weather.get_forecast",
        "irrigation.analyze_need",
    ]
    wf_def = WORKFLOW_REGISTRY[wf_decision.workflow_id]
    assert wf_def.steps[2].depends_on == ["stations_telemetry", "rain_forecast"]

    # Verify WorkflowRunner executes all 3 steps in order using mocked non-mutating tool outputs
    async def fake_execute(name: str, args: dict, timeout: float = 30.0):
        if name == "database.query_sensors":
            return MCPToolResult.json_result([
                {"station_name": "SENSOR_2", "device_id": SENSOR_2_TB_ID, "soil_moisture": 22.0, "recorded_at": "2026-12-03T12:00:00Z"},
                {"station_name": "sensor", "device_id": SENSOR_1_TB_ID, "soil_moisture": 25.0, "recorded_at": "2026-12-03T12:00:00Z"},
            ])
        if name == "weather.get_forecast":
            return MCPToolResult.json_result({"farm_name": "Nông trại Dứa HCM", "forecast": [{"date": "2026-12-04", "rainfall": 2.5, "temp_min": 24, "temp_max": 32}]})
        return MCPToolResult.json_result({
            "farm_name": "Nông trại Dứa HCM",
            "plot_id": "MD2_ZONE_01",
            "target_date": "2026-12-03",
            "recommendation": {"decision_status": "IRRIGATION_NEEDED", "urgency": "MEDIUM", "irrigation_quantity": {"net_depth_mm": 14.0, "gross_depth_mm": 16.5, "duration_minutes": None}},
        })

    with patch("app.agents.workflows.tool_registry.execute", side_effect=fake_execute):
        wf_res = await WorkflowRunner.execute(wf_def, wf_decision.resolved_arguments)
    assert wf_res.steps_executed == 3
    assert wf_res.all_succeeded is True
    assert [t["tool"] for t in wf_res.tool_trace] == [
        "database.query_sensors",
        "weather.get_forecast",
        "irrigation.analyze_need",
    ]

    # 5b. Unmatched multi-step query -> MUST route to `llm_required`, NEVER collapse to `direct_tool`
    with patch("app.core.config.settings.tool_search_embedding_enabled", False):
        unmatched_multi = await router.route(
            "Xem cảnh báo hôm nay, liệt kê danh sách thiết bị và tìm trên mạng giá dứa MD2.",
            context=hcm_farmer_context,
            catalog_snapshot=snap,
            inventory_override=base_inventory,
        )
    assert unmatched_multi.mode == RouteMode.LLM_REQUIRED
    assert unmatched_multi.reason_code == "MULTI_INTENT_UNMATCHED_WORKFLOW"
    assert len(unmatched_multi.candidate_tool_names) <= 6  # Bounded Top-K


# ==============================================================================
# SCENARIO 6: "Bật bơm." -> clarify if unspecified; confirmation + interlock if specified
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_6_pump_control_clarify_and_hitl_interlock_safety(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    # 6a. "Bật bơm." when no unique pump actuator is identified -> MUST clarify (never invent PUMP_01!)
    ambiguous_pump = await router.route(
        "Bật bơm.",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert ambiguous_pump.mode == RouteMode.CLARIFY
    assert "device_id" in ambiguous_pump.missing_fields

    # 6b. Add two pumps to inventory -> "Bật bơm." STILL clarifies due to multiple actuators
    two_pump_inv = FarmDeviceInventory(
        farms=base_inventory.farms,
        devices=base_inventory.devices + [
            DeviceInventoryRecord(id=PUMP_01_UUID, farm_id=HCM_FARM_ID, name="PUMP_01", device_type="pump", tb_id="tb-pump-01"),
            DeviceInventoryRecord(id=uuid4(), farm_id=HCM_FARM_ID, name="PUMP_02", device_type="pump", tb_id="tb-pump-02"),
        ],
    )
    multi_pump_dec = await router.route(
        "Bật bơm.",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=two_pump_inv,
    )
    assert multi_pump_dec.mode == RouteMode.CLARIFY
    assert "device_id" in multi_pump_dec.missing_fields

    # 6c. Explicitly identified pump ("Bật bơm số 1") -> direct_tool with mandatory confirmation, NO real RPC sent!
    explicit_pump_dec = await router.route(
        "Bật bơm số 1",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=two_pump_inv,
    )
    assert explicit_pump_dec.mode == RouteMode.DIRECT_TOOL
    assert explicit_pump_dec.primary_tool_name == "device.control"
    assert explicit_pump_dec.needs_confirmation is True
    assert explicit_pump_dec.resolved_arguments["device_id"] == str(PUMP_01_UUID)
    assert explicit_pump_dec.resolved_arguments["action"] == "on"

    # Verify ToolRegistry intercepts unconfirmed execution -> `REQUESTED_PENDING_CONFIRMATION` (never calls handler!)
    hcm_farmer_with_moisture = hcm_farmer_context.model_copy(update={"soil_moisture_pct": 24.0})
    token = current_tool_context.set(hcm_farmer_with_moisture)
    try:
        from unittest.mock import AsyncMock
        from types import SimpleNamespace
        from contextlib import asynccontextmanager
        from unittest.mock import MagicMock
        @asynccontextmanager
        async def config_db():
            yield SimpleNamespace(execute=AsyncMock(return_value=MagicMock(scalars=lambda:SimpleNamespace(first=lambda:None))))
        with patch.dict("os.environ", {"SKIP_DB_LOGGING": "1"}), patch('app.core.database.get_session_context', config_db), patch('app.mcp.core.operational_policy.load_target', AsyncMock(return_value=(SimpleNamespace(id=HCM_FARM_ID,name='HCM'), SimpleNamespace(id=PUMP_01_UUID,name='PUMP_01',device_type='pump',farm_id=HCM_FARM_ID,metadata_={'thingsboard_id':'tb-pump-01'})))), patch('app.mcp.core.operational_policy.current_rain', AsyncMock(return_value=0.0)), patch('app.mcp.core.operational_policy.current_fao56_safety', AsyncMock(return_value={'dr_mm': 16.0, 'decision_status': 'IRRIGATION_RECOMMENDED'})) as fresh_fao56:
            intercepted = await tool_registry.execute("device.control", explicit_pump_dec.resolved_arguments)
            import json
            payload = json.loads(intercepted.content[0]["text"])
            assert payload["status"] == "pending_confirmation"
            assert payload["execution_state"] == "REQUESTED_PENDING_CONFIRMATION"
            assert payload["state_lifecycle"] == {
                "requested": True,
                "acknowledged": False,
                "observed": False,
            }
            assert payload["hardware_actuated"] is False

            # FAO-56 excess water (Dr <= 0.0 mm) is blocked IMMEDIATELY by IoTSafetyInterlock even before confirmation
            fresh_fao56.return_value = {'dr_mm': 0.0, 'decision_status': 'POSSIBLE_EXCESS_WATER', 'balance_status': 'SURPLUS'}
            wet_args = dict(explicit_pump_dec.resolved_arguments)
            blocked = await tool_registry.execute("device.control", wet_args)
            assert blocked.isError is True
            assert "FAO56_EXCESS_WATER_LOCKOUT" in blocked.content[0]["text"]
    finally:
        current_tool_context.reset(token)


# ==============================================================================
# SCENARIO 7: Unauthorized permission or out-of-scope farm / empty allowed_farms -> deny
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_7_permission_denied_and_out_of_scope_farm(base_inventory):
    router = SharedPreLLMRouter()

    # 7a. Agricultural expert lacks `device.control`.
    viewer_ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role=UserRole.AGRICULTURAL_EXPERT.value,
        permissions=set(ROLE_PERMISSIONS[UserRole.AGRICULTURAL_EXPERT]),
        active_farm_id=HCM_FARM_ID,
        allowed_farm_ids={HCM_FARM_ID},
    )
    viewer_snap = await build_test_snapshot(viewer_ctx)
    deny_perm = await router.route(
        "Bật bơm SENSOR_2",
        context=viewer_ctx,
        catalog_snapshot=viewer_snap,
        inventory_override=base_inventory,
    )
    assert deny_perm.mode == RouteMode.DENY
    assert "PERMISSION_DENIED:device.control" in deny_perm.reason_code

    # 7b. Farmer scoped ONLY to Tien Giang requests HCM farm or HCM's SENSOR_2 -> deny
    tg_farmer_ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role=UserRole.FARMER.value,
        permissions=set(ROLE_PERMISSIONS[UserRole.FARMER]),
        active_farm_id=TIEN_GIANG_FARM_ID,
        allowed_farm_ids={TIEN_GIANG_FARM_ID},
    )
    tg_snap = await build_test_snapshot(tg_farmer_ctx)
    deny_farm = await router.route(
        "Độ ẩm đất hiện tại ở Nông trại Dứa HCM?",
        context=tg_farmer_ctx,
        catalog_snapshot=tg_snap,
        inventory_override=base_inventory,
    )
    assert deny_farm.mode == RouteMode.DENY
    assert deny_farm.reason_code == "FARM_OUT_OF_SCOPE"

    deny_dev_scope = await router.route(
        "Độ ẩm đất hiện tại ở SENSOR_2?",
        context=tg_farmer_ctx,
        catalog_snapshot=tg_snap,
        inventory_override=base_inventory,
    )
    assert deny_dev_scope.mode == RouteMode.DENY
    assert deny_dev_scope.reason_code == "DEVICE_FARM_OUT_OF_SCOPE"

    # 7c. Empty `allowed_farm_ids` NEVER escalates to all farms -> deny
    unassigned_ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role=UserRole.FARM_MANAGER.value,
        permissions=set(ROLE_PERMISSIONS[UserRole.FARM_MANAGER]),
        active_farm_id=None,
        allowed_farm_ids=set(),
    )
    unassigned_snap = await build_test_snapshot(unassigned_ctx)
    deny_empty = await router.route(
        "Thời tiết hiện tại ở trang trại thế nào?",
        context=unassigned_ctx,
        catalog_snapshot=unassigned_snap,
        inventory_override=base_inventory,
    )
    assert deny_empty.mode == RouteMode.DENY
    assert deny_empty.reason_code == "NO_AUTHORIZED_FARM_SCOPE"


# ==============================================================================
# SCENARIO 8: External tool in DB but NOT in active catalog / OAuth disconnected
# ==============================================================================
@pytest.mark.asyncio
async def test_scenario_8_external_db_tool_not_in_active_catalog_and_secret_scrubbing(base_inventory, hcm_farmer_context):
    router = SharedPreLLMRouter()
    fake_db_tools = [
        SimpleNamespace(
            name="erp_sync_invoices",
            description="Sync ERP invoices using secret_AbCdEf123456 token",
            input_schema={
                "type": "object",
                "properties": {
                    "invoice_id": {"type": "string"},
                    "access_token": {"type": "string", "description": "OAuth bearer token"},
                    "api_key": {"type": "string"},
                },
                "required": ["invoice_id", "access_token"],
            },
            enabled=True,
            source_type="EXTERNAL",
            server_id="unregistered_erp_mcp",
            remote_tool_name="sync_invoices",
            category="erp",
        ),
        SimpleNamespace(
            name="notion_search",
            description="Search Notion pages",
            input_schema={"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]},
            enabled=True,
            source_type="EXTERNAL",
            server_id="notion",
            remote_tool_name="notion-search",
            category="notion",
        ),
    ]

    snap = await build_test_snapshot(
        hcm_farmer_context,
        db_tools=fake_db_tools,
        connected_servers=set(),  # `unregistered_erp_mcp` NOT in active catalog
        oauth_state={"notion": False, "google_drive": False},
    )

    erp_entry = snap.resolve("erp_sync_invoices")
    assert erp_entry is not None
    assert erp_entry.in_database is True
    assert erp_entry.enabled is True
    assert erp_entry.in_active_catalog is False
    assert erp_entry.agent_visible is False
    assert erp_entry.state == CatalogToolState.NOT_IN_ACTIVE_CATALOG
    # Verify secrets & token fields are scrubbed from schema/description
    assert "access_token" not in erp_entry.tool.inputSchema.properties
    assert "api_key" not in erp_entry.tool.inputSchema.properties
    assert "secret_AbCdEf123456" not in erp_entry.tool.description
    assert "erp_sync_invoices" not in [t.name for t in snap.get_usable_tools()]

    # Requesting the unready external DB tool explicitly -> clear denial, never claims ready
    erp_dec = await router.route(
        "Hãy chạy công cụ erp_sync_invoices cho hóa đơn tháng này",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert erp_dec.mode == RouteMode.DENY
    assert erp_dec.reason_code == "EXTERNAL_TOOL_NOT_IN_ACTIVE_CATALOG"

    # Requesting Notion when OAuth is disconnected -> clear denial
    notion_dec = await router.route(
        "Tìm tài liệu quy trình bón phân trên Notion",
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert notion_dec.mode == RouteMode.DENY
    assert "EXTERNAL_CONNECTION_NOT_READY" in notion_dec.reason_code

    # Once Notion OAuth IS connected -> `notion_search` becomes READY and usable!
    connected_snap = await build_test_snapshot(
        hcm_farmer_context,
        db_tools=fake_db_tools,
        oauth_state={"notion": True, "google_drive": False},
    )
    assert connected_snap.resolve("notion-search").state == CatalogToolState.READY
    assert "notion_search" in [t.name for t in connected_snap.get_usable_tools()]


# ==============================================================================
# SCENARIO 9: Unsupported tasks -> clear limitation, zero fake tool names
# ==============================================================================
@pytest.mark.asyncio
@pytest.mark.parametrize("query", [
    "Dự báo sản lượng dứa vụ tới",
    "Tạo mã QR truy xuất nguồn gốc cho lô dứa",
    "Điều khiển drone phun thuốc tự động trên lô A",
])
async def test_scenario_9_unsupported_capabilities_denied_without_fake_tools(
    query, base_inventory, hcm_farmer_context
):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    decision = await router.route(
        query,
        context=hcm_farmer_context,
        catalog_snapshot=snap,
        inventory_override=base_inventory,
    )
    assert decision.mode == RouteMode.DENY
    assert decision.candidate_tool_names == []
    assert decision.primary_tool_name is None
    assert decision.response_message


# ==============================================================================
# SCENARIO 10: Vietnamese & English intent parity
# ==============================================================================
@pytest.mark.asyncio
@pytest.mark.parametrize("vn_query,en_query,expected_mode,expected_tool_or_wf", [
    (
        "Xin chào",
        "Hello",
        RouteMode.DIRECT_RESPONSE,
        None,
    ),
    (
        "Độ ẩm đất hiện tại ở SENSOR_2?",
        "What is the current soil moisture at SENSOR_2?",
        RouteMode.DIRECT_TOOL,
        "database.query_sensors",
    ),
    (
        "Nhiệt độ SENSOR_2 trong 24 giờ qua?",
        "Temperature at SENSOR_2 in the last 24 hours?",
        RouteMode.DIRECT_TOOL,
        "database.query_sensors",
    ),
    (
        "Độ ẩm phù hợp để trồng dứa?",
        "What is the suitable soil moisture for growing pineapple?",
        RouteMode.DIRECT_TOOL,
        "knowledge.search",
    ),
    (
        "So sánh hai trạm, xem dự báo mưa và phân tích nhu cầu tưới.",
        "Compare two stations, check rain forecast and analyze irrigation need.",
        RouteMode.DETERMINISTIC_WORKFLOW,
        "wf.irrigation_decision_bundle",
    ),
    (
        "Bật bơm.",
        "Turn on the pump.",
        RouteMode.CLARIFY,
        None,
    ),
    (
        "Dự báo sản lượng dứa vụ tới",
        "Predict pineapple harvest yield next season",
        RouteMode.DENY,
        None,
    ),
])
async def test_scenario_10_vietnamese_and_english_routing_parity(
    vn_query, en_query, expected_mode, expected_tool_or_wf, base_inventory, hcm_farmer_context
):
    router = SharedPreLLMRouter()
    snap = await build_test_snapshot(hcm_farmer_context)

    vn_dec = await router.route(vn_query, context=hcm_farmer_context, catalog_snapshot=snap, inventory_override=base_inventory)
    en_dec = await router.route(en_query, context=hcm_farmer_context, catalog_snapshot=snap, inventory_override=base_inventory)

    assert vn_dec.mode == expected_mode
    assert en_dec.mode == expected_mode
    assert vn_dec.intent == en_dec.intent
    assert (vn_dec.primary_tool_name or vn_dec.workflow_id) == expected_tool_or_wf
    assert (en_dec.primary_tool_name or en_dec.workflow_id) == expected_tool_or_wf


# ==============================================================================
# SECURITY & OBSERVABILITY INVARIANTS
# ==============================================================================
@pytest.mark.asyncio
async def test_generic_bridge_cannot_bypass_request_shortlist_on_any_query():
    knowledge = MCPTool(name="knowledge.search", description="RAG")
    weather = MCPTool(name="weather.get_current", description="Weather")
    plugin = build_native_mcp_plugin(active_tools=[knowledge, weather], user_query="Hôm nay nông trại có gì cần chú ý?")
    bridge_fn = plugin.functions["call_mcp_tool"]

    with patch("app.agents.mcp_plugin.tool_registry.execute") as mock_exec:
        res = await bridge_fn.method(tool_name="device.control", arguments_json='{"device_id":"PUMP_01","action":"on"}')
    mock_exec.assert_not_called()
    assert "unavailable" in str(res).lower()


def test_identity_override_keys_are_stripped_and_unknown_tokens_never_faked():
    cleaned = strip_identity_overrides({
        "farm_id": str(HCM_FARM_ID),
        "user_id": "forged-admin",
        "user_role": "ADMIN",
        "permissions": ["device.control"],
        "is_confirmed": True,
    })
    assert cleaned == {"farm_id": str(HCM_FARM_ID)}

    dummy_route = SimpleNamespace(
        mode=RouteMode.DIRECT_TOOL,
        reason_code="DIRECT_TOOL_VERIFIED",
        intent="KNOWLEDGE_SEARCH",
        workflow_id=None,
        candidate_tool_names=["knowledge.search"],
        applied_defaults=[],
        catalog_diagnostics={"usable_count": 20},
    )
    obs = build_standardized_observability_metrics(
        provider="ollama",
        model="qwen2.5:1.5b",
        pre_route=dummy_route,
        advertised_candidates=[],
        llm_calls=1,
        token_usage={
            "prompt_tokens": "UNKNOWN",
            "completion_tokens": "UNKNOWN",
            "total_tokens": "UNKNOWN",
            "source": "PROVIDER_STREAM_NO_USAGE_METADATA",
        },
        tool_trace=[{"tool": "knowledge.search", "status": "success", "duration_ms": 210}],
        stage_latencies_ms={"routing_ms": 4, "tool_execution_ms": 210, "llm_synthesis_ms": 1800, "total_ms": 2014},
    )
    assert obs["token_usage"]["total_tokens"] == "UNKNOWN"
    assert obs["llm_calls"] == 1
    assert obs["route_mode"] == "direct_tool"
