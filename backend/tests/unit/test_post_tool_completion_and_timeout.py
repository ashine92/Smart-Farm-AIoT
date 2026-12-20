"""Behavioral tests for post-tool completion, shortlist handling, warning translation,
structured pump history formatting, partial timeout reporting, and WAITING_USER -> resume budget.
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import httpx
import pytest

from app.agents.operational_results import render_operation
from app.agents.qwen_loop import (
    QwenTurn,
    continue_pending,
    execute_pending_call,
    validate_pending_selection,
)
from app.agents.unified_router import DeviceInventoryRecord, FarmDeviceInventory, FarmInventoryRecord
from app.core.action_confirmation import get_pending_action
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.operational_policy import public_error, translate_data_warning, translate_data_warnings
from app.mcp.core.tool_registry import ToolRegistry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.mcp.tools.farm_tool import list_farms
from app.services.pump_history import observed_pump_history


REAL_HTTP_CLIENT = httpx.AsyncClient
FARM_HCM_ID = UUID("11497658-c7a1-43a8-a1f2-a973af70537a")
SENSOR_2_ID = UUID("71720c9a-c138-4a7c-9870-a87b58057648")
SENSOR_1_ID = UUID("71720c9a-c138-4a7c-9870-a87b58057641")
TB_SENSOR_2_ID = "c33db4c0-cbbb-11f1-8030-1df5d66d741d"


def proposal(name: str, args: dict | None = None, **kwargs) -> dict:
    return {"action": "call_tool", "tool_name": name, "arguments": args or {}, **kwargs}


def answer_decision(coverage: dict[str, list[str]]) -> dict:
    return {"action": "answer", "coverage": coverage}


@pytest.fixture
def turn_env(monkeypatch):
    ctx = ToolExecutionContext(
        user_id=uuid4(),
        user_role="ADMIN",
        permissions={"farm.view", "device.view", "telemetry.view", "weather.view"},
        allowed_farm_ids={FARM_HCM_ID},
        active_farm_id=FARM_HCM_ID,
        conversation_id=str(uuid4()),
        request_id=str(uuid4()),
    )
    token = current_tool_context.set(ctx)

    farm_obj = NS(
        id=FARM_HCM_ID,
        name="Nông trại Dứa HCM",
        location="TP.HCM",
        area_m2=15000,
        crop_type="Pineapple MD2",
        latitude=10.82,
        longitude=106.63,
        description="Nông trại thực nghiệm",
        devices=[],
    )
    sensor_2_dev = NS(
        id=SENSOR_2_ID,
        farm_id=FARM_HCM_ID,
        name="SENSOR_2",
        device_type="sensor_node",
        metadata_={"thingsboard_id": TB_SENSOR_2_ID, "pump_channels": [{"id": "pump", "label": "Bơm", "keys": ["pump"]}]},
    )
    sensor_1_dev = NS(
        id=SENSOR_1_ID,
        farm_id=FARM_HCM_ID,
        name="SENSOR_1",
        device_type="sensor_node",
        metadata_={"thingsboard_id": str(uuid4()), "pump_channels": [{"id": "pump", "label": "Bơm", "keys": ["pump"]}]},
    )
    inventory = FarmDeviceInventory(
        farms=[FarmInventoryRecord(FARM_HCM_ID, "Nông trại Dứa HCM")],
        devices=[
            DeviceInventoryRecord(
                SENSOR_1_ID,
                FARM_HCM_ID,
                "SENSOR_1",
                "sensor_node",
                sensor_1_dev.metadata_["thingsboard_id"],
                pump_channels=({"id": "pump", "label": "Bơm", "keys": ["pump"]},),
            ),
            DeviceInventoryRecord(
                SENSOR_2_ID,
                FARM_HCM_ID,
                "SENSOR_2",
                "sensor_node",
                TB_SENSOR_2_ID,
                pump_channels=({"id": "pump", "label": "Bơm", "keys": ["pump"]},),
            ),
        ],
    )
    execution = NS(
        identity=NS(request_id=ctx.request_id, conversation_id=ctx.conversation_id, user_id=ctx.user_id),
        farm_context=NS(inventory=inventory, active_farm_id=FARM_HCM_ID, formatted_profile=""),
        conversation_context=NS(db_history=[]),
        authorization=NS(role="ADMIN"),
        to_public_ui_summary=lambda: {"identity": {"request_id": ctx.request_id}},
    )

    registry = ToolRegistry()
    calls: list[tuple[str, dict]] = []

    def make_pump_payload(
        args: dict,
        *,
        status: str = "OK",
        sample_count: int = 8,
        history: list | None = None,
        gaps: list | None = None,
        warnings: list | None = None,
        truncated: bool = False,
        latest: dict | None = None,
        initial: dict | None = None,
    ) -> dict:
        start_ts = int(args.get("start_ts") or 1_762_000_000_000)
        end_ts = int(args.get("end_ts") or (start_ts + int(args.get("days", 30)) * 86_400_000))
        days_raw = round((end_ts - start_ts) / 86_400_000, 6)
        days_clean = int(round(days_raw)) if abs(days_raw - round(days_raw)) < 1e-6 else days_raw
        hist = (
            [
                {
                    "timestamp": start_ts + 3_600_000,
                    "observed_at": "2025-11-01T13:00:00+00:00",
                    "action": "on",
                    "state": "ON",
                    "key": "pump",
                    "is_transition": True,
                },
                {
                    "timestamp": start_ts + 5_400_000,
                    "observed_at": "2025-11-01T13:30:00+00:00",
                    "action": "off",
                    "state": "OFF",
                    "key": "pump",
                    "is_transition": True,
                },
            ]
            if history is None and status == "OK"
            else (history or [])
        )
        eff_gaps = [{"from_ts": start_ts + 5_400_000, "to_ts": end_ts - 3_600_000, "state_changed": False}] if gaps is None and status == "OK" else (gaps or [])
        eff_warnings = (
            ["TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS"]
            if warnings is None and eff_gaps
            else list(warnings or [])
        )
        if truncated and "HISTORY_TRUNCATED" not in eff_warnings:
            eff_warnings.append("HISTORY_TRUNCATED")
        return {
            "status": status,
            "farm_id": str(args.get("farm_id") or FARM_HCM_ID),
            "farm_name": "Nông trại Dứa HCM",
            "device_id": str(args.get("device_id") or SENSOR_2_ID),
            "device_name": "SENSOR_2" if str(args.get("device_id") or SENSOR_2_ID) == str(SENSOR_2_ID) else "SENSOR_1",
            "tb_device_id": TB_SENSOR_2_ID,
            "channel_id": args.get("channel_id") or "pump",
            "channel_label": "Bơm",
            "telemetry_keys": ["pump"],
            "start_ts": start_ts,
            "end_ts": end_ts,
            "days_queried": days_clean,
            "hours_queried": int(round((end_ts - start_ts) / 3_600_000)),
            "sample_count": sample_count if status == "OK" else 0,
            "total_records": len(hist),
            "initial_observation": (
                initial
                if initial is not None
                else (
                    {"timestamp": start_ts + 60_000, "state": "OFF", "is_transition": False}
                    if status == "OK"
                    else None
                )
            ),
            "latest_observation": (
                latest
                if latest is not None
                else (
                    {"timestamp": end_ts - 60_000, "state": "OFF", "in_requested_window": True}
                    if status == "OK"
                    else (
                        {"timestamp": start_ts - 86_400_000, "state": "OFF", "in_requested_window": False}
                        if status == "CURRENT_ONLY_NO_HISTORY"
                        else None
                    )
                )
            ),
            "history": hist,
            "gaps": eff_gaps,
            "warnings": eff_warnings,
            "coverage": {
                "query_complete": not truncated,
                "gaps_detected": bool(eff_gaps),
                "retention_verified": False if status != "OK" else True,
            },
            "pagination": {
                "pages": 1,
                "page_size": 500,
                "max_pages": 25,
                "truncated": truncated,
                "exhausted": not truncated,
            },
            "provenance": {
                "source": "thingsboard.timeseries",
                "data_origin": "OBSERVED_TELEMETRY",
                "is_simulated": False,
                "query_count": 3,
                "aggregation": "NONE",
                "retention_verified": False,
            },
        }

    pump_state = {"mode": "ok"}

    async def pump_history_handler(**kwargs) -> MCPToolResult:
        calls.append(("pump.get_history", dict(kwargs)))
        mode = pump_state["mode"]
        if mode == "timeout_error":
            return public_error("TELEMETRY_TIMEOUT")
        if mode == "unavailable_error":
            return public_error("TELEMETRY_SERVICE_UNAVAILABLE")
        if mode == "no_history":
            return MCPToolResult.json_result(make_pump_payload(kwargs, status="NO_HISTORY"))
        if mode == "current_only":
            return MCPToolResult.json_result(make_pump_payload(kwargs, status="CURRENT_ONLY_NO_HISTORY"))
        if mode == "truncated":
            return MCPToolResult.json_result(make_pump_payload(kwargs, status="OK", truncated=True))
        return MCPToolResult.json_result(make_pump_payload(kwargs, status="OK"))

    async def weather_current_handler(farm_id: str | None = None) -> MCPToolResult:
        calls.append(("weather.get_current", {"farm_id": farm_id}))
        return MCPToolResult.json_result(
            {
                "farm_name": "Nông trại Dứa HCM",
                "condition": "Nắng ráo",
                "temperature": 31.2,
                "humidity": 68,
                "rainfall": 0.0,
                "wind_speed": 9.4,
            }
        )

    async def farm_list_handler(limit: int = 50, offset: int = 0) -> MCPToolResult:
        calls.append(("farm.list", {"limit": limit, "offset": offset}))
        return await list_farms(limit=limit, offset=offset)

    registry.register(
        name="pump.get_history",
        description="Đọc lịch sử trạng thái bật/tắt bơm quan sát từ telemetry ThingsBoard.",
        handler=pump_history_handler,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string"},
                "device_id": {"type": "string"},
                "channel_id": {"type": "string"},
                "start_ts": {"type": "integer"},
                "end_ts": {"type": "integer"},
                "days": {"type": "integer", "default": 7},
                "hours": {"type": "integer"},
            },
            required=[],
        ),
        required_permission="telemetry.view",
        additional_search_text="lịch sử bơm bật tắt trạng thái pump history telemetry",
        tags=["pump", "history", "telemetry"],
    )
    registry.register(
        name="weather.get_current",
        description="Xem thời tiết hiện tại nhiệt độ độ ẩm lượng mưa của trang trại.",
        handler=weather_current_handler,
        input_schema=ToolInputSchema(properties={"farm_id": {"type": "string"}}, required=[]),
        required_permission="weather.view",
        additional_search_text="thời tiết hiện tại nhiệt độ mưa nắng weather current",
        tags=["weather", "climate"],
    )
    registry.register(
        name="farm.list",
        description="Liệt kê danh sách các trang trại được phép truy cập.",
        handler=farm_list_handler,
        input_schema=ToolInputSchema(
            properties={"limit": {"type": "integer", "default": 50}, "offset": {"type": "integer", "default": 0}},
            required=[],
        ),
        required_permission="farm.view",
        additional_search_text="liệt kê danh sách trang trại farm list",
        tags=["farm", "list"],
    )

    monkeypatch.setenv("SKIP_DB_LOGGING", "1")
    monkeypatch.setattr("app.agents.qwen_loop.tool_registry", registry)
    monkeypatch.setattr("app.mcp.core.tool_registry.tool_registry", registry)
    monkeypatch.setattr("app.services.pump_sources.prepare_history_inventory", AsyncMock(return_value=None))
    monkeypatch.setattr("app.agents.unified_router.EntityVerifier.load_inventory", AsyncMock(return_value=inventory))
    monkeypatch.setattr("app.agents.shared_orchestrator._persist_turn_message", AsyncMock())

    async def lexical_shortlist(query: str, context, top_k: int, all_tools: list):
        q_low = query.casefold()
        scored = []
        for idx, t in enumerate(all_tools):
            blob = " ".join([t.name, t.description, t.additional_search_text or "", " ".join(t.tags or [])]).casefold()
            overlap = sum(1 for tok in q_low.split() if len(tok) >= 2 and tok in blob)
            scored.append((overlap, -idx, t))
        scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
        return [item[2] for item in scored[:top_k]], {"retrieval_method": "bm25_test", "search_latency_ms": 2.5}

    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(side_effect=lexical_shortlist),
    )
    registry.get_catalog_snapshot = AsyncMock(
        side_effect=lambda context: NS(get_usable_tools=lambda: registry.list_tools())
    )

    service = NS(get_chat_message_content=AsyncMock())
    agent = NS(
        active_provider="ollama",
        _get_active_model_name=lambda: "qwen2.5:1.5b",
        settings=NS(
            qwen_tool_selection_num_ctx=8192,
            qwen_tool_selection_timeout=2,
            qwen_turn_timeout=300.0,
            qwen_decision_streaming=False,
            qwen_max_transient_retries=1,
        ),
        kernel=MagicMock(),
        _stop_events={},
    )

    def build_turn(decisions: list, query: str = "Xem lịch sử bật tắt của bơm trong 30 ngày qua.", **kwargs) -> QwenTurn:
        service.get_chat_message_content.side_effect = [
            d if isinstance(d, BaseException) else NS(content=json.dumps(d, ensure_ascii=False) if isinstance(d, dict) else str(d))
            for d in decisions
        ]
        return QwenTurn(agent, service, execution, query, asyncio.Event(), **kwargs)

    yield NS(
        ctx=ctx,
        farm=farm_obj,
        sensor_2=sensor_2_dev,
        inventory=inventory,
        execution=execution,
        registry=registry,
        calls=calls,
        pump_state=pump_state,
        make_pump_payload=make_pump_payload,
        service=service,
        agent=agent,
        build_turn=build_turn,
    )
    current_tool_context.reset(token)


# ---------------------------------------------------------------------------
# 1 & 5 & 10: Selection -> resume with telemetry gaps completes in 1 Qwen call
#             (no round-2 Qwen timeout, frozen 30-day window, user wait excluded)
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_pump_history_selection_resume_with_gaps_completes_without_round2_qwen_or_timeout(turn_env, monkeypatch):
    # Even if a second Qwen call would hang and time out (exact production bug!),
    # orchestration must NOT invoke Qwen after pump.get_history satisfies the 30-day history goal.
    async def second_call_would_timeout(**kwargs):
        await asyncio.sleep(10)

    call_idx = 0

    async def scripted_qwen(**kwargs):
        nonlocal call_idx
        call_idx += 1
        if call_idx == 1:
            return NS(content=json.dumps(proposal("pump.get_history", {"days": 30}, missing="device_id")))
        return await second_call_would_timeout(**kwargs)

    turn_env.service.get_chat_message_content.side_effect = scripted_qwen
    turn_env.agent.settings.qwen_tool_selection_timeout = 0.05

    turn = QwenTurn(
        turn_env.agent,
        turn_env.service,
        turn_env.execution,
        "Xem lịch sử bật tắt của bơm trong 30 ngày qua.",
        asyncio.Event(),
    )
    initial_text = await turn.run()
    assert turn.interaction is not None and turn.interaction["kind"] == "selection"
    assert turn.interaction["field"] == "device_id"
    assert "Vui lòng chọn đối tượng" in initial_text
    assert len(turn_env.calls) == 0
    assert call_idx == 1

    pending = get_pending_action(turn.interaction["action_id"])
    frozen_start = pending.arguments["start_ts"]
    frozen_end = pending.arguments["end_ts"]
    assert frozen_end - frozen_start == 30 * 86_400_000
    remaining_before_wait = turn.state.remaining
    active_before_wait = turn.active_duration_ms

    # Simulate 45 seconds of user think time before selecting SENSOR_2:
    # user idle wait must NOT consume active execution budget.
    turn.paused_at_monotonic -= 45.0

    selected_args = {**pending.arguments, "device_id": str(SENSOR_2_ID), "channel_id": "pump"}
    await validate_pending_selection(pending, selected_args)
    result = await execute_pending_call(
        pending,
        turn_env.registry.execute("pump.get_history", selected_args),
        args=selected_args,
    )
    continuation = await continue_pending(pending, result=result, args=selected_args)

    assert continuation is not None
    assert turn.state.reason == "ANSWER"
    assert continuation["metrics"]["stop_reason"] == "ANSWER"
    # Qwen called ONLY ONCE (round 1 before selection); 0 Qwen calls on resume!
    assert call_idx == 1
    assert turn.state.model_calls == 1
    # Tool executed ONLY ONCE with preserved 30-day window and selected target
    assert len(turn_env.calls) == 1
    exec_tool, exec_args = turn_env.calls[0]
    assert exec_tool == "pump.get_history"
    assert exec_args["farm_id"] == str(FARM_HCM_ID)
    assert exec_args["device_id"] == str(SENSOR_2_ID)
    assert exec_args["channel_id"] == "pump"
    assert (exec_args["start_ts"], exec_args["end_ts"]) == (frozen_start, frozen_end)

    # User wait time was recorded separately and excluded from active remaining budget
    assert turn.user_wait_ms >= 45_000
    # Assert budget accounting itself, independent of machine/DB latency. A
    # wall-clock <2s threshold falsely failed while still excluding all 45s.
    assert remaining_before_wait - turn.state.remaining == pytest.approx(
        (turn.active_duration_ms - active_before_wait) / 1000.0, abs=0.005)

    msg = continuation["message"]
    assert "Lịch sử trạng thái bơm" in msg
    assert "Nông trại Dứa HCM · SENSOR_2 · kênh `pump`" in msg
    assert "30 ngày" in msg and "30.0 ngày" not in msg
    assert "Đã hết thời gian xử lý" not in msg
    assert "Phần chưa hoàn thành" not in msg
    assert "TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS" not in msg

    # Trace keeps raw technical warning code in metadata and separates query completion vs source coverage
    ev_trace = next(t for t in continuation["trace"] if t["phase"] == "evidence")
    assert ev_trace["pagination_exhausted"] is True
    assert ev_trace["query_complete"] is True
    assert ev_trace["data_coverage_complete"] is False
    assert "TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS" in ev_trace["warnings"]


# ---------------------------------------------------------------------------
# 2: NO_HISTORY and CURRENT_ONLY_NO_HISTORY complete honestly without looping
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("history_mode", ["no_history", "current_only"])
async def test_no_history_and_current_only_complete_honestly_without_retrying(turn_env, history_mode):
    turn_env.pump_state["mode"] = history_mode
    # Single pump source -> direct execution without selection card
    turn_env.inventory.devices = [turn_env.inventory.devices[1]]
    turn = turn_env.build_turn(
        [proposal("pump.get_history", {"days": 30})],
        query="Xem lịch sử bật tắt của bơm trong 30 ngày qua.",
    )
    text = await turn.run()

    assert turn.state.reason == "ANSWER"
    assert turn.state.model_calls == 1
    assert len(turn_env.calls) == 1
    assert "Không có mẫu trạng thái hợp lệ trong khoảng yêu cầu (30 ngày)" in text
    assert "không thể kết luận bơm không hoạt động" in text
    assert "Chưa xác minh retention" in text
    if history_mode == "current_only":
        assert "ngoài khoảng truy vấn, không dùng thay lịch sử 30 ngày" in text
        assert "7 ngày" not in text
    assert "Đã hết thời gian xử lý" not in text


# ---------------------------------------------------------------------------
# 3: Truncated history (max_pages reached) discloses partial list & does not loop
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_truncated_pump_history_discloses_partial_list_and_stops_within_page_budget(turn_env):
    turn_env.pump_state["mode"] = "truncated"
    turn_env.inventory.devices = [turn_env.inventory.devices[1]]
    turn = turn_env.build_turn(
        [proposal("pump.get_history", {"days": 30})],
        query="Xem lịch sử bật tắt của bơm trong 30 ngày qua.",
    )
    text = await turn.run()

    assert turn.state.reason == "ANSWER"
    assert turn.state.model_calls == 1
    assert len(turn_env.calls) == 1
    assert "chưa phải danh sách đầy đủ" in text
    assert "HISTORY_TRUNCATED" not in text
    ev_trace = next(t for t in turn.state.trace if t["phase"] == "evidence")
    assert ev_trace["data_coverage_complete"] is False
    assert "HISTORY_TRUNCATED" in ev_trace["warnings"]


# ---------------------------------------------------------------------------
# 4: TELEMETRY_TIMEOUT / TELEMETRY_SERVICE_UNAVAILABLE never produce fake success
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("err_mode,expected_phrase", [
    ("timeout_error", "quá thời gian"),
    ("unavailable_error", "chưa sẵn sàng"),
])
async def test_telemetry_service_errors_report_failure_and_never_fake_success(turn_env, err_mode, expected_phrase):
    turn_env.pump_state["mode"] = err_mode
    turn_env.inventory.devices = [turn_env.inventory.devices[1]]
    turn = turn_env.build_turn(
        [
            proposal("pump.get_history", {"days": 30}),
            {"action": "cannot_complete", "missing": "Dịch vụ telemetry đang gặp sự cố"},
            {"action": "cannot_complete", "missing": "Dịch vụ telemetry đang gặp sự cố"},
        ],
        query="Xem lịch sử bật tắt của bơm trong 30 ngày qua.",
    )
    text = await turn.run()

    assert turn.state.reason != "ANSWER"
    assert turn.state.observations[0]["is_error"] is True
    assert expected_phrase in text.lower()
    assert "Phần chưa hoàn thành:" in text
    assert "Đọc được **" not in text


# ---------------------------------------------------------------------------
# 5: Top shortlist tool already completed does NOT re-execute and finishes cleanly
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_completed_tool_remaining_top_of_shortlist_never_reexecutes(turn_env, monkeypatch):
    turn_env.inventory.devices = [turn_env.inventory.devices[1]]
    # Force retrieval to ALWAYS return pump.get_history at #1 even on round 2
    pump_tool = turn_env.registry.get_tool("pump.get_history")
    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(return_value=([pump_tool], {"retrieval_method": "forced_top1"})),
    )
    # Round 1 sets an explicit missing note to force entering round 2, where Qwen stubbornly proposes pump.get_history again
    turn = turn_env.build_turn(
        [
            proposal("pump.get_history", {"days": 30}, missing="Kiểm tra lại kết quả lịch sử"),
            proposal("pump.get_history", {"days": 30}),
        ],
        query="Xem lịch sử bật tắt của bơm trong 30 ngày qua.",
    )
    text = await turn.run()

    assert turn.state.reason == "ANSWER"
    assert len(turn_env.calls) == 1
    assert "Lịch sử trạng thái bơm" in text
    assert "Phần chưa hoàn thành" not in text


# ---------------------------------------------------------------------------
# 6: Multi-part A -> B query drives round-2 retrieval from missing part B
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_multi_part_pump_history_then_weather_retrieves_missing_part_and_completes_both(turn_env):
    turn_env.inventory.devices = [turn_env.inventory.devices[1]]
    retrieval_queries: list[str] = []
    orig_shortlist = turn_env.registry.list_tools

    async def capture_shortlist(query: str, context, top_k: int, all_tools: list):
        retrieval_queries.append(query)
        # Verify round-2 pool excluded exhausted pump.get_history so weather.get_current cannot be crowded out
        if len(retrieval_queries) == 2:
            assert all(t.name != "pump.get_history" for t in all_tools)
        return all_tools[:top_k], {"retrieval_method": "bm25_capture"}

    with patch(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(side_effect=capture_shortlist),
    ):
        turn = turn_env.build_turn(
            [
                proposal("pump.get_history", {"days": 30}),
                proposal("weather.get_current", {}),
            ],
            query="Xem lịch sử bật tắt của bơm trong 30 ngày qua và xem thời tiết hiện tại.",
        )
        text = await turn.run()

    assert [name for name, _ in turn_env.calls] == ["pump.get_history", "weather.get_current"]
    assert turn.state.reason == "ANSWER"
    # Round-2 retrieval focused on the unsatisfied weather part, not repeating the satisfied pump history clause
    assert len(retrieval_queries) == 2
    assert "thời tiết" in retrieval_queries[1].casefold()
    assert "lịch sử bật tắt" not in retrieval_queries[1].casefold()
    assert "Lịch sử trạng thái bơm" in text
    assert "31.2°C" in text
    assert "Phần chưa hoàn thành" not in text


# ---------------------------------------------------------------------------
# 7: Partial completion + timeout preserves verified part A and reports ONLY missing part B
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_partial_completion_timeout_keeps_part_a_and_reports_only_missing_part_b(turn_env):
    turn_env.inventory.devices = [turn_env.inventory.devices[1]]
    call_num = 0

    async def step2_timeout(**kwargs):
        nonlocal call_num
        call_num += 1
        if call_num == 1:
            return NS(content=json.dumps(proposal("pump.get_history", {"days": 30})))
        await asyncio.sleep(5)

    turn_env.service.get_chat_message_content.side_effect = step2_timeout
    turn_env.agent.settings.qwen_tool_selection_timeout = 0.03

    full_query = "Xem lịch sử bật tắt của bơm trong 30 ngày qua và kiểm tra thời tiết hiện tại."
    turn = QwenTurn(
        turn_env.agent,
        turn_env.service,
        turn_env.execution,
        full_query,
        asyncio.Event(),
    )
    text = await turn.run()

    # Approved 2026-12-19: a timeout after part A is reported as ANSWER_PARTIAL (part A kept, part B named).
    assert turn.state.reason == "ANSWER_PARTIAL"
    assert [name for name, _ in turn_env.calls] == ["pump.get_history"]
    # Verified part A is preserved
    assert "### Lịch sử trạng thái bơm" in text
    # Timeout message reports ONLY missing part B, NEVER the full original prompt
    assert "hết thời gian" in text
    assert "Phần chưa xác minh được: kiểm tra thời tiết hiện tại." in text
    assert f"Phần chưa hoàn thành: {full_query}" not in text and f"Phần chưa xác minh được: {full_query}" not in text

    # After terminal finalization, late trace events cannot mutate trace or flip terminal reason
    trace_len_at_final = len(turn.state.trace)
    turn.trace("execution", tool="late.stray", status="returned")
    assert len(turn.state.trace) == trace_len_at_final


# ---------------------------------------------------------------------------
# 8 & 9: Centralized warning translation, Vietnam timezone table, and clean integer days
# ---------------------------------------------------------------------------
def test_pump_history_renderer_formats_vietnam_timestamps_clean_days_and_translates_all_warning_codes(turn_env):
    # 2026-11-10T00:00:00Z -> 10/11/2026 07:00:00 in Asia/Ho_Chi_Minh (+07:00)
    start_utc_ms = 1_762_732_800_000  # 2025-11-10 00:00:00 UTC -> 10/11/2025 07:00:00 VN
    end_utc_ms = start_utc_ms + 30 * 86_400_000  # 30 exact days -> 10/12/2025 07:00:00 VN
    payload = turn_env.make_pump_payload(
        {"start_ts": start_utc_ms, "end_ts": end_utc_ms, "days": 30},
        status="OK",
        sample_count=12,
        history=[
            {
                "timestamp": start_utc_ms + 3_600_000,  # 01:00:00 UTC -> 08:00:00 VN
                "observed_at": "2025-11-10T01:00:00+00:00",
                "action": "on",
                "state": "ON",
            },
            {
                "timestamp": None,  # Fallback to ISO string conversion -> 09:30:00 VN
                "observed_at": "2025-11-10T02:30:00+00:00",
                "action": "off",
                "state": "OFF",
            },
        ],
        warnings=[
            "TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS",
            "TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS",
            "CONFLICTING_ALIASES",
            "INVALID_SAMPLES_IGNORED",
            "CUSTOM_INTERNAL_CODE_XYZ",
        ],
    )
    rendered = render_operation("pump.get_history", MCPToolResult.json_result(payload))

    # Structured headings & target/window
    assert "### Lịch sử trạng thái bơm" in rendered
    assert "**Đối tượng:** Nông trại Dứa HCM · SENSOR_2 · kênh `pump`" in rendered
    assert "10/11/2025 07:00:00 – 10/12/2025 07:00:00, giờ Việt Nam (30 ngày)" in rendered
    assert "30.0 ngày" not in rendered

    # Markdown table with consistent Asia/Ho_Chi_Minh timestamps (no raw UTC ISO "+00:00")
    assert "| Thời điểm quan sát | Trạng thái |" in rendered
    assert "| 10/11/2025 08:00:00 | Bật |" in rendered
    assert "| 10/11/2025 09:30:00 | Tắt |" in rendered
    assert "+00:00" not in rendered
    assert "2025-11-10T" not in rendered

    # Zero raw internal warning codes in user text, and duplicate warnings are deduplicated
    for code in (
        "TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS",
        "CONFLICTING_ALIASES",
        "INVALID_SAMPLES_IGNORED",
        "CUSTOM_INTERNAL_CODE_XYZ",
        "HISTORY_TRUNCATED",
    ):
        assert code not in rendered

    gap_note = translate_data_warning("TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS")
    assert rendered.count(gap_note) == 1
    assert len(translate_data_warnings(["TELEMETRY_GAPS_NO_INFERRED_TRANSITIONS"] * 3)) == 1


@pytest.mark.asyncio
async def test_observed_pump_history_returns_integer_days_queried_for_exact_day_windows(turn_env, monkeypatch):
    transport = httpx.MockTransport(
        lambda req: httpx.Response(200, json={"pump": [{"ts": 1_762_732_801_000, "value": 0}]})
    )
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: REAL_HTTP_CLIENT(transport=transport, **kw))
    monkeypatch.setattr("app.services.pump_history.get_tb_token", AsyncMock(return_value="fixture"))

    start_ms = 1_762_732_800_000
    end_ms = start_ms + 30 * 86_400_000
    res = await observed_pump_history(
        turn_env.farm,
        turn_env.sensor_2,
        {"start_ts": start_ms, "end_ts": end_ms, "channel_id": "pump"},
    )
    assert res["days_queried"] == 30
    assert isinstance(res["days_queried"], int)


# ---------------------------------------------------------------------------
# 12: farm.list deterministic completion & renderer remain intact
# ---------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_farm_list_deterministic_completion_remains_regression_free(turn_env):
    @asynccontextmanager
    async def fake_db():
        yield MagicMock(commit=AsyncMock())

    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(return_value=[turn_env.farm])
        turn = turn_env.build_turn(
            [proposal("farm.list", {"limit": 10})],
            query="Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.",
        )
        text = await turn.run()

    assert turn.state.reason == "ANSWER"
    assert turn.state.model_calls == 1
    assert turn_env.calls == [("farm.list", {"limit": 10, "offset": 0})]
    assert "Nông trại Dứa HCM" in text
    assert str(FARM_HCM_ID) in text
