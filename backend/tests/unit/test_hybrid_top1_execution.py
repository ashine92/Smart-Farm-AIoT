"""Hybrid retrieval ranks shortlist candidates; models remain free to select any candidate or decision."""
import asyncio
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.mcp.core.types import ToolInputSchema
from test_azure_shared_orchestrator import azure_env
from test_chat_operational_flows import D1, inventory, runtime, scope
from test_qwen_loop import answer, env, proposal


def hybrid(monkeypatch, e):
    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(
            side_effect=lambda query, context, top_k, all_tools: (
                all_tools[:top_k],
                {
                    "retrieval_method": "hybrid_rrf",
                    "semantic_scores": {t.name: 0.9 - i * 0.1 for i, t in enumerate(all_tools[:top_k])},
                },
            )
        ),
    )


@pytest.mark.asyncio
async def test_hybrid_rrf_does_not_lock_top1_and_allows_selecting_second_candidate(env, monkeypatch):
    hybrid(monkeypatch, env)
    turn = env.turn(
        [proposal("check.b"), answer(["e1"], parts=1)],
        query="Kiểm tra B trước rồi trả lời",
    )
    await turn.run()

    assert env.calls == [("check.b", {})]
    events = turn.state.trace
    assert not any(t.get("check") == "retrieval_top1" for t in events)
    assert not any(t.get("reason") == "HYBRID_RRF_TOP1" for t in events)
    model_req = next(t for t in events if t["phase"] == "model_request")
    assert model_req["purpose"] == "decision"
    sent_ctx = json.loads(env.service.get_chat_message_content.call_args_list[0].kwargs["chat_history"].messages[-1].content)
    assert "selection_policy" not in sent_ctx
    assert [t["name"] for t in sent_ctx["tools"]] == ["check.a", "check.b", "check.c"]


@pytest.mark.asyncio
async def test_hybrid_rrf_no_arg_top1_still_requires_model_decision(env, monkeypatch):
    hybrid(monkeypatch, env)
    env.agent.settings.qwen_max_decisions = 2
    turn = env.turn(
        [proposal("check.a"), answer(["e1"], parts=1)],
        query="Kiểm tra A",
    )
    await turn.run()

    assert env.calls == [("check.a", {})]
    events = turn.state.trace
    assert not any(t.get("check") == "retrieval_top1" for t in events)
    assert any(t["phase"] == "model_request" and t.get("purpose") == "decision" for t in events)


@pytest.mark.asyncio
async def test_azure_receives_full_hybrid_shortlist_and_can_select_non_top1(azure_env, monkeypatch):
    hybrid(monkeypatch, azure_env)
    azure_env.registry.get_tool("check.b").inputSchema = ToolInputSchema(
        properties={"query": {"type": "string"}},
        required=["query"],
    )
    turn = azure_env.turn(
        [proposal("check.b", {"query": "current request"}), answer(["e1"], parts=1)],
        query="Kiểm tra B với tham số hiện tại",
    )
    await turn.run()

    assert azure_env.calls == [("check.b", {"query": "current request"})]
    request = azure_env.service.get_chat_message_content.call_args_list[0]
    context = json.loads(request.kwargs["chat_history"].messages[-1].content)
    assert "selection_policy" not in context
    assert [tool["name"] for tool in context["tools"]] == ["check.a", "check.b", "check.c"]
    assert next(t for t in turn.state.trace if t["phase"] == "model_request")["purpose"] == "decision"
    assert all("tools" not in req and "tool_choice" not in req for req in azure_env.azure_requests)


@pytest.mark.asyncio
async def test_hybrid_rrf_argument_repair_narrows_to_selected_tool(env, monkeypatch):
    hybrid(monkeypatch, env)
    env.registry.get_tool("check.b").inputSchema = ToolInputSchema(
        properties={"query": {"type": "string"}},
        required=["query"],
    )
    turn = env.turn(
        [
            proposal("check.b", {}),
            proposal("check.b", {"query": "repaired"}),
            answer(["e1"], parts=1),
        ],
        query="Kiểm tra B và sửa tham số",
    )
    await turn.run()

    assert env.calls == [("check.b", {"query": "repaired"})]
    retrieval_events = [t for t in turn.state.trace if t["phase"] == "retrieval"]
    assert len(retrieval_events) >= 2
    assert retrieval_events[1]["candidates"] == ["check.b"]
    assert retrieval_events[1]["argument_repair_for"] == "check.b"


@pytest.mark.asyncio
async def test_hybrid_rrf_pump_still_requires_model_decision_and_explicit_approval(scope, runtime, inventory, monkeypatch):
    from app.agents.qwen_loop import ModelTurn
    from app.mcp.core.tool_registry import tool_registry

    service = NS(
        get_chat_message_content=AsyncMock(
            return_value=NS(content=json.dumps(proposal("device.control", {"action": "on"})))
        )
    )
    execution = NS(
        identity=NS(request_id=scope.request_id, conversation_id=scope.conversation_id, user_id=scope.user_id),
        farm_context=NS(inventory=inventory),
    )
    agent = NS(
        settings=NS(qwen_tool_selection_num_ctx=8192, qwen_tool_selection_timeout=1),
        _stop_events={},
        kernel=MagicMock(),
    )
    turn = ModelTurn(agent, service, execution, f"Bật bơm device_id={D1} trong 5 giây.", asyncio.Event())
    monkeypatch.setattr(turn, "catalog", AsyncMock(return_value=[tool_registry.get_tool("device.control")]))
    monkeypatch.setattr(
        "app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist",
        AsyncMock(
            side_effect=lambda query, context, top_k, all_tools: (
                all_tools,
                {"retrieval_method": "hybrid_rrf", "semantic_scores": {"device.control": 0.9}},
            )
        ),
    )
    await turn.run()

    assert turn.interaction and turn.interaction["kind"] == "approval", json.dumps(
        turn.state.trace, ensure_ascii=False, default=str
    )
    assert turn.interaction["tool_name"] == "device.control"
    assert turn.interaction.get("duration_minutes") is None
    assert not any(t.get("check") == "retrieval_top1" for t in turn.state.trace)
    runtime.rpc.assert_not_awaited()
