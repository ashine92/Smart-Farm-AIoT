"""The shared SSE envelope also preserves legacy/cloud agent streams."""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["azure", "ollama"])
@pytest.mark.parametrize("fails", [False, True])
async def test_shared_sse_keeps_legacy_content_trace_and_unique_ids(monkeypatch, provider, fails):
    from app.api.v1 import chat
    from app.agents.execution_context import ExecutionContextBuilder
    from app.models.enums import UserRole
    from app.schemas.chat import ChatMessageRequest

    request_id, session_id, user_id = str(uuid4()), str(uuid4()), uuid4()
    context = NS(identity=NS(request_id=request_id, conversation_id=session_id),
                 farm_context=NS(active_farm_id=None, inventory=NS(devices=[])),
                 to_tool_context=lambda: NS(active_farm_id=None),
                 to_public_ui_summary=lambda: {"identity": {"request_id": request_id}})
    monkeypatch.setattr(ExecutionContextBuilder, "build", AsyncMock(return_value=context))
    monkeypatch.setattr(chat.ChatHistoryRepository, 'get_session_history', AsyncMock(return_value=[]))
    legacy_trace = [{"tool": "farm.list", "duration_ms": 42, "status": "success"}]

    async def stream(**kwargs):
        yield provider + " response"
        yield "[AGENT_TRACE]" + json.dumps(legacy_trace) + "[/AGENT_TRACE]"
        if fails:
            raise RuntimeError("upstream unavailable")

    monkeypatch.setattr(chat, "agent", NS(chat=stream, active_provider=provider))
    monkeypatch.setattr('app.services.chat_stream_failure.persist_failure', AsyncMock())
    response = await chat.send_message_stream(
        NS(is_disconnected=AsyncMock(return_value=False)),
        ChatMessageRequest(content="Dữ liệu đã xác minh", session_id=session_id, request_id=request_id),
        db=NS(), current_user=NS(id=user_id, role=UserRole.FARMER, farm_id=None,
                                username="test", email=None, full_name="Test"))
    packets = [packet async for packet in response.body_iterator]
    assert len({p["id"] for p in packets}) == len(packets)
    assert all(p["id"].startswith(request_id + ":sse:") for p in packets)
    payloads = [json.loads(p["data"]) for p in packets if p["data"] != "[DONE]"]
    assert payloads[1]["content"] == provider + " response"
    assert payloads[2]["content"] == "[AGENT_TRACE]" + json.dumps(legacy_trace) + "[/AGENT_TRACE]"
    assert all(p["request_id"] == request_id for p in payloads)
    from app.core.action_confirmation import turn_owner
    owner = turn_owner(session_id, request_id)
    assert all(p['session_id'] == session_id and p['assistant_message_id'] == owner['assistant_message_id'] for p in payloads)
    if fails:
        assert packets[-1]["event"] == "error"
        assert payloads[-1]["error_code"] == "STREAM_FAILED"
        assert payloads[-1]["terminal_status"] == "FAILED"
        assert payloads[-1]["phase"] == "error"
    else:
        assert packets[-1]["data"] == "[DONE]"
