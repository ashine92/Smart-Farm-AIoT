"""Regression tests for MCP loop prevention, canonical dedup, retry/pagination policy, RBAC, and trace events."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

from app.agents.qwen_loop import (
    QwenTurn,
    normalize_canonical_call,
    stream_qwen_turn,
)
from app.agents.unified_router import DeviceInventoryRecord, FarmDeviceInventory, FarmInventoryRecord
from app.citations.manager import unpack_stream_chunk
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import ToolRegistry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.mcp.tools.farm_tool import get_farm, list_farms


FARM_IDS = [UUID(f"22497658-c7a1-43a8-a1f2-a973af7053{i:02d}") for i in range(15)]


def make_farm_obj(i: int):
    return NS(
        id=FARM_IDS[i],
        name=f"Trang trại Dứa MD2 #{i + 1}",
        location=f"Khu {i + 1}, Tây Ninh",
        area_m2=10000 + i * 500,
        crop_type="Pineapple MD2",
        latitude=11.3 + i * 0.01,
        longitude=106.1 + i * 0.01,
        description=f"Mô tả khu {i + 1}",
        devices=[],
    )


def proposal(name: str, args: dict | None = None, **kwargs) -> dict:
    return {"action": "call_tool", "tool_name": name, "arguments": args or {}, **kwargs}


def answer_decision(coverage: dict[str, list[str]]) -> dict:
    return {"action": "answer", "coverage": coverage}


@pytest.fixture
def qwen_env(monkeypatch):
    user_id = uuid4()
    ctx = ToolExecutionContext(
        user_id=user_id,
        user_role="FARMER",
        permissions={"farm.view", "weather.view", "telemetry.view"},
        allowed_farm_ids=set(FARM_IDS[:4]),
        active_farm_id=FARM_IDS[0],
        conversation_id=str(uuid4()),
        request_id=str(uuid4()),
    )
    token = current_tool_context.set(ctx)

    inventory = FarmDeviceInventory(
        # 2026-12-20: farms carry coordinates as runtime farms do; weather for a farm without them reads
        # farm.get first (DS16 location check), which is not what these loop-guard tests exercise.
        farms=[FarmInventoryRecord(fid, f"Trang trại Dứa MD2 #{idx + 1}", latitude=10.82, longitude=106.62)
               for idx, fid in enumerate(FARM_IDS[:4])],
        devices=[DeviceInventoryRecord(uuid4(), FARM_IDS[0], "Bơm chính", "pump")],
    )
    execution = NS(
        identity=NS(request_id=ctx.request_id, conversation_id=ctx.conversation_id, user_id=ctx.user_id),
        farm_context=NS(inventory=inventory, active_farm_id=FARM_IDS[0], formatted_profile=""),
        conversation_context=NS(db_history=[]),
        authorization=NS(role="FARMER"),
        to_public_ui_summary=lambda: {"identity": {"request_id": ctx.request_id}},
    )

    registry = ToolRegistry()
    registry_calls: list[tuple[str, dict]] = []

    async def tracked_list_farms(limit: int = 50, offset: int = 0) -> MCPToolResult:
        registry_calls.append(("farm.list", {"limit": limit, "offset": offset}))
        return await list_farms(limit=limit, offset=offset)

    async def tracked_get_farm(farm_id: str | None = None) -> MCPToolResult:
        registry_calls.append(("farm.get", {"farm_id": farm_id}))
        return await get_farm(farm_id=farm_id)

    async def tracked_weather(farm_id: str | None = None) -> MCPToolResult:
        registry_calls.append(("weather.get_current", {"farm_id": farm_id}))
        return MCPToolResult.json_result({
            "farm_name": "Trang trại Dứa MD2 #1",
            "condition": "Nắng nhẹ",
            "temperature": 29.5,
            "humidity": 72,
            "rainfall": 0.0,
            "wind_speed": 8.2,
        })

    registry.register(
        name="farm.list",
        description="Liệt kê danh sách các trang trại mà người dùng hiện tại có quyền truy cập.",
        handler=tracked_list_farms,
        input_schema=ToolInputSchema(
            properties={
                "limit": {"type": "integer", "default": 50},
                "offset": {"type": "integer", "default": 0},
            },
            required=[],
        ),
        required_permission="farm.view",
        category="farm",
    )
    registry.register(
        name="farm.get",
        description="Lấy thông tin chi tiết trang trại.",
        handler=tracked_get_farm,
        input_schema=ToolInputSchema(
            properties={"farm_id": {"type": "string"}},
            required=[],
        ),
        required_permission="farm.view",
        aliases=["farm_location_get", "farm.get_location"],
        category="farm",
    )
    registry.register(
        name="weather.get_current",
        description="Xem thời tiết hiện tại của trang trại.",
        handler=tracked_weather,
        input_schema=ToolInputSchema(
            properties={"farm_id": {"type": "string"}},
            required=[],
        ),
        required_permission="weather.view",
        category="weather",
    )

    monkeypatch.setenv("SKIP_DB_LOGGING", "1")
    monkeypatch.setattr("app.agents.qwen_loop.tool_registry", registry)
    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(side_effect=lambda query, context, top_k, all_tools: (all_tools[:top_k], {"retrieval_method": "bm25", "search_latency_ms": 4.2})),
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
            qwen_tool_selection_timeout=5,
            qwen_decision_streaming=False,
            qwen_max_transient_retries=1,
        ),
        kernel=MagicMock(),
        _stop_events={},
    )

    def build_turn(decisions, query="Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.", **kwargs):
        service.get_chat_message_content.side_effect = [
            NS(content=json.dumps(d, ensure_ascii=False)) if isinstance(d, dict) else NS(content=d)
            for d in decisions
        ]
        return QwenTurn(agent, service, execution, query, asyncio.Event(), **kwargs)

    yield NS(
        ctx=ctx,
        execution=execution,
        registry=registry,
        calls=registry_calls,
        service=service,
        agent=agent,
        build_turn=build_turn,
    )
    current_tool_context.reset(token)


@asynccontextmanager
async def fake_db_session():
    yield MagicMock(commit=AsyncMock())


@pytest.mark.asyncio
async def test_farm_list_sufficient_data_executes_once_and_emits_single_tool_call_id(qwen_env, monkeypatch):
    """farm.list succeeds with 4 farms (< 10) -> 1 business execution, goal marked satisfied, stable tool_call_id."""
    monkeypatch.setattr("app.agents.shared_orchestrator._persist_turn_message", AsyncMock())
    db_farms = [make_farm_obj(i) for i in range(4)]

    async def repo_list(offset=0, limit=50, filters=None):
        return db_farms[offset : offset + limit]

    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(side_effect=repo_list)
        qwen_env.service.get_chat_message_content.side_effect = [
            NS(content=json.dumps(proposal("farm.list", {"limit": 10}))),
            NS(content=json.dumps(answer_decision({"r1": ["e1"]}))),
        ]
        chunks = [
            chunk
            async for chunk in stream_qwen_turn(
                qwen_env.agent,
                qwen_env.service,
                qwen_env.execution,
                "Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.",
                asyncio.Event(),
            )
        ]

    assert qwen_env.calls == [("farm.list", {"limit": 10, "offset": 0})]
    # Single-goal farm.list with exhausted results completes cleanly in 1 model decision without re-calling Qwen or farm.list
    assert qwen_env.service.get_chat_message_content.await_count == 1
    unpacked = [unpack_stream_chunk(c) for c in chunks]
    tool_events = [u["tool_event"] for u in unpacked if "tool_event" in u]
    assert len(tool_events) == 2
    assert tool_events[0]["status"] == "running" and tool_events[0]["duration_ms"] is None
    assert tool_events[1]["status"] == "success" and isinstance(tool_events[1]["duration_ms"], (int, float))
    assert tool_events[0]["tool_call_id"] == tool_events[1]["tool_call_id"]

    trace_chunk = next(c for c in chunks if c.startswith("[AGENT_TRACE]"))
    trace_items = json.loads(trace_chunk[len("[AGENT_TRACE]") : -len("[/AGENT_TRACE]")])
    exec_items = [t for t in trace_items if t["phase"] == "execution"]
    assert len(exec_items) == 1
    assert exec_items[0]["tool_call_id"] == tool_events[0]["tool_call_id"]
    assert trace_items[-1]["stop_reason"] == "ANSWER"


@pytest.mark.asyncio
async def test_duplicate_completed_proposal_blocked_before_registry_and_reuses_evidence(qwen_env):
    """If model stubbornly proposes the same completed farm.list call again, block before execution and reuse e1."""
    db_farms = [make_farm_obj(i) for i in range(3)]
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(return_value=db_farms)
        turn = qwen_env.build_turn(
            [
                proposal("farm.list", {"limit": 10}, missing="Cần đối chiếu thêm"),
                proposal("farm.list", {"limit": "10", "offset": 0}),
            ],
            query="Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.",
        )
        text = await turn.run()

    assert len(qwen_env.calls) == 1
    assert turn.state.reason == "ANSWER"
    assert "Kết quả trả về gồm 3 trang trại." in text
    exec_phases = [t for t in turn.state.trace if t["phase"] == "execution"]
    assert len(exec_phases) == 1
    reused_phases = [t for t in turn.state.trace if t["phase"] == "validation" and t.get("status") == "reused_completed_evidence"]
    assert len(reused_phases) == 1 and reused_phases[0]["reused_evidence_id"] == "e1"
    # Verify Qwen received normalized goal_status when asked to evaluate step 2
    step2_prompt = qwen_env.service.get_chat_message_content.call_args_list[1].kwargs["chat_history"].messages[-1].content
    assert json.loads(step2_prompt)["goal_status"]["all_parts_satisfied"] is True


@pytest.mark.asyncio
async def test_exact_requested_limit_finishes_even_when_more_farms_may_exist(qwen_env):
    """A cap of ten is fulfilled by ten; it does not request the entire database."""
    qwen_env.ctx.allowed_farm_ids = set(FARM_IDS[:10])
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(return_value=[make_farm_obj(i) for i in range(10)])
        turn = qwen_env.build_turn([proposal("farm.list", {"limit": 10})])
        await turn.run()
    assert turn.state.reason == "ANSWER"
    assert len(qwen_env.calls) == 1
    assert qwen_env.service.get_chat_message_content.await_count == 1
    assert turn.state.model_calls == 1
    assert turn.state.observations[0]["pagination"]["returned_count"] == 10


@pytest.mark.asyncio
@pytest.mark.parametrize("bad_args", [{"limit": 10, "offset": 0}, {"farm_idc": "wrong"}, {"farm_name": "wrong"}])
async def test_farm_get_bad_keys_repaired_before_single_context_bound_execution(qwen_env, bad_args):
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.get_by_id = AsyncMock(return_value=make_farm_obj(0))
        turn = qwen_env.build_turn([
            proposal("farm.get", bad_args), proposal("farm.get", {}),
            answer_decision({"r1": ["e1"]}),
        ], query="Xem thông tin trang trại đang chọn")
        await turn.run()
    assert turn.state.reason == "ANSWER"
    assert qwen_env.calls == [("farm.get", {"farm_id": str(FARM_IDS[0])})]
    assert repo_cls.return_value.get_by_id.await_count == 1
    rejected = [t for t in turn.state.trace if t["phase"] == "validation" and t.get("status") == "rejected"]
    assert len(rejected) == 1
    assert ":unknown=" in rejected[0]["reason"]
    assert all(key in rejected[0]["reason"] for key in bad_args)
    repair_schema = qwen_env.service.get_chat_message_content.call_args_list[1].kwargs["settings"].format
    assert repair_schema["properties"]["tool_name"]["enum"] == ["farm.get"]
    assert repair_schema["properties"]["arguments"]["properties"] == {}


@pytest.mark.asyncio
async def test_mixed_shortlist_grammar_binds_arguments_to_tool_and_backend_context(qwen_env):
    turn = qwen_env.build_turn([proposal("farm.get", {})], query="Xem thông tin trang trại đang chọn")
    await turn.decide(qwen_env.registry.list_tools())
    schema = qwen_env.service.get_chat_message_content.call_args.kwargs["settings"].format
    calls = {branch["properties"]["tool_name"]["enum"][0]: branch
             for branch in schema["oneOf"]
             if branch["properties"]["action"]["enum"] == ["call_tool"]}
    assert set(calls) == {"farm.list", "farm.get", "weather.get_current"}
    assert calls["farm.get"]["properties"]["arguments"]["properties"] == {}
    assert calls["farm.get"]["properties"]["arguments"]["additionalProperties"] is False
    assert set(calls["farm.list"]["properties"]["arguments"]["properties"]) == {"limit", "offset"}
    assert set(calls["farm.get"]["required"]) == {"action", "tool_name", "arguments"}
    args = turn.arguments(qwen_env.registry.get_tool("farm.get"), {})
    assert args == {"farm_id": str(FARM_IDS[0])}


def test_context_binding_does_not_switch_away_from_revoked_active_farm(qwen_env):
    qwen_env.ctx.allowed_farm_ids = {FARM_IDS[1]}
    turn = qwen_env.build_turn([], query="Xem thông tin trang trại đang chọn")
    with pytest.raises(ValueError) as blocked:
        turn.arguments(qwen_env.registry.get_tool("farm.get"), {})
    assert blocked.value.code == 'FORBIDDEN_SCOPE'
    assert qwen_env.calls == []


@pytest.mark.asyncio
async def test_model_time_is_not_assigned_to_execution_or_post_model_decision(qwen_env):
    async def delayed_model(**kwargs):
        await asyncio.sleep(.06)
        return NS(content=json.dumps(proposal("farm.list", {"limit": 10})))

    qwen_env.service.get_chat_message_content.side_effect = delayed_model
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(return_value=[make_farm_obj(0)])
        turn = qwen_env.build_turn([])
        # The SSE generator can schedule run() well after turn construction.
        # Both model and tool offsets must retain the same origin in that case.
        turn.turn_started_ns -= 2_000_000_000
        qwen_env.service.get_chat_message_content.side_effect = delayed_model
        await turn.run()
    model = next(t for t in turn.state.trace if t["phase"] == "model")
    decision = next(t for t in turn.state.trace if t["phase"] == "decision" and t["action"] == "call_tool")
    execution = next(t for t in turn.state.trace if t["phase"] == "execution")
    assert model["duration_ms"] >= 50
    # Preparation/JSON parsing may legitimately be slower than a short mock
    # model. Check span boundaries and the measured decomposition, not speed.
    assert decision["duration_ms"] < decision["total_decision_ms"]
    assert execution["started_offset_ms"] >= model["offset_ms"] - 1
    assert execution["duration_ms"] <= execution["offset_ms"] - execution["started_offset_ms"] + 1
    assert abs(decision["total_decision_ms"] - model["duration_ms"] - decision["duration_ms"]) < .01
    events = [t["event_id"] for t in turn.state.trace]
    assert len(events) == len(set(events))


@pytest.mark.asyncio
async def test_handler_observer_counts_real_sql_not_registry_metadata_queries():
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from app.core.turn_trace import handler_span, trace_sink

    captured = []
    token = trace_sink.set(lambda phase, **fields: captured.append({"phase": phase, **fields}))
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 99"))  # Outside handler, excluded.
            async with handler_span("farm.list"):
                await connection.execute(text("SELECT 1"))
                await connection.execute(text("SELECT 2"))
        queries = [t for t in captured if t["phase"] == "database"]
        handlers = [t for t in captured if t["phase"] == "handler"]
        assert len(queries) == 2
        assert [t["query_index"] for t in queries] == [1, 2]
        assert handlers[-1]["query_count"] == 2
        assert len(handlers) == 2 and handlers[0]["status"] == "started"
        assert all("statement" not in t and "parameters" not in t for t in captured)
    finally:
        trace_sink.reset(token)
        await engine.dispose()


def test_equivalent_arguments_and_aliases_normalize_to_identical_canonical_key(qwen_env):
    """Equivalent representations (defaults, numeric types, UUID casing/spaces, aliases) share one canonical key."""
    farm_list_tool = qwen_env.registry.get_tool("farm.list")
    n1, a1, k1 = normalize_canonical_call(farm_list_tool, {"limit": 10}, qwen_env.ctx)
    n2, a2, k2 = normalize_canonical_call(farm_list_tool, {"offset": 0.0, "limit": 10.0, "extra_none": None}, qwen_env.ctx)
    assert n1 == n2 == "farm.list"
    assert a1 == a2 == {"limit": 10, "offset": 0}
    assert k1 == k2

    farm_get_tool = qwen_env.registry.get_tool("farm_location_get")
    alias_obj = NS(name="farm_location_get", inputSchema=farm_get_tool.inputSchema)
    fid_upper = f"  {str(FARM_IDS[0]).upper()}  "
    g1, ga1, gk1 = normalize_canonical_call(farm_get_tool, {"farm_id": str(FARM_IDS[0])}, qwen_env.ctx)
    g2, ga2, gk2 = normalize_canonical_call(alias_obj, {"farm_id": fid_upper}, qwen_env.ctx)
    assert g1 == g2 == "farm.get"
    assert ga1 == ga2 == {"farm_id": str(FARM_IDS[0])}
    assert gk1 == gk2


@pytest.mark.asyncio
async def test_transient_error_allows_bounded_retry_with_reason_and_blocks_excess(qwen_env):
    """Transient timeout/503 allows bounded retry with recorded reason, then blocks further retries."""
    attempts = 0

    async def flaky_weather(farm_id: str | None = None) -> MCPToolResult:
        nonlocal attempts
        attempts += 1
        qwen_env.calls.append(("weather.get_current", {"attempt": attempts, "farm_id": farm_id}))
        if attempts == 1:
            return MCPToolResult.error("Lỗi: Quá thời gian thực thi (30s) do dịch vụ tạm thời không khả dụng (503).")
        return MCPToolResult.json_result({
            "farm_name": "Trang trại Dứa MD2 #1",
            "condition": "Quang mây",
            "temperature": 30.1,
            "humidity": 68,
            "rainfall": 0,
            "wind_speed": 6.5,
        })

    qwen_env.registry.register(
        name="weather.get_current",
        description="Thời tiết hiện tại",
        handler=flaky_weather,
        input_schema=ToolInputSchema(properties={"farm_id": {"type": "string"}}),
        required_permission="weather.view",
    )

    turn = qwen_env.build_turn(
        [
            proposal("weather.get_current"),
            proposal("weather.get_current"),
            answer_decision({"r1": ["e2"]}),
        ],
        query="Xem thời tiết hiện tại của trang trại",
    )
    text = await turn.run()
    assert attempts == 2
    assert turn.state.reason == "ANSWER"
    assert "30.1°C" in text
    exec_traces = [t for t in turn.state.trace if t["phase"] == "execution"]
    assert len(exec_traces) == 2
    assert exec_traces[0]["tool_call_id"] != exec_traces[1]["tool_call_id"]
    assert exec_traces[1]["retry_attempt"] == 1
    assert "transient_error:" in exec_traces[1]["retry_reason"]

    # Now verify retry cap when transient error persists continuously (max_retries=1 -> max 2 executions)
    qwen_env.calls.clear()
    always_timeout_calls = 0

    async def always_timeout(farm_id: str | None = None) -> MCPToolResult:
        nonlocal always_timeout_calls
        always_timeout_calls += 1
        return MCPToolResult.error("Service temporarily unavailable (503)")

    qwen_env.registry.register(
        name="weather.get_current",
        description="Thời tiết hiện tại",
        handler=always_timeout,
        input_schema=ToolInputSchema(properties={"farm_id": {"type": "string"}}),
        required_permission="weather.view",
    )
    turn_capped = qwen_env.build_turn(
        [proposal("weather.get_current")] * 5,
        query="Xem thời tiết hiện tại của trang trại",
    )
    await turn_capped.run()
    assert always_timeout_calls == 2
    rejected_reasons = [t.get("reason") for t in turn_capped.state.trace if t["phase"] == "validation" and t.get("status") in {"rejected","blocked"}]
    assert "TRANSIENT_RETRY_LIMIT_EXCEEDED" in rejected_reasons
    assert turn_capped.state.reason=='TOOL_ERROR' and turn_capped.state.model_calls==3


@pytest.mark.asyncio
async def test_valid_pagination_is_not_blocked_and_produces_distinct_tool_call_ids(qwen_env):
    """Legitimate pagination (offset=0 -> 2 items, then offset=2 -> 1 item) executes both pages cleanly."""
    db_farms = [make_farm_obj(i) for i in range(3)]

    async def paged_repo_list(offset=0, limit=50, filters=None):
        return db_farms[offset : offset + limit]

    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(side_effect=paged_repo_list)
        turn = qwen_env.build_turn(
            [
                proposal("farm.list", {"limit": 2, "offset": 0}),
                proposal("farm.list", {"limit": 2, "offset": 2}),
                answer_decision({"r1": ["e1", "e2"]}),
            ],
            query="Liệt kê toàn bộ danh sách trang trại tôi có quyền truy cập.",
        )
        text = await turn.run()

    assert qwen_env.calls == [
        ("farm.list", {"limit": 2, "offset": 0}),
        ("farm.list", {"limit": 2, "offset": 2}),
    ]
    assert turn.state.reason == "ANSWER"
    exec_traces = [t for t in turn.state.trace if t["phase"] == "execution"]
    assert len(exec_traces) == 2
    assert exec_traces[0]["tool_call_id"] != exec_traces[1]["tool_call_id"]
    assert str(FARM_IDS[0]) in text and str(FARM_IDS[2]) in text


@pytest.mark.asyncio
async def test_multi_part_a_to_b_to_c_executes_full_chain(qwen_env):
    """Multi-part query requiring 3 distinct tools runs A -> B -> C without premature termination."""
    db_farms = [make_farm_obj(i) for i in range(2)]
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(return_value=db_farms)
        repo_cls.return_value.get_by_id = AsyncMock(return_value=db_farms[0])
        turn = qwen_env.build_turn(
            [
                proposal("farm.list", {"limit": 10}),
                proposal("farm.get", {}),
                proposal("weather.get_current", {}),
                answer_decision({"r1": ["e1"], "r2": ["e2"], "r3": ["e3"]}),
            ],
            query="Liệt kê danh sách trang trại; xem chi tiết trang trại hiện tại và kiểm tra thời tiết hiện tại.",
        )
        text = await turn.run()

    assert [name for name, _ in qwen_env.calls] == ["farm.list", "farm.get", "weather.get_current"]
    assert turn.state.reason == "ANSWER"
    assert "Kết quả trả về gồm 2 trang trại." in text
    assert "29.5°C" in text
    exec_ids = [t["tool_call_id"] for t in turn.state.trace if t["phase"] == "execution"]
    assert len(exec_ids) == 3 and len(set(exec_ids)) == 3


@pytest.mark.asyncio
async def test_farm_list_enforces_rbac_scope_and_max_10_limit(qwen_env):
    """Verify RBAC permission, FARM_MANAGER empty-scope isolation, and upper bound limit=10 clamping."""
    # 1. Unassigned FARM_MANAGER must receive 0 farms, NEVER fall back to unfiltered repo.list()
    qwen_env.ctx.user_role = "FARM_MANAGER"
    qwen_env.ctx.allowed_farm_ids = set()
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        res_empty_mgr = await list_farms(limit=10, offset=0)
        repo_cls.return_value.list.assert_not_called()
    assert json.loads(res_empty_mgr.content[0]["text"]) == []

    # 2. User without farm.view permission is rejected
    qwen_env.ctx.user_role = "FARMER"
    qwen_env.ctx.permissions = {"weather.view"}
    qwen_env.ctx.allowed_farm_ids = {FARM_IDS[0]}
    res_denied = await list_farms(limit=10, offset=0)
    assert res_denied.isError

    # 3. ADMIN with 15 farms in DB and query "tối đa 10 trang trại": even if model omits limit or proposes 50,
    #    QwenTurn clamps limit=10 and returns at most 10 unique farms without fabricating a total count.
    qwen_env.ctx.user_role = "ADMIN"
    qwen_env.ctx.permissions = {"farm.view"}
    qwen_env.ctx.allowed_farm_ids = set(FARM_IDS)
    all_15_farms = [make_farm_obj(i) for i in range(15)]

    async def admin_repo_list(offset=0, limit=50, filters=None):
        return all_15_farms[offset : offset + limit]

    qwen_env.calls.clear()
    with patch("app.mcp.tools.farm_tool.get_session_context", fake_db_session), patch(
        "app.mcp.tools.farm_tool.FarmRepository"
    ) as repo_cls:
        repo_cls.return_value.list = AsyncMock(side_effect=admin_repo_list)
        turn = qwen_env.build_turn(
            [
                proposal("farm.list", {"limit": 50}),
                answer_decision({"r1": ["e1"]}),
            ],
            query="Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.",
        )
        rendered = await turn.run()

    assert qwen_env.calls == [("farm.list", {"limit": 10, "offset": 0})]
    assert "Kết quả trả về gồm 10 trang trại." in rendered
    assert rendered.count("ID:") == 10
    assert "Tổng số" not in rendered
