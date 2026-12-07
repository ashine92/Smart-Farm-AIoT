import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
import pytest_asyncio
import app.models
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from app.core import database
from app.mcp.core.catalog import UnifiedToolCatalog
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import ToolRegistry
from app.mcp.core.types import MCPToolResult
from app.models.mcp_tool import McpTool, ToolExecution
from app.schemas.mcp_tool import McpToolUpdate
from app.services.mcp_tool_service import McpToolService
from app.services.mcp_tool_sync_service import reconcile_mcp_tools


@pytest_asyncio.fixture
async def store(monkeypatch, tmp_path):
    monkeypatch.delenv('SKIP_DB_LOGGING', raising=False)
    engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "mcp.db").as_posix()}')
    async with engine.begin() as conn:
        await conn.run_sync(McpTool.__table__.create)
        await conn.run_sync(ToolExecution.__table__.create)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def session():
        async with factory() as db:
            yield db
            await db.commit()

    monkeypatch.setattr(database, 'get_session_context', session)
    ctx = ToolExecutionContext(user_id=uuid4(), user_role='ADMIN', permissions=set(), conversation_id='chat-test', active_farm_id=uuid4())
    token = current_tool_context.set(ctx)
    try:
        yield session, ctx
    finally:
        current_tool_context.reset(token)
        await engine.dispose()


@pytest.mark.parametrize('outcome', ['SUCCESS', 'FAILED', 'TIMEOUT', 'EXCEPTION'])
async def test_chat_tool_terminal_status_and_context_are_persisted(store, outcome):
    session, ctx = store
    calls = 0

    async def handler():
        nonlocal calls
        calls += 1
        if outcome == 'TIMEOUT':
            await asyncio.sleep(5)
        if outcome == 'EXCEPTION':
            raise ValueError('test failure')
        return MCPToolResult.error('failed') if outcome == 'FAILED' else MCPToolResult.text('OK')

    registry = ToolRegistry()
    registry.register('test.echo', 'Test tool', handler, aliases=['test_echo'])
    async with session() as db:
        db.add(McpTool(name='test.echo', description='Test tool', input_schema={}, enabled=True))
    result = await registry.execute('test_echo', {'api_key': 'hidden'}, timeout=1)
    assert calls == 1
    assert result.isError == (outcome != 'SUCCESS')
    async with session() as db:
        row = (await db.execute(select(ToolExecution))).scalar_one()
        assert row.status == ('FAILED' if outcome == 'EXCEPTION' else outcome)
        assert row.tool_name == 'test.echo'
        assert row.tool_id is not None
        assert row.completed_at is not None
        assert row.conversation_id == 'chat-test'
        assert row.user_id == str(ctx.user_id)
        assert row.farm_id == str(ctx.active_farm_id)
        assert row.input_data['api_key'] == '***REDACTED***'


async def test_toggle_hides_tool_and_blocks_previously_selected_alias(store):
    session, ctx = store
    registry = ToolRegistry()
    calls = []
    async def handler():
        calls.append(True)
        return MCPToolResult.text('OK')
    registry.register('test.echo', 'Echo', handler, aliases=['test_echo'])
    async with session() as db:
        await McpToolService(db).sync_tools([{'name': 'test.echo'}])
        tool = (await db.execute(select(McpTool))).scalar_one()
        tool_id = str(tool.id)
    for enabled in [False, True]:
        async with session() as db:
            await McpToolService(db).update_tool(tool_id, McpToolUpdate(enabled=enabled))
        async with session() as db:
            rows = list((await db.execute(select(McpTool))).scalars())
        snapshot = await UnifiedToolCatalog().build_snapshot(
            context=ctx, registry=registry, db_tools_override=rows,
            connected_servers_override=set(), oauth_state_override={},
        )
        assert [t.name for t in snapshot.get_usable_tools()] == (['test.echo'] if enabled else [])
        result = await registry.execute('test_echo', {})
        assert result.isError == (not enabled)
    assert calls == [True]
    async with session() as db:
        assert [r.status for r in (await db.execute(select(ToolExecution).order_by(ToolExecution.started_at))).scalars()] == ['FAILED', 'SUCCESS']


async def test_missing_initial_audit_is_recreated_without_reexecuting_tool(store, monkeypatch):
    session, _ = store
    attempts, calls = 0, 0
    @asynccontextmanager
    async def flaky_session():
        nonlocal attempts
        attempts += 1
        if attempts == 2:  # Configuration succeeds, initial RUNNING write fails.
            raise RuntimeError('transient audit outage')
        async with session() as db:
            yield db
    monkeypatch.setattr(database, 'get_session_context', flaky_session)
    async def handler():
        nonlocal calls
        calls += 1
        return MCPToolResult.text('OK')
    registry = ToolRegistry()
    registry.register('test.echo', 'Echo', handler)
    result = await registry.execute('test.echo', {})
    assert not result.isError
    assert calls == 1
    async with session() as db:
        assert (await db.execute(select(ToolExecution))).scalar_one().status == 'SUCCESS'


async def test_discovery_preserves_manual_disable_even_when_schema_changes(store):
    session, _ = store
    async with session() as db:
        db.add(McpTool(name='notion_search', remote_tool_name='notion-search', server_id='notion', source_type='EXTERNAL', description='Search', input_schema={}, enabled=False))
    async with session() as db:
        await reconcile_mcp_tools(db, 'notion', [{'name': 'notion-search', 'inputSchema': {'type': 'object', 'properties': {'query': {'type': 'string'}}}}])
    async with session() as db:
        assert (await db.execute(select(McpTool))).scalar_one().enabled is False
