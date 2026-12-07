"""Regression: completed deterministic routes must save their assistant reply."""
import asyncio
import json
import time
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import pytest
import app.models  # Register models before importing memory/agent modules.
from app.agents import shared_orchestrator as orchestrator
from app.agents.unified_router import PreLLMRouteDecision, RouteMode
from app.models.chat_history import ChatMessage
from app.repositories.chat_history_repository import ChatHistoryRepository
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker


@pytest.mark.asyncio
@pytest.mark.parametrize('provider', ['ollama', 'azure'])
@pytest.mark.parametrize('sensor_query', [False, True])
async def test_completed_reply_is_saved_with_trace(provider, sensor_query):
    route = PreLLMRouteDecision(
        mode=RouteMode.DIRECT_TOOL if sensor_query else RouteMode.DIRECT_RESPONSE,
        intent='sensor_query' if sensor_query else 'greeting',
        reason_code='TEST', response_message='Xin chào',
        primary_tool_name='database.query_sensors' if sensor_query else None,
        resolved_arguments={'hours': 24}, requested_metrics=['soil_moisture'],
    )
    agent = SimpleNamespace(
        active_provider=provider, _get_active_model_name=lambda: 'test-model',
        _clean_response_for_storage=lambda value: value,
        _log_observability=Mock(),
    )
    db = SimpleNamespace(commit=AsyncMock())
    repo = SimpleNamespace(add_message=AsyncMock())

    @asynccontextmanager
    async def database():
        yield db

    tool_result = SimpleNamespace(content=[{'text': json.dumps([])}], isError=False)
    with patch.object(orchestrator.SkillRouter, 'route_query', return_value=SimpleNamespace(selected_skill='farm-research')), \
         patch.object(orchestrator.SkillLoader, 'load_skill', return_value=None), \
         patch.object(orchestrator.tool_registry, 'execute', AsyncMock(return_value=tool_result)), \
         patch.object(orchestrator, 'get_session_context', database), \
         patch.object(orchestrator, 'ChatHistoryRepository', return_value=repo):
        chunks = [chunk async for chunk in orchestrator.execute_non_llm_or_deterministic_route(
            agent=agent, pre_route=route, user_message='Độ ẩm đất hiện tại?' if sensor_query else 'Xin chào',
            session_id='test-session', user_id='test-user', farm_id='', chat_service=None,
            db_history=[], stop_event=asyncio.Event(), selected_doc_ids=None,
            start_time=time.time(), routing_ms=0, memory_context='',
        )]
    saved = repo.add_message.call_args.kwargs
    assert saved['role'] == 'assistant'
    assert saved['content'].strip()
    assert saved['content'] in ''.join(chunks)
    if sensor_query:
        assert saved['trace_data'][0]['tool'] == 'database.query_sensors'
        assert 'sensor_ledger' in saved['trace_data'][0]
    assert saved['metrics']['provider'] == provider
    db.commit.assert_awaited_once()


@pytest.mark.asyncio
async def test_persistence_failure_is_reported():
    @asynccontextmanager
    async def broken_database():
        raise RuntimeError('database unavailable')
        yield

    with patch.object(orchestrator, 'get_session_context', broken_database):
        with pytest.raises(RuntimeError, match='Không thể lưu'):
            await orchestrator._persist_turn_message(
                session_id='test-session', user_id='test-user', content='reply',
                tool_trace=[], metrics={}, token_count=None,
            )


@pytest.mark.asyncio
async def test_sensor_reply_survives_database_session_reload():
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    factory = async_sessionmaker(engine, expire_on_commit=False)
    session_id, user_id = uuid4(), uuid4()
    trace = [{'tool': 'database.query_sensors', 'sensor_ledger': {'overall_temporal_status': 'NO_DATA', 'primary_rows': []}}]
    try:
        async with engine.begin() as connection:
            await connection.run_sync(ChatMessage.__table__.create)

        @asynccontextmanager
        async def database():
            async with factory() as db:
                yield db

        def repository(db):
            repo = ChatHistoryRepository(db)
            # Only the message table is needed for this isolated persistence test.
            repo.session_repo.get_by_id = AsyncMock(return_value=SimpleNamespace(title='Sensor history'))
            return repo

        with patch.object(orchestrator, 'get_session_context', database), \
             patch.object(orchestrator, 'ChatHistoryRepository', side_effect=repository):
            await orchestrator._persist_turn_message(
                session_id=str(session_id), user_id=str(user_id), content='Độ ẩm đất: 55%',
                tool_trace=trace, metrics={'token_usage': {'total_tokens': 'UNKNOWN'}}, token_count=None,
            )
        async with factory() as reloaded_db:
            saved = (await reloaded_db.execute(select(ChatMessage).where(ChatMessage.session_id == session_id))).scalar_one()
            assert saved.content == 'Độ ẩm đất: 55%'
            assert saved.role == 'assistant'
            assert saved.trace_data == trace
            assert saved.metrics['token_usage']['total_tokens'] == 'UNKNOWN'
    finally:
        await engine.dispose()
