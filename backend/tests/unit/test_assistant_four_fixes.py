"""
Regression & Integration Tests for the 4 AI Assistant Fixes:
1. POST /api/v1/chat/actions/select 200 OK for pump history selection (including sensor_node telemetry channels & RBAC).
2. Weather tools (`weather.get_current` & `weather.get_forecast`) operation_kind, routing, shortlist & execution.
3. Report generation (`report.generate` for markdown / pdf / excel) + `/api/v1/reports/download/{filename}` ownership & integrity.
4. Multi-step grounded advisory turn: "Xem các thông số nông trại hiện tại, khi nào tôi cần tưới cây / bón phân".
"""

import asyncio
from datetime import datetime, timezone
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from fastapi import HTTPException
import pytest

from app.agents.action_contract import current_action_contract
from app.agents.completion_contract import required_outcome, satisfies
from app.agents.operational_requests import resolve_target
from app.agents.qwen_loop import QwenTurn, decompose_request_parts
from app.agents.unified_router import DeviceInventoryRecord, FarmDeviceInventory, FarmInventoryRecord
from app.api.v1.chat import SelectionRequest, select_chat_target
from app.api.v1.reports import download_chat_report_artifact
from app.citations.provenance import begin as begin_provenance, capture as provenance_capture, finish as finish_provenance
from app.core.permissions import ROLE_PERMISSIONS
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import ToolRegistry, tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.mcp.tools import register_all_tools
from app.models.enums import UserRole


# ==============================================================================
# 1. PUMP HISTORY SELECTION (`/api/v1/chat/actions/select`)
# ==============================================================================

@pytest.mark.asyncio
async def test_select_chat_target_pump_history_on_sensor_node_returns_200_and_renders_history(monkeypatch):
    """
    Reproduces the exact 403 bug:
    - Farm has 2 `sensor_node` stations whose pump capability comes from ThingsBoard telemetry (`discover_channels`).
    - Initial `resolve_target` creates a `selection` pending action.
    - Calling `select_chat_target` loads fresh inventory (where `pump_channels=()`), must run
      `prepare_history_inventory`, execute `pump.get_history`, and return 200 EXECUTED with full history.
    """
    register_all_tools()
    farm_id = uuid4()
    dev_a, dev_b = uuid4(), uuid4()
    tb_a, tb_b = str(uuid4()), str(uuid4())
    user_id = uuid4()
    session_id = str(uuid4())

    user = NS(id=user_id, role=UserRole.FARMER, farm_id=farm_id, is_active=True)
    ctx = ToolExecutionContext(
        user_id=user_id,
        user_role="FARMER",
        permissions=ROLE_PERMISSIONS[UserRole.FARMER],
        allowed_farm_ids={farm_id},
        active_farm_id=farm_id,
        conversation_id=session_id,
        request_id=str(uuid4()),
    )

    channels = ({"id": "pump", "label": "Bơm tưới", "keys": ["pump"]},)
    enriched_inv = FarmDeviceInventory(
        farms=[FarmInventoryRecord(id=farm_id, name="Nông trại Dứa MD2")],
        devices=[
            DeviceInventoryRecord(id=dev_a, farm_id=farm_id, name="Trạm DATA", device_type="sensor_node", tb_id=tb_a, pump_channels=channels),
            DeviceInventoryRecord(id=dev_b, farm_id=farm_id, name="Trạm SENSOR_2", device_type="sensor_node", tb_id=tb_b, pump_channels=channels),
        ],
    )
    tok = current_tool_context.set(ctx)
    try:
        _, card, err = resolve_target("pump.get_history", {"days": 7}, ctx, enriched_inv, "Xem lịch sử bơm 7 ngày qua", require_selection=True)
    finally:
        current_tool_context.reset(tok)

    assert err is None and card is not None and card["kind"] == "selection"

    # Fresh DB inventory on `/actions/select` has raw `pump_channels=()` before `prepare_history_inventory`
    raw_db_inv = FarmDeviceInventory(
        farms=[FarmInventoryRecord(id=farm_id, name="Nông trại Dứa MD2")],
        devices=[
            DeviceInventoryRecord(id=dev_a, farm_id=farm_id, name="Trạm DATA", device_type="sensor_node", tb_id=tb_a, pump_channels=()),
            DeviceInventoryRecord(id=dev_b, farm_id=farm_id, name="Trạm SENSOR_2", device_type="sensor_node", tb_id=tb_b, pump_channels=()),
        ],
    )
    monkeypatch.setattr("app.agents.unified_router.EntityVerifier.load_inventory", AsyncMock(return_value=raw_db_inv))
    monkeypatch.setattr("app.services.pump_sources.discover_channels", AsyncMock(return_value=[{"id": "pump", "label": "Bơm tưới", "keys": ["pump"]}]))

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    fake_history_result = MCPToolResult.json_result({
        "farm_id": str(farm_id),
        "farm_name": "Nông trại Dứa MD2",
        "device_id": str(dev_b),
        "device_name": "Trạm SENSOR_2",
        "channel_id": "pump",
        "days_queried": 7,
        "start_ts": now_ms - 7 * 86400000,
        "end_ts": now_ms,
        "sample_count": 4,
        "total_records": 2,
        "initial_observation": {"timestamp": now_ms - 3600000 * 5, "state": "OFF"},
        "latest_observation": {"timestamp": now_ms - 1800000, "state": "OFF", "in_requested_window": True},
        "history": [
            {"timestamp": now_ms - 3600000 * 2, "state": "ON"},
            {"timestamp": now_ms - 1800000, "state": "OFF"},
        ],
        "provenance": {"data_origin": "OBSERVED_TELEMETRY", "source": "thingsboard"},
    })
    exec_mock = AsyncMock(return_value=fake_history_result)
    monkeypatch.setattr(tool_registry, "execute", exec_mock)

    mock_db = AsyncMock()
    req = SelectionRequest(
        action_id=card["action_id"],
        choice_id=str(dev_b),
        session_id=session_id,
        selected_farm_id=str(farm_id),
    )
    resp = await select_chat_target(req, current_user=user, db=mock_db)
    assert resp["status"] == "EXECUTED"
    assert "Lịch sử trạng thái bơm" in resp["message"]
    assert "Trạm SENSOR_2" in resp["message"]
    assert exec_mock.await_count == 1
    called_tool, called_args = exec_mock.await_args.args[:2]
    assert called_tool == "pump.get_history"
    assert called_args["device_id"] == str(dev_b)
    assert called_args["channel_id"] == "pump"


@pytest.mark.asyncio
async def test_select_chat_target_blocks_foreign_user_with_403():
    """Different user attempting to consume another user's selection action must still receive 403."""
    farm_id = uuid4()
    owner = NS(id=uuid4(), role=UserRole.FARMER, farm_id=farm_id, is_active=True)
    attacker = NS(id=uuid4(), role=UserRole.FARMER, farm_id=farm_id, is_active=True)
    session_id = str(uuid4())
    ctx = ToolExecutionContext(
        user_id=owner.id,
        user_role="FARMER",
        permissions=ROLE_PERMISSIONS[UserRole.FARMER],
        allowed_farm_ids={farm_id},
        active_farm_id=farm_id,
        conversation_id=session_id,
        request_id=str(uuid4()),
    )
    inv = FarmDeviceInventory(
        farms=[FarmInventoryRecord(id=farm_id, name="Farm")],
        devices=[
            DeviceInventoryRecord(id=uuid4(), farm_id=farm_id, name="Bơm 1", device_type="pump", tb_id=str(uuid4())),
            DeviceInventoryRecord(id=uuid4(), farm_id=farm_id, name="Bơm 2", device_type="pump", tb_id=str(uuid4())),
        ],
    )
    tok = current_tool_context.set(ctx)
    try:
        _, card, _ = resolve_target("pump.get_history", {"days": 7}, ctx, inv, "Xem lịch sử bơm", require_selection=True)
    finally:
        current_tool_context.reset(tok)

    with pytest.raises(HTTPException) as exc_info:
        await select_chat_target(
            SelectionRequest(action_id=card["action_id"], choice_id=card["choices"][0]["id"], session_id=session_id),
            current_user=attacker,
            db=AsyncMock(),
        )
    assert exc_info.value.status_code == 403


# ==============================================================================
# 2. WEATHER TOOLS (`weather.get_current` & `weather.get_forecast`)
# ==============================================================================

def test_weather_tools_operation_kind_and_contract_acceptance():
    """Ensure duplicate-key bug is gone: weather tools preserve distinct operation_kinds accepted by ActionContract."""
    register_all_tools()
    cur_tool = tool_registry.get_tool("weather.get_current")
    fc_tool = tool_registry.get_tool("weather.get_forecast")
    assert cur_tool is not None and cur_tool.operation_kind == "weather_current"
    assert fc_tool is not None and fc_tool.operation_kind == "weather_forecast"

    for q_cur in ("Thời tiết hiện tại ở nông trại thế nào?", "Thời tiết hôm nay ra sao?"):
        c_cur = current_action_contract([q_cur])
        assert c_cur.accepts(cur_tool.operation_kind) is True
        assert required_outcome(q_cur) == "weather_current"
        assert satisfies(q_cur, cur_tool.operation_kind, {"temperature": 29.5, "source": "open-meteo"}) is True

    for q_fc in ("Dự báo thời tiết 5 ngày tới", "Thời tiết ngày mai thế nào?", "Thời tiết vài ngày tới có mưa không?"):
        c_fc = current_action_contract([q_fc])
        assert c_fc.accepts(fc_tool.operation_kind) is True
        assert required_outcome(q_fc) == "weather_forecast"
        assert satisfies(q_fc, fc_tool.operation_kind, {"forecast": [{"day": "2026-12-16"}], "coverage": {"complete": True}}) is True


@pytest.mark.asyncio
async def test_weather_model_turn_executes_current_and_tomorrow_forecast(monkeypatch):
    """End-to-end ModelTurn calls weather.get_current and weather.get_forecast with farm GPS context."""
    register_all_tools()
    farm_id = uuid4()
    ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role="FARMER",
        permissions=ROLE_PERMISSIONS[UserRole.FARMER],
        allowed_farm_ids={farm_id},
        active_farm_id=farm_id,
        conversation_id=str(uuid4()),
        request_id=str(uuid4()),
    )
    inv = FarmDeviceInventory(
        farms=[FarmInventoryRecord(id=farm_id, name="Vườn Dứa Củ Chi", location="Củ Chi", latitude=10.97, longitude=106.49)],
        devices=[],
    )
    execution = NS(
        identity=NS(request_id=ctx.request_id, conversation_id=ctx.conversation_id, user_id=ctx.user_id),
        farm_context=NS(inventory=inv, active_farm_name="Vườn Dứa Củ Chi", location="Củ Chi", latitude=10.97, longitude=106.49, area_m2=10000, crop_type="pineapple", stations=[], actuators=[]),
    )

    calls = []
    reg = ToolRegistry()
    reg.register(
        "weather.get_current",
        "Thời tiết hiện tại",
        AsyncMock(side_effect=lambda **kw: (calls.append(("weather.get_current", kw)), MCPToolResult.json_result({
            "farm_id": str(farm_id),
            "farm_name": "Vườn Dứa Củ Chi",
            "temperature": 30.4,
            "humidity": 68,
            "rainfall": 0.0,
            "wind_speed": 9.2,
            "condition": "Trời quang",
            "observed_at": "2026-12-15T13:30",
            "timezone": "Asia/Ho_Chi_Minh",
            "source": "open-meteo",
        }))[1]),
        input_schema=tool_registry.get_tool("weather.get_current").inputSchema,
        operation_kind="weather_current",
        category="weather",
    )
    reg.register(
        "weather.get_forecast",
        "Dự báo thời tiết",
        AsyncMock(side_effect=lambda **kw: (calls.append(("weather.get_forecast", kw)), MCPToolResult.json_result({
            "farm_id": str(farm_id),
            "farm_name": "Vườn Dứa Củ Chi",
            "granularity": "daily",
            "timezone": "Asia/Ho_Chi_Minh",
            "source": "open-meteo",
            "forecast": [
                {"datetime": "2026-12-15", "temp_min": 24.0, "temp_max": 31.5, "rain_mm": 0.0, "condition": "Ít mây"},
                {"datetime": "2026-12-16", "temp_min": 23.5, "temp_max": 30.2, "rain_mm": 4.2, "condition": "Mưa rào nhẹ"},
            ],
            "coverage": {"requested": kw.get("days", 2), "returned": 2, "complete": True},
        }))[1]),
        input_schema=tool_registry.get_tool("weather.get_forecast").inputSchema,
        operation_kind="weather_forecast",
        category="weather",
    )
    reg.get_catalog_snapshot = AsyncMock(side_effect=lambda context: NS(get_usable_tools=lambda: reg.list_tools()))

    monkeypatch.setenv("SKIP_DB_LOGGING", "1")
    monkeypatch.setattr("app.agents.qwen_loop.tool_registry", reg)
    monkeypatch.setattr(
        "app.mcp.core.operational_policy.load_target",
        AsyncMock(return_value=(NS(id=farm_id, name="Vườn Dứa MD2 Tân Phước", latitude=10.48, longitude=106.23), None)),
    )
    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(side_effect=lambda query, context, top_k, all_tools: (all_tools[:top_k], {"retrieval_method": "test"})),
    )

    tok = current_tool_context.set(ctx)
    try:
        # 1) Current weather query
        svc1 = NS(get_chat_message_content=AsyncMock(side_effect=[
            NS(content=json.dumps({"action": "call_tool", "tool_name": "weather.get_current", "arguments": {}})),
        ]))
        agent = NS(settings=NS(qwen_tool_selection_num_ctx=8192, qwen_tool_selection_timeout=5), kernel=MagicMock(), _stop_events={})
        t1 = QwenTurn(agent, svc1, execution, "Thời tiết hiện tại tại nông trại thế nào?", asyncio.Event())
        out1 = await t1.run()
        assert t1.state.reason == "ANSWER"
        assert "30.4°C" in out1 and "open-meteo" in out1

        # 2) Tomorrow weather query without the word 'dự báo' -> calls weather.get_forecast with days >= 2
        svc2 = NS(get_chat_message_content=AsyncMock(side_effect=[
            NS(content=json.dumps({"action": "call_tool", "tool_name": "weather.get_forecast", "arguments": {}})),
        ]))
        t2 = QwenTurn(agent, svc2, execution, "Thời tiết ngày mai ở nông trại thế nào?", asyncio.Event())
        out2 = await t2.run()
        assert t2.state.reason == "ANSWER"
        assert "2026-12-16" in out2 and "4.2" in out2
        assert calls[-1][0] == "weather.get_forecast"
        assert calls[-1][1]["days"] >= 2
    finally:
        current_tool_context.reset(tok)


# ==============================================================================
# 3. REPORT GENERATION (`report.generate`) + DOWNLOAD ENDPOINT
# ==============================================================================

@pytest.mark.asyncio
@pytest.mark.parametrize("fmt,expected_ext,magic_prefix", [
    ("markdown", ".md", b"# "),
    ("pdf", ".pdf", b"%PDF-"),
    ("excel", ".xlsx", b"PK"),
])
async def test_report_generate_all_formats_and_download_endpoint(tmp_path, monkeypatch, fmt, expected_ext, magic_prefix):
    """Verify report.generate creates valid Markdown, PDF, and Excel files and /reports/download enforces ownership."""
    from app.mcp.tools.filesystem_tool import generate_report

    register_all_tools()
    rep_tool = tool_registry.get_tool("report.generate")
    assert rep_tool is not None and rep_tool.operation_kind == "report_create"

    monkeypatch.setenv("REPORTS_DIR", str(tmp_path / "reports"))
    owner_id = uuid4()
    other_id = uuid4()
    farm_id = uuid4()
    ctx = ToolExecutionContext(
        user_id=owner_id,
        user_role="FARM_MANAGER",
        permissions=ROLE_PERMISSIONS[UserRole.FARM_MANAGER],
        allowed_farm_ids={farm_id},
        active_farm_id=farm_id,
        conversation_id=str(uuid4()),
        request_id=str(uuid4()),
    )

    # Simulate an earlier grounded sensor provenance receipt in the same turn
    prior_exec_id = "exec_sensor_001"
    ctx._turn_provenance[prior_exec_id] = {
        "request_id": ctx.request_id,
        "execution_id": prior_exec_id,
        "scope": {"farm_id": str(farm_id)},
        "data_sources": [{
            "source_id": "src_tb_01",
            "source_type": "provider_result",
            "label": "ThingsBoard Telemetry",
            "provider": "thingsboard",
            "data_mode": "unspecified",
            "state": "reported",
            "verification": "producer_reported",
            "scope": {"farm_id": str(farm_id)},
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "fields": [{"parameter": "soil_moisture", "value": 29.4}],
            "limitations": [],
        }],
        "references": [],
    }
    ctx._report_source_execution_ids = [prior_exec_id]

    md_table = (
        "## Tổng hợp số đo thực tế\n\n"
        "| Thông số | Giá trị | Trạng thái |\n"
        "| --- | --- | --- |\n"
        "| Độ ẩm đất | 29.4% | Đủ ẩm |\n"
        "| Độ pH đất | 5.10 | Tối ưu |\n"
    )

    tok = current_tool_context.set(ctx)
    try:
        active_p, cap_tok = begin_provenance("report.generate", {"title": "Báo cáo Vận hành Dứa MD2", "report_format": fmt}, ctx, "tc_rep_1")
        try:
            res = await generate_report(
                title="Báo cáo Vận hành Dứa MD2",
                content_markdown=md_table,
                report_format=fmt,
                summary="Độ ẩm và pH đất ổn định.",
            )
            finish_provenance(active_p, res)
        finally:
            provenance_capture.reset(cap_tok)
    finally:
        current_tool_context.reset(tok)

    assert not res.isError
    payload = json.loads(res.content[0]["text"])
    assert payload["status"] == "success"
    assert payload["format"] == fmt
    assert payload["filename"].endswith(expected_ext)
    assert payload["download_url"] == f"/api/v1/reports/download/{payload['filename']}"
    assert satisfies("Xuất báo cáo vận hành", rep_tool.operation_kind, payload) is True
    assert any(s["source_id"] == "src_tb_01" for s in res.provenance["data_sources"])

    # Owner download -> 200 OK with valid binary magic header
    dl_resp = await download_chat_report_artifact(payload["filename"], current_user=NS(id=owner_id))
    assert dl_resp.status_code == 200
    assert dl_resp.body.startswith(magic_prefix)
    assert expected_ext in dl_resp.headers["Content-Disposition"]

    # Non-owner download -> 403 Forbidden
    with pytest.raises(HTTPException) as forbidden_exc:
        await download_chat_report_artifact(payload["filename"], current_user=NS(id=other_id))
    assert forbidden_exc.value.status_code == 403

    # Unknown filename -> 404 Not Found
    with pytest.raises(HTTPException) as missing_exc:
        await download_chat_report_artifact("a" * 64 + expected_ext, current_user=NS(id=owner_id))
    assert missing_exc.value.status_code == 404


# ==============================================================================
# 4. MULTI-STEP GROUNDED ADVISORY TURN
# ==============================================================================

def test_decompose_request_parts_splits_compound_sensor_irrigation_fertilization_query():
    q = "Xem các thông số nông trại hiện tại, khi nào tôi cần tưới cây / bón phân"
    parts = decompose_request_parts(q)
    assert parts == [
        "Xem các thông số nông trại hiện tại",
        "khi nào tôi cần tưới cây",
        "khi nào tôi cần bón phân",
    ]
    contract = current_action_contract(parts)
    assert contract.accepts("sensor_read") is True
    assert contract.accepts("irrigation_analysis") is True
    assert contract.accepts("weather_forecast") is True
    assert contract.accepts("document_lookup") is True
    assert contract.accepts("pump_control") is False


@pytest.mark.asyncio
async def test_multistep_grounded_turn_sensors_fao56_and_kb_fertilization_synthesis(monkeypatch):
    """
    Full multi-step turn for:
    'Xem các thông số nông trại hiện tại, khi nào tôi cần tưới cây / bón phân'
    Must execute:
      1) database.query_sensors (with missing npk_p to verify no hallucinated value)
      2) irrigation.analyze_need (FAO-56 Dr vs RAW without stalling on pump flow-rate dialog)
      3) knowledge.search (MD2 fertilization schedule & thresholds)
    And render structured 3-part response with citations and zero actuation calls.
    """
    register_all_tools()
    farm_id = uuid4()
    ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role="FARMER",
        permissions=ROLE_PERMISSIONS[UserRole.FARMER],
        allowed_farm_ids={farm_id},
        active_farm_id=farm_id,
        conversation_id=str(uuid4()),
        request_id=str(uuid4()),
    )
    inv = FarmDeviceInventory(
        farms=[FarmInventoryRecord(id=farm_id, name="Vườn Dứa MD2 Tân Phước", location="Tiền Giang", latitude=10.48, longitude=106.23, area_m2=10000, crop_type="pineapple")],
        # 2026-12-19 (B1): the station's ThingsBoard id is the one its telemetry rows carry below.
        devices=[DeviceInventoryRecord(id=uuid4(), farm_id=farm_id, name="Trạm DATA", device_type="sensor_node", tb_id="tb-station-01")],
    )
    execution = NS(
        identity=NS(request_id=ctx.request_id, conversation_id=ctx.conversation_id, user_id=ctx.user_id),
        farm_context=NS(
            inventory=inv,
            active_farm_name="Vườn Dứa MD2 Tân Phước",
            location="Tiền Giang",
            latitude=10.48,
            longitude=106.23,
            area_m2=10000,
            crop_type="pineapple",
            stations=[],
            actuators=[],
        ),
    )

    now_iso = datetime.now(timezone.utc).isoformat()
    called_order = []

    reg = ToolRegistry()
    reg.register(
        "database.query_sensors",
        "Đọc thông số cảm biến hiện tại",
        AsyncMock(side_effect=lambda **kw: (called_order.append("database.query_sensors"), MCPToolResult.json_result({
            "query_timestamp": now_iso,
            "provenance": {"data_source": "thingsboard_live", "any_device_online": True, "freshness_threshold_seconds": 600},
            "data": [{
                "device_id": "tb-station-01",
                "station_name": "Trạm DATA",
                "is_online": True,
                "recorded_at": now_iso,
                "temperature": 29.5,
                "humidity": 72.0,
                "soil_temperature": 27.4,
                "soil_moisture": 28.6,
                "ph": 5.1,
                "ec": 620.0,
                "npk_n": 85.0,
                "npk_k": 140.0,
                # npk_p intentionally omitted to verify missing-sensor disclosure
            }],
        }))[1]),
        input_schema=tool_registry.get_tool("database.query_sensors").inputSchema,
        operation_kind="sensor_read",
        category="telemetry",
    )
    reg.register(
        "irrigation.analyze_need",
        "Phân tích cân bằng nước FAO-56",
        AsyncMock(side_effect=lambda **kw: (called_order.append("irrigation.analyze_need"), MCPToolResult.json_result({
            "farm_id": str(farm_id),
            "farm_name": "Vườn Dứa MD2 Tân Phước",
            "target_date": "2026-12-15",
            "calibration_status": "LITERATURE_DEFAULT",
            "recommendation": {
                "decision_status": "NO_IRRIGATION_NEEDED",
                "root_zone_depletion_mm": 12.4,
                "readily_available_water_mm": 21.0,
                "total_available_water_mm": 42.0,
                "recommended_depth_mm": 0.0,
                "rationale_vi": "Độ cạn kiệt nước tầng rễ Dr = 12.4 mm vẫn thấp hơn ngưỡng RAW = 21.0 mm.",
                "irrigation_quantity": {"volume_m3": None, "duration_minutes": None},
            },
            "latest_daily_water_balance": {
                "root_zone_depletion_dr_mm": 12.4,
                "raw_mm": 21.0,
                "taw_mm": 42.0,
                "etc_mm": 3.2,
            },
        }))[1]),
        input_schema=tool_registry.get_tool("irrigation.analyze_need").inputSchema,
        operation_kind="irrigation_analysis",
        category="irrigation",
    )
    doc_uuid = str(uuid4())
    kb_passage = (
        "Đối với giống dứa MD2, độ pH đất tối ưu nằm trong khoảng 4.5 đến 5.5. "
        "Phân đạm và kali được chia làm 4 đợt bón thúc theo giai đoạn sinh trưởng, "
        "chỉ bón phân gốc khi đất đủ ẩm và tránh bón ngay trước khi mưa lớn."
    )
    reg.register(
        "knowledge.search",
        "Tra cứu quy trình kỹ thuật canh tác dứa MD2",
        AsyncMock(side_effect=lambda **kw: (called_order.append("knowledge.search"), MCPToolResult.json_result({
            "status": "success",
            "has_sufficient_evidence": True,
            "documents": [{
                "id": doc_uuid,
                "document_id": doc_uuid,
                "source_title": "Quy trình kỹ thuật canh tác dứa MD2 chuẩn VietGAP",
                "metadata": {
                    "title": "Quy trình kỹ thuật canh tác dứa MD2 chuẩn VietGAP",
                    "section": "Bón phân và quản lý dinh dưỡng",
                    "page": 14,
                },
                "content": kb_passage,
                "source_url": f"/api/v1/knowledge/documents/{doc_uuid}/content",
            }],
        }))[1]),
        input_schema=tool_registry.get_tool("knowledge.search").inputSchema,
        operation_kind="document_lookup",
        category="research",
    )
    reg.get_catalog_snapshot = AsyncMock(side_effect=lambda context: NS(get_usable_tools=lambda: reg.list_tools()))

    monkeypatch.setenv("SKIP_DB_LOGGING", "1")
    monkeypatch.setattr("app.agents.qwen_loop.tool_registry", reg)
    monkeypatch.setattr(
        "app.mcp.core.operational_policy.load_target",
        AsyncMock(return_value=(NS(id=farm_id, name="Vườn Dứa MD2 Tân Phước", latitude=10.48, longitude=106.23), None)),
    )
    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(side_effect=lambda query, context, top_k, all_tools: (all_tools[:top_k], {"retrieval_method": "test"})),
    )

    # 3 tool-selection decisions + 1 grounded knowledge synthesis JSON response
    svc = NS(get_chat_message_content=AsyncMock(side_effect=[
        NS(content=json.dumps({"action": "call_tool", "tool_name": "database.query_sensors", "arguments": {}})),
        NS(content=json.dumps({"action": "call_tool", "tool_name": "irrigation.analyze_need", "arguments": {}})),
        NS(content=json.dumps({"action": "call_tool", "tool_name": "knowledge.search", "arguments": {"query": "quy trình bón phân dứa MD2"}})),
        NS(content=json.dumps({
            "action": "answer",
            "coverage": {"r1": ["e1"], "r2": ["e2"], "r3": ["e3"]},
        })),
        NS(content=json.dumps({
            "r3": {
                "statements": [
                    {
                        "text": "Đối với giống dứa MD2, độ pH đất tối ưu nằm trong khoảng 4.5 đến 5.5.",
                        "source_index": 1,
                    },
                    {
                        "text": "Phân đạm và kali cho dứa MD2 được chia làm 4 đợt bón thúc theo giai đoạn sinh trưởng, chỉ bón phân gốc khi đất đủ ẩm và tránh bón ngay trước khi mưa lớn.",
                        "source_index": 1,
                    },
                ]
            }
        }, ensure_ascii=False)),
    ]))
    agent = NS(settings=NS(qwen_tool_selection_num_ctx=8192, qwen_tool_selection_timeout=5), kernel=MagicMock(), _stop_events={})

    tok = current_tool_context.set(ctx)
    try:
        turn = QwenTurn(
            agent,
            svc,
            execution,
            "Xem các thông số nông trại hiện tại, khi nào tôi cần tưới cây / bón phân",
            asyncio.Event(),
        )
        final_md = await turn.run()
    finally:
        current_tool_context.reset(tok)

    assert called_order == ["database.query_sensors", "irrigation.analyze_need", "knowledge.search"]
    assert turn.interaction is None
    assert turn.state.reason == "ANSWER", (
        turn.state.reason,
        getattr(turn, "knowledge_synthesis_outcome", None),
        getattr(turn, "part_evidence", None),
        svc.get_chat_message_content.call_count,
    )

    # Section 1: Grounded sensor metrics + explicit missing-sensor disclosure
    assert "### 1. Tóm tắt thông số thực đo hiện tại" in final_md
    assert "29.5°C" in final_md
    assert "28.6%" in final_md
    assert "5.10" in final_md
    assert "Hàm lượng Lân (Photpho - P)" in final_md
    assert "thiếu dữ liệu thực đo" in final_md

    # Section 2: Irrigation recommendation with FAO-56 Dr vs RAW and next-irrigation timing
    assert "### 2. Khuyến nghị Tưới nước" in final_md
    assert "HIỆN TẠI CHƯA CẦN TƯỚI" in final_md
    assert "Dr = 12.40 mm" in final_md
    assert "RAW = 21.00 mm" in final_md
    assert "Khi nào cần tưới tiếp theo" in final_md

    # Section 3: Fertilization recommendation with pH/nutrient comparison + verified KB citation
    assert "### 3. Khuyến nghị Bón phân" in final_md
    assert "4 đợt bón thúc" in final_md
    assert "[1]" in final_md
    assert len(turn.citations) == 1
