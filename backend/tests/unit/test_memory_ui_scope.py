from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
import httpx
import pytest
from fastapi import FastAPI, HTTPException
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.api.v1 import memory
from app.core.dependencies import get_current_user
from app.models.base import Base
from app.models.user import User
from app.models.farm import Farm
from app.models.chat_history import ChatSession, ChatMessage
from app.models.enums import UserRole
from app.memory.models import AgentMemory
from app.memory.vector_store import FarmMemoryVectorStore


@pytest.fixture
async def memories(tmp_path, monkeypatch):
    engine = create_async_engine('sqlite+aiosqlite:///' + str(tmp_path / 'memory.db'))
    async with engine.begin() as connection:
        await connection.run_sync(lambda conn: Base.metadata.create_all(conn, tables=[Farm.__table__, User.__table__, ChatSession.__table__, ChatMessage.__table__, AgentMemory.__table__]))
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    a, b, farm = uuid4(), uuid4(), uuid4()
    user = NS(id=a, role=UserRole.ADMIN, farm_id=farm)
    async with sessions() as db:
        db.add(Farm(id=farm, name='SIMULATED', location='Fixture'))
        for uid in [a, b]: db.add(User(id=uid, username=str(uid), email=f'{uid}@example.invalid', full_name='Fixture', hashed_password='fixture', role='FARMER'))
        own, other = uuid4(), uuid4()
        for mid, uid in [(own, a), (other, b)]: db.add(AgentMemory(id=mid, user_id=uid, memory_type='farm_fact', subject='Fixture', content='Original', status='active'))
        await db.commit()
    @asynccontextmanager
    async def context():
        async with sessions() as db: yield db
    monkeypatch.setattr(memory, 'get_session_context', context)
    monkeypatch.setattr(memory, 'require_farm_access', AsyncMock())
    vectors = NS(delete_memory=AsyncMock(), upsert_memory=AsyncMock())
    monkeypatch.setattr(FarmMemoryVectorStore, 'get_instance', classmethod(lambda cls: vectors))
    app = FastAPI(); app.include_router(memory.router)
    app.dependency_overrides[get_current_user] = lambda: user
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        yield NS(client=client, user=user, a=a, b=b, own=own, other=other, vectors=vectors, app=app)
    await engine.dispose()


@pytest.mark.asyncio
async def test_memory_buttons_only_read_update_delete_the_authenticated_owner(memories):
    m = memories
    rows = (await m.client.get('/memory')).json()
    assert [row['id'] for row in rows] == [str(m.own)]
    assert (await m.client.get(f'/memory?user_id={m.b}')).status_code == 403
    assert (await m.client.put(f'/memory/{m.other}', json={'content': 'Should fail'})).status_code == 404
    assert (await m.client.delete(f'/memory/{m.other}')).status_code == 404
    assert (await m.client.put(f'/memory/{m.own}', json={'content': 'Corrected'})).status_code == 200
    assert (await m.client.get('/memory')).json()[0]['content'] == 'Corrected'
    cleared = await m.client.delete('/memory')
    assert cleared.status_code == 200 and cleared.json()['deleted_count'] == 1
    m.vectors.delete_memory.assert_awaited_once_with(str(m.own))
    assert (await m.client.get('/memory')).json() == []
    m.user.id = m.b
    assert (await m.client.get('/memory')).json()[0]['id'] == str(m.other)


@pytest.mark.asyncio
async def test_create_and_settings_bind_to_current_account_and_require_auth(memories):
    m = memories
    assert (await m.client.post('/memory', json={'subject': 'New', 'content': 'Mine', 'user_id': str(m.b)})).status_code == 403
    response = await m.client.post('/memory', json={'subject': 'New', 'content': 'Mine'})
    assert response.status_code == 201
    assert len((await m.client.get('/memory')).json()) == 2
    assert (await m.client.put('/memory/settings', json={'chat_summary_enabled': False})).status_code == 200
    assert (await m.client.get('/memory/settings')).json()['chat_summary_enabled'] is False
    m.user.id = m.b
    assert (await m.client.get('/memory/settings')).json()['chat_summary_enabled'] is True
    assert (await m.client.delete(f'/memory?user_id={m.a}')).status_code == 403
    def logged_out(): raise HTTPException(status_code=401)
    m.app.dependency_overrides[get_current_user] = logged_out
    assert (await m.client.get('/memory')).status_code == 401
