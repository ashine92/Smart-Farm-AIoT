from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4
import asyncio
import pytest


@pytest.mark.asyncio
async def test_native_azure_budget_error_is_persisted_once_without_raw_exception(monkeypatch):
    from app.agents.farm_agent import FarmAgent
    from app.core.evaluation_budget import BudgetBlocked
    from app.repositories.chat_history_repository import ChatHistoryRepository
    from app.agents.skill_router import SkillRouter
    from app.agents.skill_loader import SkillLoader
    from app.memory.service import MemoryService
    from app.memory.token_budget import TokenBudgetManager
    from app.memory.reflection_engine import EpisodicReflectionEngine

    database = NS(commit=AsyncMock())
    @asynccontextmanager
    async def session():yield database
    monkeypatch.setattr('app.core.database.get_session_context', session)
    saved = AsyncMock()
    monkeypatch.setattr(ChatHistoryRepository, 'add_message', saved)
    monkeypatch.setattr(SkillRouter, 'route_query_with_experiences', AsyncMock(return_value=NS(selected_skill='fixture', few_shot_reflection_prompt='')))
    monkeypatch.setattr(SkillLoader, 'load_skill', lambda *a, **kw: None)
    monkeypatch.setattr(MemoryService, 'get_session_context', AsyncMock(return_value=('', [])))
    monkeypatch.setattr(TokenBudgetManager, 'prune_working_memory', lambda **kw:NS(pruned_history=[]))
    monkeypatch.setattr('app.agents.mcp_plugin.build_native_mcp_plugin', lambda **kw:NS())
    reflection = AsyncMock(); monkeypatch.setattr(EpisodicReflectionEngine, 'reflect_and_store', reflection)

    async def failed_stream(**kwargs):
        if False:yield None
        raise BudgetBlocked('SECRET-UPSTREAM-EXCEPTION')
    agent = object.__new__(FarmAgent)
    agent.settings = NS(evaluation_budget_enabled=False)
    agent.active_provider = 'azure'; agent.kernel = NS(plugins={})
    agent._get_exec_settings = lambda **kw:NS()
    agent._log_observability = MagicMock()
    sid, uid, rid = [str(uuid4()) for _ in range(3)]
    chunks = [chunk async for chunk in agent._azure_agentic_chat(
        user_message='Ghi nhật ký giúp tôi.', session_id=sid, user_id=uid, farm_id=str(uuid4()),
        chat_service=NS(get_streaming_chat_message_content=failed_stream), db_history=[],
        stop_event=asyncio.Event(), tool_context=NS(request_id=rid), pre_route=NS(candidate_tools=[]))]
    assert 'SECRET-UPSTREAM-EXCEPTION' not in ''.join(chunks)
    assert saved.await_count == 1
    metrics = saved.await_args.kwargs['metrics']
    assert metrics['terminal_status'] == 'FAILED'
    assert metrics['stop_reason'] == 'EVALUATION_BUDGET_BLOCKED'
    assert saved.await_args.kwargs['trace_data'][-1]['phase'] == 'response'
    assert metrics['tool_count'] == 0
    assert not reflection.called
