"""Catalog HTTP regression: real SQL/projections, no business tool execution."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from fastapi import FastAPI
from sqlalchemy import event, insert
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.api.v1.chat import router
from app.core.dependencies import get_current_user, get_db
from app.mcp.core.catalog import UnifiedToolCatalog, CatalogUnavailableError
from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.tool_registry import ToolRegistry
from app.models.enums import UserRole
from app.models.mcp_tool import McpTool
from app.models.mcp_server import McpServer
from app.models.user_notion_connection import UserNotionConnection
from app.models.user_google_connection import UserGoogleConnection


@pytest_asyncio.fixture
async def catalog_db(monkeypatch):
    monkeypatch.delenv('SKIP_DB_LOGGING',raising=False)
    engine=create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as conn:
        for model in (McpTool,McpServer,UserNotionConnection,UserGoogleConnection):
            await conn.run_sync(lambda c,m=model:m.__table__.create(c))
    statements=[]
    event.listen(engine.sync_engine,'before_cursor_execute',lambda c,cur,s,p,ctx,m:statements.append(s))
    async with async_sessionmaker(engine,expire_on_commit=False)() as db:
        yield db,statements
    await engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize('status,expired,refresh,drive,expected',[
    ('CONNECTED',False,None,True,(True,True)),
    ('CONNECTED',True,None,True,(False,False)),
    ('CONNECTED',True,'',True,(False,False)),
    ('connected',True,'SIMULATED-refresh',True,(True,True)),
    ('DISCONNECTED',False,'SIMULATED-refresh',True,(False,False)),
    ('CONNECTED',False,None,False,(True,False)),
])
async def test_oauth_projection_preserves_expiry_scope_and_never_loads_secrets(catalog_db,status,expired,refresh,drive,expected):
    db,statements=catalog_db;uid=uuid4()
    expires=datetime.now(timezone.utc)+timedelta(hours=-1 if expired else 1)
    common=dict(user_id=uid,encrypted_access_token='SIMULATED-not-a-token',
                encrypted_refresh_token=refresh,token_expires_at=expires)
    await db.execute(insert(UserNotionConnection).values(**common,connection_status=status))
    await db.execute(insert(UserGoogleConnection).values(**common,drive_status=status,has_drive_access=drive))
    await db.commit();statements.clear()
    ctx=ToolExecutionContext(user_id=uid,user_role='FARMER',permissions=set())
    _,_,ready=await UnifiedToolCatalog()._load_runtime_db_state(ctx,db_session=db)
    assert (ready['notion'],ready['google_drive'])==expected
    assert len(statements)==2
    assert not any('JOIN users' in s or 'encrypted_access_token' in s or 'hashed_password' in s or 'mcp_servers.env' in s for s in statements)
    ctx.user_id=uuid4()
    assert (await UnifiedToolCatalog()._load_runtime_db_state(ctx,db_session=db))[2]=={'notion':False,'google_drive':False}


def http_app(db,user):
    app=FastAPI();app.include_router(router,prefix='/api/v1')
    async def session():yield db
    async def identity():return user
    app.dependency_overrides[get_db]=session
    app.dependency_overrides[get_current_user]=identity
    return app


@pytest.mark.asyncio
async def test_chat_tools_is_read_only_reuses_request_session_and_keeps_rbac(catalog_db,monkeypatch):
    db,statements=catalog_db
    registry=ToolRegistry()
    for name,permission in [('fixture.view','farm.view'),('fixture.admin','user.manage'),('fixture.disabled','farm.view')]:
        registry.register(name,'SIMULATED listing',lambda:None,required_permission=permission)
    monkeypatch.setattr('app.mcp.core.tool_registry.tool_registry',registry)
    monkeypatch.setattr('app.services.mcp_tool_service.McpToolService.sync_registered_tools',AsyncMock(side_effect=AssertionError('GET must not sync/write')))
    @asynccontextmanager
    async def no_extra_session():
        raise AssertionError('Must reuse the request session')
        yield
    monkeypatch.setattr('app.core.database.get_session_context',no_extra_session)
    await db.execute(insert(McpTool).values(name='fixture.disabled',description='Disabled',enabled=False))
    await db.commit();statements.clear()
    app=http_app(db,NS(id=uuid4(),role=UserRole.FARMER,farm_id=None))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        response=await client.get('/api/v1/chat/tools')
    assert response.status_code==200,response.text
    assert [t['name'] for t in response.json()['data']]==['fixture.view']
    assert len(statements)==2 and all(s.lstrip().upper().startswith('SELECT') for s in statements)
    assert not any('input_schema' in s or 'output_schema' in s or 'metadata_config' in s for s in statements)


@pytest.mark.asyncio
async def test_catalog_timeout_is_503_not_permissive_empty_success_or_500(catalog_db,monkeypatch):
    db,_=catalog_db
    monkeypatch.setattr(db,'execute',AsyncMock(side_effect=TimeoutError('SIMULATED database delay')))
    app=http_app(db,NS(id=uuid4(),role=UserRole.ADMIN,farm_id=None))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        response=await client.get('/api/v1/chat/tools')
    assert response.status_code==503
    assert response.json()['detail']['code']=='CATALOG_UNAVAILABLE'
    assert response.headers['retry-after']=='1'
    assert 'data' not in response.json() and 'SIMULATED database delay' not in response.text


@pytest.mark.asyncio
async def test_cancellation_remains_cancellation(catalog_db,monkeypatch):
    db,_=catalog_db
    monkeypatch.setattr(db,'execute',AsyncMock(side_effect=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):
        await UnifiedToolCatalog()._load_runtime_db_state(None,db_session=db)


@pytest.mark.asyncio
async def test_ui_projection_omits_blobs_but_agent_schema_and_fresh_enabled_state_survive(catalog_db):
    db,statements=catalog_db
    schema={'type':'object','properties':{'actual_parameter':{'type':'string'}}}
    await db.execute(insert(McpTool).values(name='fixture.remote',description='SIMULATED',input_schema=schema,
                     output_schema={'unused':'x'*100000},metadata_config={'unused':'x'*100000},enabled=True))
    await db.commit();catalog=UnifiedToolCatalog();statements.clear()
    full=(await catalog._load_runtime_db_state(None,db_session=db))[0]
    assert full[0].input_schema==schema
    lean=(await catalog._load_runtime_db_state(None,db_session=db,include_schemas=False))[0]
    assert not hasattr(lean[0],'input_schema')
    assert not any('output_schema' in s or 'metadata_config' in s for s in statements)
    from sqlalchemy import update
    await db.execute(update(McpTool).values(enabled=False));await db.commit()
    assert (await catalog._load_runtime_db_state(None,db_session=db,include_schemas=False))[0][0].enabled is False


@pytest.mark.asyncio
async def test_runtime_schema_projection_keeps_external_schemas_and_fresh_disablement(catalog_db):
    db,_=catalog_db
    schema={'type':'object','properties':{'live_parameter':{'type':'string'}}}
    for name in ('fixture.local','fixture.external'):
        await db.execute(insert(McpTool).values(name=name,description='SIMULATED',input_schema=schema,enabled=True))
    await db.commit()
    catalog=UnifiedToolCatalog()
    rows,_,_=await catalog._load_runtime_db_state(None,db_session=db,runtime_names={'fixture.local'})
    by_name={row.name:row for row in rows}
    assert by_name['fixture.local'].input_schema is None
    assert by_name['fixture.external'].input_schema==schema
    from sqlalchemy import update
    await db.execute(update(McpTool).where(McpTool.name=='fixture.local').values(enabled=False));await db.commit()
    rows,_,_=await catalog._load_runtime_db_state(None,db_session=db,runtime_names={'fixture.local'})
    assert next(row for row in rows if row.name=='fixture.local').enabled is False
