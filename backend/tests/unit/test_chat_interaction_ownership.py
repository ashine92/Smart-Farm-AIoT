"""Real message persistence with simulated approvals; no farm/device mutation."""
from types import SimpleNamespace as NS
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from app.core.action_confirmation import create_pending_action, get_pending_action, _pending_actions, turn_owner
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.models.chat_history import ChatMessage
from app.models.user import User
from app.models.enums import UserRole
from app.repositories.chat_history_repository import ChatHistoryRepository
from app.services.chat_interaction_history import persist_assistant, save_action_outcome, hydrate_messages, record_action_response


@pytest.fixture
async def owned(db_session):
    user = User(id=uuid4(), username='owner', email='owner@example.test', full_name='Test Owner', hashed_password='test-only', role=UserRole.ADMIN, is_active=True)
    db_session.add(user)
    await db_session.commit()
    sid, request = str(uuid4()), str(uuid4())
    token = current_tool_context.set(ToolExecutionContext(user_id=user.id, user_role='ADMIN', permissions=set(),
                                                         conversation_id=sid, request_id=request))
    action_id = create_pending_action('fixture.write', {'latitude': 0, 'longitude': 106}, str(user.id), session_id=sid)
    pending = get_pending_action(action_id)
    pending.interaction = {'kind': 'approval', 'action_id': action_id, 'title': 'GPS mô phỏng', 'status': 'PENDING',
                           'proposed_coordinates': {'latitude': 0, 'longitude': 106}}
    repo = ChatHistoryRepository(db_session)
    message = await persist_assistant(repo, sid, str(user.id), 'Giải thích A', [], {'request_id': request, 'interaction_pending': True}, 0)
    await db_session.commit()
    yield NS(db=db_session, user=user, sid=sid, request=request, pending=pending, repo=repo, message=message)
    current_tool_context.reset(token)
    for key, value in list(_pending_actions.items()):
        if value.user_id == str(user.id):
            _pending_actions.pop(key, None)


@pytest.mark.asyncio
async def test_late_approval_and_resume_update_original_row_before_b_without_appending(owned):
    a = owned.message
    created_at = a.created_at
    b_request = str(uuid4())
    b = await persist_assistant(owned.repo, owned.sid, str(owned.user.id), 'Nội dung B', [], {'request_id': b_request}, 0)
    await owned.db.commit()
    owned.pending.status = 'EXECUTED'
    outcome = {'message': 'Kết quả A mô phỏng', 'trace': [{'phase': 'execution', 'request_id': owned.request}]}
    await save_action_outcome(owned.db, owned.pending, outcome)
    await save_action_outcome(owned.db, owned.pending, outcome)  # Duplicate API delivery.
    await persist_assistant(owned.repo, owned.sid, str(owned.user.id), 'Tổng hợp A', outcome['trace'],
                            {'request_id': owned.request, 'resume_action_id': owned.pending.action_id}, 0)
    await owned.db.commit()
    rows = (await owned.db.execute(select(ChatMessage).order_by(ChatMessage.created_at))).scalars().all()
    assert [row.id for row in rows] == [a.id, b.id]
    assert a.created_at == created_at and a.content == 'Giải thích A'
    assert a.metrics['interactions'][0]['status'] == 'EXECUTED'
    assert len(a.metrics['continuations']) == 1
    assert a.metrics['continuations'][0]['message'] == outcome['message']
    assert 'interactions' not in b.metrics and b.content == 'Nội dung B'
    assert str(a.id) == turn_owner(owned.sid, owned.request)['assistant_message_id']


@pytest.mark.asyncio
@pytest.mark.parametrize('status', ['DECLINED', 'EXPIRED', 'CANCELLED', 'FAILED', 'EXECUTED'])
async def test_terminal_snapshot_survives_restart_at_same_owner_and_frozen_parameters(owned, status):
    owned.pending.status = status
    await save_action_outcome(owned.db, owned.pending, {'message': status})
    _pending_actions.pop(owned.pending.action_id)
    hydrate_messages([owned.message], owned.user.id, owned.sid)
    item = owned.message.metrics['interactions'][0]
    assert item['status'] == status
    assert item['assistant_message_id'] == str(owned.message.id)
    assert item['proposed_coordinates'] == {'latitude': 0, 'longitude': 106}


@pytest.mark.asyncio
async def test_pending_snapshot_becomes_expired_after_restart_without_recreating_token(owned, monkeypatch):
    _pending_actions.pop(owned.pending.action_id)
    monkeypatch.setattr('app.core.action_confirmation.create_pending_action', lambda *a, **k: pytest.fail('GET must never create action'))
    hydrate_messages([owned.message], owned.user.id, owned.sid)
    item = owned.message.metrics['interactions'][0]
    assert item['status'] == 'EXPIRED' and item['resumable'] is False
    assert owned.message.content == 'Giải thích A'


@pytest.mark.asyncio
async def test_child_approval_response_inherits_original_owner_and_is_persisted(owned):
    child_id = create_pending_action('fixture.next', {}, str(owned.user.id), session_id=owned.sid)
    child = get_pending_action(child_id)
    child.interaction = {'kind': 'approval', 'action_id': child_id, 'title': 'Bước tiếp theo', 'status': 'PENDING'}
    owned.pending.status = 'EXECUTED'

    @record_action_response
    async def response(request, current_user, db):
        return {'status': 'EXECUTED', 'message': 'Đã chọn, cần xác nhận tiếp', 'interaction': child.interaction}

    result = await response(NS(action_id=owned.pending.action_id, session_id=owned.sid), owned.user, owned.db)
    assert result['interaction']['request_id'] == owned.request
    assert result['interaction']['assistant_message_id'] == str(owned.message.id)
    assert len(owned.message.metrics['interactions']) == 2
    assert all(item['assistant_message_id'] == str(owned.message.id) for item in owned.message.metrics['interactions'])


@pytest.mark.asyncio
async def test_history_api_rejects_foreign_session_before_hydrating_actions(owned):
    from app.api.v1.chat import get_session
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        await get_session(UUID(owned.sid), owned.db, NS(id=uuid4()))
    assert error.value.status_code == 403


def test_request_dedup_is_scoped_to_session_and_owner():
    user, request = uuid4(), str(uuid4())
    token = current_tool_context.set(ToolExecutionContext(user_id=user, user_role='ADMIN', permissions=set(), request_id=request))
    try:
        first = create_pending_action('fixture.write', {}, str(user), session_id='first')
        second = create_pending_action('fixture.write', {}, str(user), session_id='second')
        assert first != second
        assert create_pending_action('fixture.write', {}, str(user), session_id='first') == first
    finally:
        current_tool_context.reset(token)
        for key, value in list(_pending_actions.items()):
            if value.user_id == str(user):
                _pending_actions.pop(key, None)


@pytest.mark.asyncio
@pytest.mark.parametrize('already_streaming', [True, False])
async def test_resumed_execution_never_overwrites_or_removes_live_b_stop_event(already_streaming):
    import asyncio
    from app.agents.qwen_loop import execute_pending_call
    from app.mcp.core.types import MCPToolResult
    b_stop, a_stop = asyncio.Event(), asyncio.Event()
    elapsed_charges = []
    agent = NS(_stop_events={'session': b_stop} if already_streaming else {})
    turn = NS(agent=agent, stop=a_stop, state=NS(remaining=30), pending_tool_call_id='a-call', _finalization_reserve=0,
              cfg=lambda key, default: default, trace=lambda *args, **kwargs: None,
              charge_elapsed=elapsed_charges.append)
    pending = NS(qwen_turn=turn, session_id='session', action_id='fixture', tool_call_id='a-call', tool_name='fixture.write', arguments={})

    async def operation():
        assert agent._stop_events['session'] is (b_stop if already_streaming else a_stop)
        agent._stop_events['session'] = b_stop  # B may begin while A is executing.
        return MCPToolResult.json_result({'mock': True})

    result = await execute_pending_call(pending, operation())
    assert len(elapsed_charges) == 1 and elapsed_charges[0] >= 0
    assert not result.isError
    assert agent._stop_events['session'] is b_stop
    assert not a_stop.is_set()


@pytest.mark.asyncio
async def test_direct_cloud_repository_write_gets_same_owner_as_sse(owned):
    request = str(uuid4())
    token = current_tool_context.set(ToolExecutionContext(user_id=owned.user.id, user_role='ADMIN', permissions=set(),
                                                         conversation_id=owned.sid, request_id=request))
    try:
        message = await owned.repo.add_message(session_id=owned.sid, user_id=str(owned.user.id), role='assistant',
                                               content='Cloud reply', metrics={'provider': 'azure'})
        await owned.db.commit()
        assert str(message.id) == turn_owner(owned.sid, request)['assistant_message_id']
        assert message.metrics['request_id'] == request
        assert message.metrics['provider'] == 'azure'
        assert 'interactions' not in message.metrics
    finally:
        current_tool_context.reset(token)


def test_late_disconnect_stop_for_a_never_signals_b():
    import asyncio
    from app.agents.farm_agent import FarmAgent
    agent = FarmAgent.__new__(FarmAgent)
    a, b = asyncio.Event(), asyncio.Event()
    agent._stop_events = {'session': b}
    agent._request_stop_events = {('session', 'a'): a, ('session', 'b'): b}
    agent.request_stop('session', 'a')
    assert a.is_set() and not b.is_set()
    agent.request_stop('session', 'old-unknown-turn')
    assert not b.is_set()


@pytest.mark.asyncio
async def test_stop_api_refuses_another_users_session(owned):
    from app.api.v1.chat import stop_generation, StopRequest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as error:
        await stop_generation(StopRequest(session_id=owned.sid), NS(id=uuid4()), owned.db)
    assert error.value.status_code == 403


@pytest.mark.asyncio
async def test_resume_keeps_legacy_message_id_from_trusted_metadata(owned):
    request, message_id = str(uuid4()), uuid4()
    legacy = ChatMessage(id=message_id, session_id=UUID(owned.sid), role='assistant', content='Legacy A', metrics={'request_id': request})
    owned.db.add(legacy)
    await owned.db.commit()
    token = current_tool_context.set(ToolExecutionContext(user_id=owned.user.id, user_role='ADMIN', permissions=set(),
                                                         conversation_id=owned.sid, request_id=request))
    try:
        action_id = create_pending_action('fixture.legacy', {}, str(owned.user.id), session_id=owned.sid)
        pending = get_pending_action(action_id)
        pending.assistant_message_id = str(message_id)
        pending.status = 'EXECUTED'
        result = await persist_assistant(owned.repo, owned.sid, str(owned.user.id), 'Resumed A', [],
                                        {'request_id': request, 'resume_action_id': action_id}, 0)
        await owned.db.commit()
        assert result.id == message_id and result.content == 'Legacy A'
        assert len((await owned.db.execute(select(ChatMessage))).scalars().all()) == 2
    finally:
        current_tool_context.reset(token)


@pytest.mark.asyncio
@pytest.mark.parametrize('foreign', [False, True])
async def test_action_http_error_exposes_snapshot_only_to_owner(owned, foreign):
    import json
    from fastapi import HTTPException
    from starlette.requests import Request
    from app.core.exceptions import http_exception_handler

    @record_action_response
    async def operation(request, current_user, db):
        owned.pending.status = 'EXPIRED'
        raise HTTPException(409, 'Expired', headers={'X-Test': 'preserved'})

    with pytest.raises(HTTPException) as caught:
        await operation(NS(action_id=owned.pending.action_id, session_id=owned.sid),
                        NS(id=uuid4()) if foreign else owned.user, owned.db)
    response = await http_exception_handler(Request({'type': 'http', 'path': '/actions/confirm',
                                                     'headers': [], 'scheme': 'http', 'server': ('test', 80)}), caught.value)
    body = json.loads(response.body)
    assert response.status_code == 409 and response.headers['X-Test'] == 'preserved'
    assert body['detail'] == 'Expired'
    if foreign:
        assert 'action' not in body
    else:
        assert body['action']['status'] == 'EXPIRED'
        assert body['action']['assistant_message_id'] == str(owned.message.id)
        assert body['action']['request_id'] == owned.request
