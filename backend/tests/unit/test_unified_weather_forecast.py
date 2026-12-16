import json
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
import app.models
from app.mcp.tools import register_all_tools
from app.mcp.tools import weather_tool, forecast_tool
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.catalog import UnifiedToolCatalog
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS
from app.agents.unified_router import SharedPreLLMRouter, FarmDeviceInventory, FarmInventoryRecord
from app.agents.shared_orchestrator import format_simple_operational_tool_response


def test_only_one_forecast_tool_exposes_both_modes():
    register_all_tools()
    assert tool_registry.get_tool('forecast.predict_environment') is None
    tool = tool_registry.get_tool('weather.get_forecast')
    assert tool.inputSchema.properties['granularity']['enum'] == ['daily', 'hourly']
    assert tool.inputSchema.properties['hours_ahead']['maximum'] == 72


@pytest.mark.asyncio
async def test_daily_forecast_preserves_existing_cache_contract(monkeypatch):
    monkeypatch.setattr(weather_tool, '_fetch_weather_cache_for_farm', AsyncMock(return_value={
        '_farm_name': 'Test Farm', 'source': 'open-meteo', 'daily_records': [
            {'date': '2026-12-06', 'is_forecast': True, 'tmin_c': 24, 'tmax_c': 31, 'rain_mm': 18, 'et0_fao_reference_mm': 4.1},
        ],
    }))
    result = await weather_tool.get_weather_forecast(days=3)
    payload = json.loads(result.content[0]['text'])
    assert payload['granularity'] == 'daily'
    assert payload['forecast'][0]['rain_mm'] == 18
    assert payload['forecast'][0]['et0_mm'] == 4.1
    formatted = format_simple_operational_tool_response('weather.get_forecast', payload, '', [])
    assert '2026-12-06' in formatted and '| 18.0 |' in formatted


@pytest.mark.asyncio
async def test_hourly_forecast_uses_farm_gps_and_real_api_shape(monkeypatch):
    farm_id = uuid4()
    @asynccontextmanager
    async def session():
        yield SimpleNamespace(get=AsyncMock(return_value=SimpleNamespace(name='Test Farm', latitude=10.5, longitude=106.2)))
    monkeypatch.setattr(forecast_tool, 'get_session_context', session)
    response = Mock()
    response.raise_for_status.return_value = None
    response.json.return_value = {'hourly': {
        'time': ['2026-12-06T10:00', '2026-12-06T11:00'],
        'temperature_2m': [33, 29], 'relative_humidity_2m': [70, 50],
        'wind_speed_10m': [1.8, 2.2], 'precipitation': [0.0, 8.5],
    }}
    get = AsyncMock(return_value=response)
    monkeypatch.setattr(forecast_tool.httpx.AsyncClient, 'get', get)
    context = ToolExecutionContext(user_id=uuid4(), user_role='FARMER', permissions=ROLE_PERMISSIONS[UserRole.FARMER], active_farm_id=farm_id, allowed_farm_ids={farm_id})
    token = current_tool_context.set(context)
    try:
        result = await weather_tool.get_weather_forecast(farm_id=str(farm_id), granularity='hourly', hours_ahead=999)
    finally:
        current_tool_context.reset(token)
    assert not result.isError
    assert get.call_args.kwargs['params']['forecast_hours'] == 72
    assert get.call_args.kwargs['params']['latitude'] == 10.5
    assert get.call_args.kwargs['params']['hourly'] == (
        'temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation'
    )
    assert get.call_args.kwargs['params']['wind_speed_unit'] == 'ms'
    assert get.call_args.kwargs['params']['precipitation_unit'] == 'mm'
    payload = json.loads(result.content[0]['text'])
    assert payload['source'] == 'open-meteo'
    assert payload['granularity'] == 'hourly'
    assert payload['forecast'][0]['temperature'] == 33
    assert payload['forecast'][1]['humidity'] == 50
    assert payload['forecast'][0]['wind_speed_10m_ms'] == 1.8
    assert payload['forecast'][1]['precipitation_mm'] == 8.5
    formatted = format_simple_operational_tool_response('weather.get_forecast', payload, '', [])
    assert '2026-12-06T10:00' in formatted and 'Cảnh báo nhiệt cao' in formatted
    assert '| 1.8 | 0.0 |' in formatted
    assert 'không phải số đo' in formatted


@pytest.mark.asyncio
async def test_hourly_forecast_rejects_empty_farm_scope_before_network(monkeypatch):
    get = AsyncMock()
    monkeypatch.setattr(forecast_tool.httpx.AsyncClient, 'get', get)
    token = current_tool_context.set(ToolExecutionContext(user_id=uuid4(), user_role='FARMER', permissions=set(), allowed_farm_ids=set()))
    try:
        result = await weather_tool.get_weather_forecast(farm_id=str(uuid4()), granularity='hourly')
    finally:
        current_tool_context.reset(token)
    assert result.isError
    get.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize('question,mode,value', [('Dự báo thời tiết 3 ngày tới', 'daily', 3), ('Dự báo nhiệt độ và độ ẩm trong 12 giờ tới', 'hourly', 12)])
@pytest.mark.parametrize('role', [UserRole.FARMER, UserRole.AGRICULTURAL_EXPERT])
async def test_both_forecast_questions_route_to_same_tool(question, mode, value, role):
    register_all_tools()
    farm_id = uuid4()
    context = ToolExecutionContext(user_id=uuid4(), user_role=role.value, permissions=ROLE_PERMISSIONS[role], active_farm_id=farm_id, allowed_farm_ids={farm_id})
    snapshot = await UnifiedToolCatalog().build_snapshot(context=context, registry=tool_registry, db_tools_override=[], connected_servers_override=set(), oauth_state_override={})
    inventory = FarmDeviceInventory(farms=[FarmInventoryRecord(id=farm_id, name='Test Farm', location='Test')], devices=[])
    decision = await SharedPreLLMRouter().route(question, context=context, catalog_snapshot=snapshot, inventory_override=inventory)
    assert decision.primary_tool_name == 'weather.get_forecast'
    assert decision.resolved_arguments['granularity'] == mode
    assert decision.resolved_arguments['days' if mode == 'daily' else 'hours_ahead'] == value
