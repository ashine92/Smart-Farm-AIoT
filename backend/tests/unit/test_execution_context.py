"""
Unit tests for the 7-Layer `ExecutionContextBuilder` and safe UI projection.

Verifies:
1. All 7 Execution Context groups (`request_input`, `identity`, `authorization`, `farm_context`,
   `conversation_context`, `knowledge_context`, `tool_context_layer`) are constructed and typed.
2. Multimodal request metadata (`voice` transcript, `image` MIME/KB) is captured while raw base64
   bytes NEVER leak into `to_public_ui_summary()`.
3. Zero-Trust authorization: empty `allowed_farm_ids` remains `UNASSIGNED` and never escalates.
4. Farm stations, actuators, and mentioned entities (in-scope vs out-of-scope) are resolved accurately.
5. Multi-turn `extract_conversation_entities` captures `last_station_name`, `last_metrics`,
   `last_time_window_hours`, `last_tools_used`, and `mentioned_topics`.
6. SSE `unpack_stream_chunk` extracts `[AGENT_EXEC_CONTEXT]` cleanly without leaking control tags.
"""

from __future__ import annotations

import json
import os
from uuid import UUID, uuid4

import pytest

from app.agents.execution_context import ExecutionContextBuilder, extract_conversation_entities
from app.agents.unified_router import (
    DeviceInventoryRecord,
    FarmDeviceInventory,
    FarmInventoryRecord,
    PreLLMRouteDecision,
    RouteMode,
)
from app.citations.manager import unpack_stream_chunk
from app.core.permissions import ROLE_PERMISSIONS
from app.mcp.core.catalog import CatalogEntry, CatalogSnapshot, CatalogToolState
from app.mcp.core.types import MCPTool, ToolInputSchema
from app.models.enums import UserRole

HCM_FARM_ID = UUID("11497658-c7a1-43a8-a1f2-a973af70537a")
OTHER_FARM_ID = UUID("3fbe590c-03d6-4063-bf9d-9a37295b6a29")


def _sample_inventory() -> FarmDeviceInventory:
    return FarmDeviceInventory(
        farms=[
            FarmInventoryRecord(id=HCM_FARM_ID, name="Nông trại Dứa HCM", location="Củ Chi, TP.HCM"),
            FarmInventoryRecord(id=OTHER_FARM_ID, name="Tien Giang Pineapple Farm", location="Tiền Giang"),
        ],
        devices=[
            DeviceInventoryRecord(
                id=UUID("00000000-0000-0000-0000-000000000101"),
                farm_id=HCM_FARM_ID,
                name="SENSOR_2",
                device_type="sensor_node",
                tb_id="tb-sensor-2",
                status="online",
            ),
            DeviceInventoryRecord(
                id=UUID("00000000-0000-0000-0000-000000000102"),
                farm_id=HCM_FARM_ID,
                name="PUMP_MAIN",
                device_type="pump",
                tb_id="tb-pump-main",
                status="online",
            ),
            DeviceInventoryRecord(
                id=UUID("00000000-0000-0000-0000-000000000201"),
                farm_id=OTHER_FARM_ID,
                name="TG_STATION_9",
                device_type="sensor_node",
                tb_id="tb-tg-9",
                status="online",
            ),
        ],
    )


def _sample_catalog_snapshot() -> CatalogSnapshot:
    t1 = MCPTool(
        name="database.query_sensors",
        description="Truy vấn số đo cảm biến",
        inputSchema=ToolInputSchema(
            properties={"farm_id": {"type": "string", "description": "Farm ID"}},
            required=["farm_id"],
        ),
        category="database",
    )
    t2 = MCPTool(
        name="knowledge.search",
        description="Tra cứu cơ sở tri thức",
        inputSchema=ToolInputSchema(
            properties={"query": {"type": "string", "description": "Câu hỏi"}},
            required=["query"],
        ),
        category="knowledge",
    )
    e1 = CatalogEntry(
        canonical_name=t1.name,
        tool=t1,
        source_type="INTERNAL",
        in_database=True,
        enabled=True,
        in_active_catalog=True,
        agent_visible=True,
        user_authorized=True,
        connection_ready=True,
        state=CatalogToolState.READY,
        server_id="smart_farm_core",
        remote_tool_name=t1.name,
    )
    e2 = CatalogEntry(
        canonical_name=t2.name,
        tool=t2,
        source_type="INTERNAL",
        in_database=True,
        enabled=True,
        in_active_catalog=True,
        agent_visible=True,
        user_authorized=True,
        connection_ready=True,
        state=CatalogToolState.READY,
        server_id="smart_farm_core",
        remote_tool_name=t2.name,
    )
    entries = {e1.canonical_name: e1, e2.canonical_name: e2}
    return CatalogSnapshot(
        entries=entries,
        alias_map={e1.canonical_name: e1.canonical_name, e2.canonical_name: e2.canonical_name},
        db_tool_count=106,
        enabled_count=104,
        agent_visible_count=30,
        usable_count=2,
    )


@pytest.mark.asyncio
async def test_build_all_seven_execution_context_groups_and_safe_projection(monkeypatch):
    monkeypatch.setenv("SKIP_DB_LOGGING", "1")
    uid = uuid4()
    fake_b64 = "data:image/jpeg;base64," + ("A" * 4096)

    history = [
        {"role": "user", "content": "Độ ẩm đất ở SENSOR_2 trong 24 giờ qua của vườn dứa MD2?"},
        {
            "role": "assistant",
            "content": "Độ ẩm đất trung bình 23.5%.",
            "trace_data": [
                {
                    "tool": "database.query_sensors",
                    "args": {"farm_id": str(HCM_FARM_ID), "device_id": "tb-sensor-2", "hours": 24},
                    "status": "success",
                }
            ],
        },
    ]

    exec_ctx = await ExecutionContextBuilder.build(
        user_id=uid,
        user_role=UserRole.FARM_MANAGER.value,
        session_id="8e6ef672-4a8a-42c3-a205-71d4e7f77cc9",
        user_message="Kiểm tra thêm SENSOR_2 và lá dứa bị đỏ",
        requested_farm_id=str(HCM_FARM_ID),
        allowed_farm_ids={HCM_FARM_ID},
        permissions=set(ROLE_PERMISSIONS[UserRole.FARM_MANAGER]),
        username="manager_hcm",
        full_name="Nguyễn Văn Quản Lý",
        selected_doc_ids=["Quy trình kỹ thuật trồng dứa MD2"],
        image_data=fake_b64,
        voice_transcript="Kiểm tra thêm SENSOR_2 và lá dứa bị đỏ",
        stt_provider="web_speech_api",
        db_history_override=history,
        inventory_override=_sample_inventory(),
        catalog_snapshot_override=_sample_catalog_snapshot(),
    )

    # 1. Request input
    assert exec_ctx.request_input.input_modality == "multimodal"
    assert exec_ctx.request_input.has_image is True
    assert exec_ctx.request_input.image_mime == "image/jpeg"
    assert exec_ctx.request_input.voice_transcript == "Kiểm tra thêm SENSOR_2 và lá dứa bị đỏ"

    # 2 & 3. Identity & Authorization
    assert exec_ctx.identity.user_id == uid
    assert exec_ctx.authorization.role == "FARM_MANAGER"
    assert exec_ctx.authorization.scope_status == "SCOPED"

    # 4. Farm context
    assert exec_ctx.farm_context.active_farm_id == HCM_FARM_ID
    assert exec_ctx.farm_context.active_farm_name == "Nông trại Dứa HCM"
    assert len(exec_ctx.farm_context.stations) == 1
    assert len(exec_ctx.farm_context.actuators) == 1
    assert exec_ctx.farm_context.matched_device_mentions[0]["name"] == "SENSOR_2"
    assert exec_ctx.farm_context.matched_device_mentions[0]["in_scope"] is True

    # 5. Conversation context + mentioned entities
    ents = exec_ctx.conversation_context.mentioned_entities
    assert ents.last_station_name == "SENSOR_2"
    assert "soil_moisture" in ents.last_metrics
    assert ents.last_time_window_hours == 24
    assert "database.query_sensors" in ents.last_tools_used
    assert "Dứa MD2" in ents.mentioned_topics

    # 6. Knowledge context
    assert exec_ctx.knowledge_context.scope_mode == "selected_docs"
    assert exec_ctx.knowledge_context.resolved_doc_titles == ["Quy trình kỹ thuật trồng dứa MD2"]

    # 7. Tool context + route binding
    route_dec = PreLLMRouteDecision(
        mode=RouteMode.DIRECT_TOOL,
        intent="LATEST_TELEMETRY",
        reason_code="DIRECT_TOOL_VERIFIED:LATEST_TELEMETRY",
        candidate_tool_names=["database.query_sensors"],
    )
    exec_ctx.bind_route_decision(route_dec)

    pub = exec_ctx.to_public_ui_summary()
    serialized = json.dumps(pub, ensure_ascii=False)
    # Security invariant: raw base64 image string and out-of-scope farm UUID NEVER appear in UI summary
    assert "AAAA" not in serialized
    assert str(OTHER_FARM_ID) not in serialized
    assert pub["tool_context"]["route_mode"] == "direct_tool"
    assert pub["tool_context"]["shortlisted_candidates"] == ["database.query_sensors"]


@pytest.mark.asyncio
async def test_zero_trust_empty_allowed_farms_never_escalates(monkeypatch):
    monkeypatch.setenv("SKIP_DB_LOGGING", "1")
    exec_ctx = await ExecutionContextBuilder.build(
        user_id=uuid4(),
        user_role="UNKNOWN",
        session_id="sess-empty",
        user_message="Độ ẩm đất ở TG_STATION_9?",
        requested_farm_id=str(OTHER_FARM_ID),
        allowed_farm_ids=set(),
        inventory_override=_sample_inventory(),
        catalog_snapshot_override=_sample_catalog_snapshot(),
    )
    assert exec_ctx.authorization.scope_status == "UNASSIGNED"
    assert exec_ctx.farm_context.active_farm_id is None
    assert exec_ctx.farm_context.matched_device_mentions[0]["in_scope"] is False


def test_unpack_stream_chunk_extracts_execution_context_cleanly():
    ctx_obj = {"authorization": {"role": "FARMER"}, "tool_context": {"route_mode": "direct_tool"}}
    raw_chunk = f"[AGENT_EXEC_CONTEXT]{json.dumps(ctx_obj)}[/AGENT_EXEC_CONTEXT]"
    unpacked = unpack_stream_chunk(raw_chunk)
    assert unpacked == {"execution_context": ctx_obj}
    assert "content" not in unpacked
