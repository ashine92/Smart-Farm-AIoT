"""Retiring roles/tools must preserve account access and historical audit rows."""
import asyncio
from uuid import uuid4

import app.models
import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from pydantic import ValidationError

from app.models.enums import UserRole
from app.models.farm import Farm
from app.models.user import User
from app.models.mcp_tool import McpTool, ToolExecution
from app.schemas.user import UserRoleUpdate
from app.core.permissions import ROLE_PERMISSIONS
from app.services.legacy_configuration_cleanup import retire_legacy_configuration
from app.mcp.tools import register_all_tools
from app.mcp.core.tool_registry import tool_registry
from app.agents.handlers import handle_generate_qr
from app.agents.unified_router import PreLLMRouteDecision, RouteMode, SharedPreLLMRouter
from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.catalog import CatalogSnapshot


def test_only_four_roles_and_retired_tools_not_executable():
    assert {role.value for role in UserRole} == {'ADMIN', 'FARM_MANAGER', 'FARMER', 'AGRICULTURAL_EXPERT'}
    assert set(ROLE_PERMISSIONS) == set(UserRole)
    with pytest.raises(ValidationError):
        UserRoleUpdate(role='VIEWER')
    register_all_tools()
    assert tool_registry.get_tool('qr.generate') is None
    assert tool_registry.get_tool('vision.detect_disease') is None
    assert tool_registry.get_tool('device.get_detail') is None
    assert tool_registry.get_tool('database.get_device_detail') is None
    assert tool_registry.get_tool('classify_pineapple_disease') is not None


@pytest.mark.asyncio
async def test_qr_requests_are_explicitly_unsupported():
    result = await handle_generate_qr(None, '')
    assert result.status == 'unsupported'
    assert result.trace == []
    context = ToolExecutionContext(user_id=uuid4(), user_role='ADMIN', permissions=ROLE_PERMISSIONS[UserRole.ADMIN])
    decision = await SharedPreLLMRouter().route(
        'Tạo mã QR cho lô dứa', context=context, catalog_snapshot=CatalogSnapshot(),
    )
    assert decision.mode == RouteMode.DENY
    assert decision.reason_code == 'UNSUPPORTED_FEATURE:QR_GENERATION'


@pytest.mark.asyncio
async def test_cleanup_converts_users_and_preserves_audit_with_foreign_keys(tmp_path):
    engine = create_async_engine(f'sqlite+aiosqlite:///{(tmp_path / "retirement.db").as_posix()}')
    @event.listens_for(engine.sync_engine, 'connect')
    def foreign_keys(connection, _):
        connection.execute('PRAGMA foreign_keys=ON')
    factory = async_sessionmaker(engine, expire_on_commit=False)
    user_ids = [uuid4(), uuid4()]
    farm_id = uuid4()
    try:
        async with engine.begin() as connection:
            for table in [Farm.__table__, User.__table__, McpTool.__table__, ToolExecution.__table__]:
                await connection.run_sync(table.create)
        async with factory() as db:
            db.add(Farm(id=farm_id, name='Test Farm', location='Test location'))
            await db.flush()
            for i, uid in enumerate(user_ids):
                db.add(User(id=uid, username=f'legacy_{i}', email=f'legacy_{i}@example.com', full_name='Legacy user', hashed_password='test', role='VIEWER', farm_id=farm_id, is_active=True))
            for name in ['qr.generate', 'vision.detect_disease', 'forecast.predict_environment', 'device.get_detail', 'database.get_device_detail', 'classify_pineapple_disease', 'weather.get_forecast']:
                tool = McpTool(id=uuid4(), name=name, description=name, input_schema={})
                db.add(tool)
                await db.flush()
                db.add(ToolExecution(execution_id=name, tool_id=tool.id, tool_name=name, status='SUCCESS', started_at=1.0, input_data={'test': True}, output_data={'result': 'preserved'}))
            await db.commit()
        async with factory() as db:
            summary = await retire_legacy_configuration(db)
            await db.commit()
            assert summary == {'users_migrated': 2, 'audit_links_detached': 5, 'tools_removed': 5}
        async with factory() as db:
            users = list((await db.execute(select(User))).scalars())
            assert {user.id for user in users} == set(user_ids)
            assert all(user.role == 'FARMER' and user.is_active and user.farm_id == farm_id for user in users)
            assert set((await db.execute(select(McpTool.name))).scalars()) == {'classify_pineapple_disease', 'weather.get_forecast'}
            history = list((await db.execute(select(ToolExecution))).scalars())
            assert len(history) == 7
            assert all(row.status == 'SUCCESS' and row.output_data == {'result': 'preserved'} for row in history)
            assert all(row.tool_id is None for row in history if row.tool_name not in ('classify_pineapple_disease', 'weather.get_forecast'))
            assert await retire_legacy_configuration(db) == {'users_migrated': 0, 'audit_links_detached': 0, 'tools_removed': 0}
    finally:
        await engine.dispose()
