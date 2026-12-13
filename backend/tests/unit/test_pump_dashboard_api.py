"""HTTP contracts for dashboard controls; isolated storage and simulated RPC only."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.api.v1.device import router
from app.core.dependencies import get_current_user, get_db
from app.core.exceptions import AppException, app_exception_handler
from app.core.action_confirmation import create_pending_action, get_pending_action
from app.models.base import Base
from app.models.device import Device
from app.models.farm import Farm
from app.models.enums import UserRole
from app.services.device_command_service import DeviceCommandService
from app.services.pump_cycles import PumpCycleWorker


@pytest.fixture
async def dashboard(tmp_path, monkeypatch):
    engine = create_async_engine('sqlite+aiosqlite:///' + str(tmp_path / 'devices.db'))
    async with engine.begin() as connection:
        await connection.run_sync(lambda conn: Base.metadata.create_all(
            conn, tables=[Farm.__table__, Device.__table__]))
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    farm, other, device = uuid4(), uuid4(), uuid4()
    user = NS(id=uuid4(), role=UserRole.ADMIN, is_active=True, farm_id=farm)
    async with sessions() as db:
        db.add_all([Farm(id=farm, name='Simulated A', location='Simulator'),
                    Farm(id=other, name='Simulated B', location='Simulator')])
        db.add(Device(id=device, farm_id=farm, name='Simulated pump', device_type='sensor_node',
            metadata_={'thingsboard_id': str(uuid4()), 'pump_control': {
                'rpc_method': 'setValue', 'channel_id': 'pump', 'supports_timed_control': False}}))
        await db.commit()
    worker = PumpCycleWorker(tmp_path / 'cycles.db')
    monkeypatch.setattr('app.services.pump_cycles.pump_cycle_worker', worker)
    rpc = AsyncMock(return_value={'status': 'transport_accepted'})
    monkeypatch.setattr(DeviceCommandService, '_dispatch_rpc', rpc)
    monkeypatch.setattr(DeviceCommandService, '_get_latest_telemetry_for_interlock',
                        AsyncMock(return_value=(25, 0)))
    app = FastAPI()
    app.include_router(router, prefix='/api/v1')
    app.add_exception_handler(AppException, app_exception_handler)
    async def database():
        async with sessions() as db:
            yield db
    app.dependency_overrides[get_db] = database
    app.dependency_overrides[get_current_user] = lambda: user
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
        yield NS(client=client, app=app, user=user, farm=farm, other=other,
                 device=device, worker=worker, rpc=rpc)
    await engine.dispose()


@pytest.mark.asyncio
async def test_cycles_route_scopes_farm_device_and_rejects_invalid_queries(dashboard):
    d = dashboard
    for farm in (d.farm, d.other):
        target = f'{farm}/{d.device}/pump'
        token = d.worker.store.acquire(target)
        identifier = d.worker.store.prepare(target, str(d.user.id), {
            'farm_id': str(farm), 'device_id': str(d.device), 'channel_id': 'pump',
            'enabled': True, 'seconds': 5}, token)
        d.worker.store.accepted(identifier, 5)
        d.worker.store.release(target, token)
    response = await d.client.get('/api/v1/devices/pump/cycles', params={'farm_id': str(d.farm)})
    assert response.status_code == 200, response.text
    rows = response.json()['data']
    assert len(rows) == 1 and rows[0]['farm_id'] == str(d.farm)
    filtered = await d.client.get('/api/v1/devices/pump/cycles',
        params={'farm_id': str(d.farm), 'device_id': str(d.device)})
    assert filtered.status_code == 200 and filtered.json()['data'] == rows
    wrong_device = await d.client.get('/api/v1/devices/pump/cycles',
        params={'farm_id': str(d.other), 'device_id': str(d.device)})
    assert wrong_device.status_code == 404
    for params in ({}, {'farm_id': 'invalid'}, {'farm_id': str(d.farm), 'device_id': 'invalid'}):
        assert (await d.client.get('/api/v1/devices/pump/cycles', params=params)).status_code == 422
    d.user.role = UserRole.FARMER
    assert (await d.client.get('/api/v1/devices/pump/cycles',
        params={'farm_id': str(d.other)})).status_code == 403
    d.app.dependency_overrides.pop(get_current_user)
    assert (await d.client.get('/api/v1/devices/pump/cycles',
        params={'farm_id': str(d.farm)})).status_code == 401
    d.rpc.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('outcome', [200, 202, 204, 'timeout'])
async def test_rpc_uses_configured_timeout_and_never_retries(monkeypatch, outcome):
    service = DeviceCommandService()
    service.settings = NS(thingsboard_url='https://tb.test', thingsboard_request_timeout_seconds=15)
    device = NS(id=uuid4(), farm_id=uuid4(), metadata_={
        'thingsboard_id': str(uuid4()), 'pump_control': {
            'rpc_method': 'setValue', 'channel_id': 'pump', 'supports_timed_control': False}})
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post.return_value = NS(status_code=outcome)
    if outcome == 'timeout':
        client.post.side_effect = httpx.ReadTimeout('simulated timeout')
    factory = NS(timeout=None)
    def transport(**kwargs):
        factory.timeout = kwargs['timeout']
        return client
    monkeypatch.setattr('app.services.device_command_service.httpx.AsyncClient', transport)
    monkeypatch.setattr('app.services.device_command_service.get_tb_token', AsyncMock(return_value='simulator'))
    monkeypatch.setattr('app.websocket.manager.ws_manager.broadcast_all', AsyncMock())
    call = service._dispatch_rpc(device.metadata_['thingsboard_id'], True, db_device=device, channel_id='pump')
    if outcome == 'timeout':
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as error:
            await call
        assert error.value.status_code == 502
        assert 'chưa xác minh' in error.value.detail and 'telemetry' in error.value.detail
    else:
        assert (await call)['status'] == 'transport_accepted'
    assert factory.timeout == 15
    rpc_calls = [c for c in client.post.await_args_list if '/api/plugins/rpc/oneway/' in c.args[0]]
    attr_calls = [c for c in client.post.await_args_list if '/SHARED_SCOPE' in c.args[0]]
    assert len(attr_calls) == 1 and attr_calls[0].kwargs['json'] == {'pump': 1}
    assert len(rpc_calls) == 1
    assert rpc_calls[0].kwargs['json'] == {'method': 'setValue', 'params': True}


@pytest.mark.asyncio
async def test_rpc_refreshes_expired_tb_token_on_401_and_syncs_shared_off(monkeypatch):
    service = DeviceCommandService()
    service.settings = NS(thingsboard_url='https://tb.test', thingsboard_request_timeout_seconds=10)
    device = NS(id=uuid4(), farm_id=uuid4(), metadata_={
        'thingsboard_id': str(uuid4()), 'pump_control': {
            'rpc_method': 'setValue', 'channel_id': 'pump', 'supports_timed_control': False}})
    calls = []
    async def post(url, json=None, headers=None):
        calls.append((url, json, headers['X-Authorization']))
        if headers['X-Authorization'] == 'Bearer expired-token':
            return NS(status_code=401)
        return NS(status_code=200)
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.post.side_effect = post
    tokens = AsyncMock(side_effect=lambda force_refresh=False: 'fresh-token' if force_refresh else 'expired-token')
    monkeypatch.setattr('app.services.device_command_service.httpx.AsyncClient', lambda **kw: client)
    monkeypatch.setattr('app.services.device_command_service.get_tb_token', tokens)
    monkeypatch.setattr('app.websocket.manager.ws_manager.broadcast_all', AsyncMock())
    res = await service._dispatch_rpc(device.metadata_['thingsboard_id'], False, db_device=device, channel_id='pump')
    assert res['status'] == 'transport_accepted'
    assert res['raw']['pump'] == 0 and res['raw']['shared_attributes_updated'] is True
    assert calls[-1][1] == {'method': 'setValue', 'params': False}
    assert calls[-1][2] == 'Bearer fresh-token'


@pytest.mark.asyncio
async def test_dashboard_on_approval_then_off_dispatches_once_per_command(dashboard):
    d = dashboard
    payload = {'enabled': True, 'device_id': str(d.device)}
    preview = await d.client.post('/api/v1/devices/pump', json=payload)
    assert preview.status_code == 200, preview.text
    pending = preview.json()['data']
    assert pending['status'] == 'pending_confirmation'
    d.rpc.assert_not_awaited()
    approved = {**payload, 'action_id': pending['action_id'], 'session_id': pending['session_id']}
    result = await d.client.post('/api/v1/devices/pump', json=approved)
    assert result.status_code == 200, result.text
    assert result.json()['data']['acknowledged'] is True
    assert result.json()['data']['observed'] is None
    assert (await d.client.post('/api/v1/devices/pump', json=approved)).status_code == 400
    off = await d.client.post('/api/v1/devices/pump', json={**payload, 'enabled': False})
    assert off.status_code == 200, off.text
    assert d.rpc.await_count == 2
    assert [call.args[1] for call in d.rpc.await_args_list] == [True, False]


@pytest.mark.asyncio
async def test_decline_is_user_session_bound_and_never_dispatches(dashboard):
    d = dashboard
    response = await d.client.post('/api/v1/devices/pump',
        json={'enabled': True, 'device_id': str(d.device)})
    pending = response.json()['data']
    payload = {key: pending[key] for key in ('action_id', 'session_id')}
    assert (await d.client.post('/api/v1/devices/pump/decline',
        json={**payload, 'session_id': 'wrong'})).status_code == 403
    owner = d.user.id
    d.user.id = uuid4()
    assert (await d.client.post('/api/v1/devices/pump/decline', json=payload)).status_code == 403
    d.user.id = owner
    assert get_pending_action(payload['action_id']).status == 'PENDING'
    declined = await d.client.post('/api/v1/devices/pump/decline', json=payload)
    assert declined.status_code == 200 and declined.json()['data']['status'] == 'declined'
    assert get_pending_action(payload['action_id']).status == 'DECLINED'
    assert (await d.client.post('/api/v1/devices/pump/decline', json=payload)).status_code == 409
    assert (await d.client.post('/api/v1/devices/pump', json={**payload,
        'enabled': True, 'device_id': str(d.device)})).status_code == 400
    foreign = create_pending_action('other.tool', {}, str(owner), str(d.farm), 'other')
    assert (await d.client.post('/api/v1/devices/pump/decline',
        json={'action_id': foreign, 'session_id': 'other'})).status_code == 403
    d.rpc.assert_not_awaited()
