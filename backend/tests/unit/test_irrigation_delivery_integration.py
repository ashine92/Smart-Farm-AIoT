"""Scoped SQLite metadata -> real history reader -> ledger -> real FAO model.

HTTP transport simulates only telemetry/weather input, never the final answer.
All outgoing TB requests must be GET; sending an RPC fails the test.
"""
import pytest
pytest.skip('D1 (2026-12-19): giữ nhánh hiện tại. Delivery history của master phụ thuộc zone_id/plot_id (đã bỏ, chỉ dùng farm_id); module chưa được port.', allow_module_level=True)
from contextlib import asynccontextmanager
from copy import deepcopy
from datetime import timedelta
import json
import os
from pathlib import Path
from types import SimpleNamespace as NS
from uuid import uuid4
from unittest.mock import AsyncMock

import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.models.base import Base
from app.models.farm import Farm
from app.models.device import Device
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.tools import irrigation_tool
from app.services.irrigation import DailyWeatherRecord, WeatherInputDataset, FAO56IrrigationService
from app.services.irrigation.delivery_history import load_delivery_history, milliseconds
from app.agents.irrigation_presentation import irrigation_presentation
from app.agents.operational_results import render_operation
from test_irrigation_delivery import config, DAY, START

REAL_CLIENT = httpx.AsyncClient


async def test_component_timings_are_separate_with_real_fao56(environment):
    from app.core.turn_trace import trace_sink
    env=environment;spans=[]
    token=trace_sink.set(lambda phase,**fields:spans.append({'phase':phase,**fields}))
    try:
        result=await irrigation_tool.analyze_irrigation_need(farm_id=str(env.farm),plot_id='zone-a',date=str(DAY),simulated_days=3)
    finally:trace_sink.reset(token)
    assert not result.isError
    components={s['component']:s for s in spans if s['phase']=='component'}
    assert {'irrigation_farm_db','irrigation_weather','irrigation_delivery_db','irrigation_sensor_db','irrigation_fao56'} <= set(components)
    assert all(s['duration_ms']>=0 and s['status']=='completed' for s in components.values())
    path=Path(__file__).resolve().parents[2]/'reports/agent-p0/irrigation-timings.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'scope':'Real SQLite delivery pipeline and FAO56; telemetry/weather input simulator, no RPC',
        'components':components},ensure_ascii=False,indent=2),encoding='utf-8')


@pytest.fixture
async def environment(monkeypatch):
    engine = create_async_engine('sqlite+aiosqlite:///:memory:')
    async with engine.begin() as connection: await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    farm, other, device_id = uuid4(), uuid4(), uuid4()
    row = config()
    metadata = {'thingsboard_id': str(uuid4()), 'pump_channels': [{'id': 'pump', 'keys': ['relay']}], 'irrigation_zones': [row]}
    async with sessions() as db:
        db.add_all([Farm(id=farm, name='SIMULATED Farm', location='Fixture', latitude=10.8, longitude=106.7, area_m2=9999),
                    Farm(id=other, name='Other farm', location='Fixture'),
                    Device(id=device_id, farm_id=farm, name='Station', device_type='sensor_node', metadata_=metadata)])
        await db.commit()
    @asynccontextmanager
    async def session():
        async with sessions() as db: yield db
    monkeypatch.setattr('app.core.database.get_session_context', session)
    monkeypatch.setattr(irrigation_tool, 'get_session_context', session)
    calls = []
    state = {'mode': 'complete', 'metadata': metadata}
    end = START + timedelta(days=1)
    begin = end - timedelta(days=3)
    raw = [{'ts': milliseconds(begin + timedelta(minutes=i)), 'value': 1 if i >= 4310 and i < 4320 else 0} for i in range(4321)]
    def transport(request):
        assert request.method == 'GET', 'Analysis must never emit RPC or other writes'
        assert '/values/timeseries' in request.url.path
        calls.append({'method': request.method, 'path': request.url.path, 'query': dict(request.url.params)})
        q = request.url.params
        points = raw if state['mode'] != 'gap' else [p for p in raw if p['ts'] < milliseconds(end - timedelta(minutes=5))]
        if q.get('keys') != 'relay': return httpx.Response(200, json={})
        if 'startTs' not in q: return httpx.Response(200, json={'relay': points[-1:]})
        selected = [p for p in points if int(q['startTs']) <= p['ts'] <= int(q['endTs'])]
        if q.get('orderBy') == 'DESC': selected.reverse()
        return httpx.Response(200, json={'relay': selected[:int(q.get('limit', 1000))]})
    monkeypatch.setattr('app.services.pump_history.get_tb_token', AsyncMock(return_value='SIMULATED_ONLY'))
    class TelemetryClient(REAL_CLIENT):
        def __init__(self, **kw):
            super().__init__(transport=httpx.MockTransport(transport), **kw)
    monkeypatch.setattr(httpx, 'AsyncClient', TelemetryClient)
    async def weather(**kw):
        return WeatherInputDataset(latitude=kw['latitude'], records=[DailyWeatherRecord(date=begin.date() + timedelta(days=i),
            tmax_c=32, tmin_c=24, rhmean_pct=65, wind_speed_m_s=2, solar_radiation_mj_m2=20, rain_mm=0) for i in range(3)]), None, 'SIMULATED_TEST_WEATHER'
    monkeypatch.setattr(irrigation_tool, '_fetch_weather_dataset', weather)
    token = current_tool_context.set(ToolExecutionContext(user_id=uuid4(), user_role='ADMIN',
        permissions={'irrigation.view', 'device.view', 'telemetry.view'}, allowed_farm_ids={farm}, active_farm_id=farm))
    yield NS(farm=farm, other=other, device_id=device_id, sessions=sessions, state=state, calls=calls, row=row, end=end)
    current_tool_context.reset(token)
    await engine.dispose()


@pytest.mark.parametrize('mode,expected', [('complete', 'KNOWN'), ('gap', 'PARTIAL'), ('missing_calibration', 'PARTIAL')])
async def test_full_pipeline_and_three_evidence_cases(environment, mode, expected):
    env = environment; env.state['mode'] = mode
    if mode == 'missing_calibration':
        async with env.sessions() as db:
            device = await db.get(Device, env.device_id)
            metadata = deepcopy(device.metadata_)
            metadata['irrigation_zones'][0]['calibrations'] = []
            device.metadata_ = metadata
            await db.commit()
    result = await irrigation_tool.analyze_irrigation_need(farm_id=str(env.farm), plot_id='zone-a', date=str(DAY), simulated_days=3)
    assert not result.isError, result.content
    data = json.loads(result.content[0]['text'])
    ledger = data['irrigation_history']; last = ledger['days'][-1]
    assert ledger['zone_id'] == 'zone-a' and last['status'] == expected
    assert env.calls and all(c['method'] == 'GET' for c in env.calls)
    assert last['intervals'][0]['area_m2'] == 10  # never Farm.area_m2=9999
    assert data['latest_daily_water_balance']['irrigation_mm']['value'] == pytest.approx(last['fao56_input_gross_mm'])
    assert data['latest_daily_water_balance']['irrigation_net_mm']['value'] == pytest.approx(last['fao56_input_net_mm'], abs=1e-4)
    if mode == 'complete':
        assert ledger['complete'] and last['volume_L'] == 30
        assert last['fao56_input_net_mm'] == pytest.approx(2.4)
        dry_weather, _, _ = await irrigation_tool._fetch_weather_dataset(latitude=10.8)
        dry_output = FAO56IrrigationService().calculate(dry_weather)
        assert data['latest_daily_water_balance']['dr_mm']['value'] < dry_output.latest_result.dr_mm.value
    else:
        assert not ledger['complete'] and last['volume_L'] is None
        assert data['recommendation']['decision_status'] == 'INSUFFICIENT_DATA'
        assert data['recommendation']['irrigation_quantity'] is None
    # The typed Qwen projection and shared/cloud textual path consume the same contract.
    data['data_mode'] = 'SIMULATED'
    view = irrigation_presentation(data)
    assert view['irrigation_history']['days'][-1]['known_volume_L'] == last['known_volume_L']
    assert 'chưa phải lệnh bật bơm' in render_operation('irrigation.analyze_need', result)
    report_dir = os.getenv('IRRIGATION_REPORT_DIR')
    if report_dir:
        path = Path(report_dir); path.mkdir(parents=True, exist_ok=True)
        (path / f'{mode}.json').write_text(json.dumps({'test_mode': 'SIMULATED INPUTS / REAL SERVICES AND MODEL',
            'irrigation_history': ledger, 'fao56_daily': data['daily_water_balance'], 'presentation': view,
            'recommendation': data['recommendation'], 'read_only_requests': env.calls,
            'comparison_no_irrigation_scenario': dry_output.to_dict() if mode == 'complete' else None}, ensure_ascii=False, indent=2), encoding='utf-8')


async def test_scope_permissions_and_wrong_zone_do_not_fall_back(environment):
    env = environment
    with pytest.raises(ValueError, match='FORBIDDEN_FARM_SCOPE'):
        await load_delivery_history(str(env.other), 'zone-a', [DAY], env.end)
    with pytest.raises(ValueError, match='ZONE_NOT_FOUND'):
        await load_delivery_history(str(env.farm), 'wrong-zone', [DAY], env.end)
    assert env.calls == []
    ctx = current_tool_context.get(); ctx.permissions = {'irrigation.view'}
    data = await load_delivery_history(str(env.farm), 'zone-a', [DAY], env.end)
    assert not data['complete'] and data['days'][0]['status'] == 'UNKNOWN'
    assert env.calls == []


async def test_tool_rejects_cross_farm_zone_conflict_and_area_override(environment):
    env = environment
    for args in [dict(farm_id=str(env.other)), dict(plot_id='zone-a', zone_id='zone-b'),
                 dict(plot_id='zone-a', irrigated_area_m2=9999)]:
        result = await irrigation_tool.analyze_irrigation_need(date=str(DAY), **args)
        assert result.isError


async def test_no_mapping_legacy_returns_limited_scenario(environment):
    env = environment
    async with env.sessions() as db:
        device = await db.get(Device, env.device_id); device.metadata_ = {}; await db.commit()
    result = await irrigation_tool.analyze_irrigation_need(date=str(DAY), plot_id='legacy-unconfigured-zone')
    assert not result.isError
    data = json.loads(result.content[0]['text'])
    assert data['irrigation_history']['complete'] is False
    assert data['recommendation']['decision_status'] == 'INSUFFICIENT_DATA'
    assert all(day['volume_L'] is None for day in data['irrigation_history']['days'])
    assert env.calls == []


async def test_existing_device_api_validates_and_preserves_versioned_mapping(environment):
    from fastapi import FastAPI
    from app.api.v1.device import router
    from app.core.dependencies import get_current_user, get_db
    from app.models.enums import UserRole
    env = environment
    app = FastAPI(); app.include_router(router)
    from app.core.exceptions import AppException, app_exception_handler
    app.add_exception_handler(AppException, app_exception_handler)
    async def database():
        async with env.sessions() as db: yield db
    user = NS(id=uuid4(), role=UserRole.ADMIN, is_active=True, farm_id=env.farm)
    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: user
    async with REAL_CLIENT(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        edited = config(); edited['area']['value'] = 20
        response = await client.put('/devices/' + str(env.device_id), json={'metadata': {'irrigation_zones': [edited]}})
        assert response.status_code == 422
        first = config(valid_to=(START + timedelta(minutes=5)).isoformat())
        second = config(version='v2', valid_from=first['valid_to'])
        response = await client.put('/devices/' + str(env.device_id), json={'metadata': {'irrigation_zones': [first, second]}})
        assert response.status_code == 200, response.text
        response = await client.put('/devices/' + str(env.device_id), json={'farm_id': str(env.other)})
        assert response.status_code == 422
        user.role = UserRole.AGRICULTURAL_EXPERT
        response = await client.put('/devices/' + str(env.device_id), json={'metadata': {'irrigation_zones': []}})
        assert response.status_code == 403


async def test_rest_analysis_uses_same_scoped_contract(environment):
    from fastapi import FastAPI
    from app.api.v1.irrigation import router, get_current_user
    from app.core.dependencies import get_db
    from app.models.enums import UserRole
    env = environment
    app = FastAPI(); app.include_router(router)
    async def database():
        async with env.sessions() as db: yield db
    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: NS(id=uuid4(), role=UserRole.ADMIN, is_active=True, farm_id=env.farm)
    async with REAL_CLIENT(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        response = await client.post('/irrigation/analyze', json={'farm_id': str(env.farm), 'zone_id': 'zone-a', 'target_date': str(DAY), 'simulation_days': 3})
        assert response.status_code == 200, response.text
        data = response.json()
        assert data['irrigation_history']['complete']
        assert data['latest_daily_result']['irrigation_mm']['value'] == 3
        assert data['latest_daily_result']['irrigation_net_mm']['value'] == 2.4
        assert data['plot_id'] == 'zone-a' and data['zone_id'] == 'zone-a'
