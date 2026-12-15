"""
Integration and Unit Tests for Selective ThingsBoard Telemetry & Pump Control.
Verifies the zero-trust command pipeline:
- Identity & Role Authorization
- Farm and Device Multi-Station Resolution
- Two-step Human Confirmation
- Agronomic & Sensor Safety Interlocks
- Clear differentiation: requested vs acknowledged vs observed
"""

import sys
import asyncio
import uuid
import pytest
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from contextlib import asynccontextmanager

from app.models.user import User, UserRole
from app.schemas.device import PumpControlRequest, PumpControlResponse
from app.services.device_command_service import DeviceCommandService
from app.core.action_confirmation import _pending_actions, _lock


def simulated_mapped_service(fao56=None):
    device = SimpleNamespace(id='test-station-1', farm_id=uuid.uuid4(), name='Simulator', device_type='sensor_node',
        metadata_={'thingsboard_id':str(uuid.uuid4()),'pump_control':{'rpc_method':'setValue','channel_id':'pump','supports_timed_control':False}})
    db = AsyncMock()
    db.execute.return_value = SimpleNamespace(scalars=lambda:SimpleNamespace(all=lambda:[device]))
    service = DeviceCommandService(db=db)
    service.fixture_device = device
    default_fao = {'dr_mm': 14.5, 'raw_mm': 22.5, 'taw_mm': 45.0, 'decision_status': 'NO_IRRIGATION_NEEDED', 'balance_status': 'OPTIMAL'} if fao56 is ... else (fao56 if fao56 is not None else {})
    service._get_latest_telemetry_for_interlock = AsyncMock(return_value=(default_fao,0.))
    return service


@pytest.mark.asyncio
async def test_dashboard_manual_missing_reading_still_requires_approval_and_replay_is_blocked():
    service=simulated_mapped_service(fao56=None)
    service._dispatch_rpc=AsyncMock(return_value={'status':'transport_accepted'})
    user=User(id=uuid.uuid4(),role='ADMIN',is_active=True,farm_id=service.fixture_device.farm_id)
    command=PumpControlRequest(enabled=True,device_id='test-station-1',channel_id='pump',session_id='manual-simulator')
    preview=await service.execute_pump_command(command,current_user=user)
    assert preview.status=='pending_confirmation' and preview.confirmation_details['warnings']
    service._dispatch_rpc.assert_not_awaited()
    command.action_id=preview.action_id
    result=await service.execute_pump_command(command,current_user=user)
    assert result.acknowledged and result.observed is None
    assert service._dispatch_rpc.call_args.kwargs['duration_minutes'] is None
    with pytest.raises(Exception):await service.execute_pump_command(command,current_user=user)
    service._dispatch_rpc.assert_awaited_once()


@pytest.mark.asyncio
async def test_dashboard_weather_failure_preserves_known_fao56_lock(monkeypatch):
    service=DeviceCommandService()
    fao_lock={'dr_mm':0.0,'decision_status':'POSSIBLE_EXCESS_WATER','balance_status':'SURPLUS'}
    monkeypatch.setattr('app.mcp.core.operational_policy.current_fao56_safety',AsyncMock(return_value=fao_lock))
    monkeypatch.setattr('app.mcp.core.operational_policy.current_rain',AsyncMock(side_effect=RuntimeError('simulated outage')))
    assert await service._get_latest_telemetry_for_interlock(str(uuid.uuid4()))==(fao_lock,None)


@pytest.mark.asyncio
@pytest.mark.parametrize('enabled',[True,False])
async def test_data_control_only_rpc_no_extra_telemetry_variable(enabled,monkeypatch):
    service=simulated_mapped_service()
    device=service.fixture_device
    target=device.metadata_['thingsboard_id']
    client=AsyncMock()
    client.post.return_value=SimpleNamespace(status_code=200)
    client.__aenter__.return_value=client
    monkeypatch.setattr('app.services.device_command_service.get_tb_token',AsyncMock(return_value='simulator-token'))
    monkeypatch.setattr('app.services.device_command_service.httpx.AsyncClient',lambda **kwargs:client)
    monkeypatch.setattr('app.websocket.manager.ws_manager.broadcast_all',AsyncMock())
    result=await service._dispatch_rpc(target,enabled,db_device=device,channel_id='pump')
    assert client.post.await_count==2
    attr_call, rpc_call = client.post.await_args_list
    assert '/SHARED_SCOPE' in attr_call.args[0]
    assert attr_call.kwargs['json']=={'pump':int(enabled)}
    assert '/api/plugins/rpc/oneway/' in rpc_call.args[0]
    assert rpc_call.kwargs['json']=={'method':'setValue','params':enabled}
    assert result['raw']['pump']==int(enabled)
    assert result['raw']['shared_attributes_updated'] is True
    assert result['raw']['telemetry_updated'] is False


@pytest.mark.asyncio
@pytest.mark.parametrize('initial',[True,False])
async def test_full_service_approved_cycle_reaches_inverse_via_service_and_single_rpc_each_leg(initial,monkeypatch):
    from app.services.pump_cycles import pump_cycle_worker
    service=simulated_mapped_service()
    device=service.fixture_device;device.id=uuid.uuid4()
    user=SimpleNamespace(id=uuid.uuid4(),role='ADMIN',is_active=True,farm_id=device.farm_id)
    async def execute(statement):
        entity=statement.column_descriptions[0]['entity']
        value=user if entity is User else device
        return SimpleNamespace(scalars=lambda:SimpleNamespace(one=lambda:value,all=lambda:[value]))
    service.db.execute=execute
    @asynccontextmanager
    async def session():yield service.db
    monkeypatch.setattr('app.core.database.get_session_context',session)
    monkeypatch.setattr(DeviceCommandService,'_get_latest_telemetry_for_interlock',AsyncMock(return_value=(25,0)))
    rpc=AsyncMock(return_value={'status':'transport_accepted','is_simulated':True})
    monkeypatch.setattr(DeviceCommandService,'_dispatch_rpc',rpc)
    await pump_cycle_worker.start()
    try:
        command=PumpControlRequest(enabled=initial,device_id=str(device.id),channel_id='pump',duration_minutes=1/60,session_id='simulator-two-legs')
        preview=await service.execute_pump_command(command,current_user=user)
        assert preview.status=='pending_confirmation'
        rpc.assert_not_awaited()
        command.action_id=preview.action_id
        result=await service.execute_pump_command(command,current_user=user)
        assert result.cycle and result.cycle['execution_mode']=='backend_timer'
        assert rpc.await_count==1
        await asyncio.sleep(1.6)
        assert pump_cycle_worker.store.get(result.cycle['cycle_id'])['status']=='COMPLETED'
        assert [call.kwargs.get('enabled',call.args[1] if len(call.args)>1 else None) for call in rpc.await_args_list]==[initial,not initial]
        assert all(call.kwargs['duration_minutes'] is None for call in rpc.await_args_list)
    finally:await pump_cycle_worker.stop()


def _run_sync(coro):
    """
    Lightweight coroutine runner that avoids Windows IOCP loopback socket
    allocation in restricted sandboxes.
    """
    stack = [coro]
    result = None
    exception = None
    while stack:
        current = stack[-1]
        try:
            if exception is not None:
                exc = exception
                exception = None
                step = current.throw(exc)
            else:
                step = current.send(result)
            result = None
            if hasattr(step, "__await__"):
                stack.append(step.__await__())
            elif hasattr(step, "send"):
                stack.append(step)
            else:
                result = step
        except StopIteration as e:
            stack.pop()
            result = e.value
        except Exception as e:
            stack.pop()
            exception = e
    if exception is not None:
        raise exception
    return result


@pytest.fixture(autouse=True)
def clean_pending_actions(monkeypatch,tmp_path):
    from app.services.pump_cycles import PumpCycleWorker
    monkeypatch.setattr('app.services.pump_cycles.pump_cycle_worker',PumpCycleWorker(tmp_path/'simulator-cycles.db'))
    with _lock:
        _pending_actions.clear()
    yield
    with _lock:
        _pending_actions.clear()


def test_pump_control_requires_authentication_and_permission():
    service = DeviceCommandService(db=None)

    # Inactive user
    inactive_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=False,
    )
    with pytest.raises(Exception) as exc_info:
        _run_sync(service.execute_pump_command(
            PumpControlRequest(enabled=True),
            current_user=inactive_user,
        ))
    assert "401" in str(exc_info.value) or "Xác thực" in str(exc_info.value)


@pytest.mark.asyncio
async def test_pump_control_two_step_confirmation_lifecycle():
    service = simulated_mapped_service()
    admin_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=True,
        farm_id=uuid.uuid4(),
    )

    # Step 1: Turning pump ON without action_id returns pending_confirmation
    req_step1 = PumpControlRequest(
        enabled=True,
        device_id="test-station-1",
        soil_moisture_pct=25.0,
    )
    res_step1 = await service.execute_pump_command(req_step1, current_user=admin_user)

    assert res_step1.status == "pending_confirmation"
    assert res_step1.execution_state == "pending_confirmation"
    assert res_step1.requested is True
    assert res_step1.acknowledged is False
    assert res_step1.observed is None
    assert res_step1.action_id is not None

    # Step 2: Confirming with the action_id dispatches to ThingsBoard (mocked)
    with patch("app.services.device_command_service.get_tb_token", return_value="mock_jwt_token"), \
         patch("httpx.AsyncClient") as mock_client:

        mock_inst = AsyncMock()
        mock_inst.post.return_value = SimpleNamespace(status_code=200, json=lambda: {"status": "SUCCESS"})
        mock_inst.__aenter__.return_value = mock_inst
        mock_inst.__aexit__.return_value = None
        mock_client.return_value = mock_inst

        req_step2 = PumpControlRequest(
            enabled=True,
            device_id="test-station-1",
            action_id=res_step1.action_id,
            session_id=res_step1.session_id,
            soil_moisture_pct=25.0,
        )
        res_step2 = await service.execute_pump_command(req_step2, current_user=admin_user)

        assert res_step2.status in ("transport_accepted", "acknowledged")
        assert res_step2.execution_state == "acknowledged"
        assert res_step2.requested is True
        assert res_step2.acknowledged is True
        assert res_step2.observed is None  # Observed state is confirmed when telemetry arrives
        assert res_step2.enabled is True


def test_pump_control_fao56_interlock_blocks_excess_water_and_ignores_38pct_soil_sensor():
    service = simulated_mapped_service(fao56={'dr_mm': 12.0, 'decision_status': 'NO_IRRIGATION_NEEDED', 'balance_status': 'OPTIMAL'})
    admin_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=True,
        farm_id=uuid.uuid4(),
    )

    # Raw soil_moisture_pct=85.0 (>38%) no longer blocks when FAO-56 Dr=12.0 mm > 0
    req1 = PumpControlRequest(
        enabled=True,
        device_id="test-station-1",
        soil_moisture_pct=85.0,
    )
    res1 = _run_sync(service.execute_pump_command(req1, current_user=admin_user))
    assert res1.action_id is not None

    # When FAO-56 transitions to excess water (Dr <= 0.0 mm), confirmation is BLOCKED
    service._get_latest_telemetry_for_interlock.return_value = (
        {'dr_mm': 0.0, 'decision_status': 'POSSIBLE_EXCESS_WATER', 'balance_status': 'SURPLUS', 'cumulative_balance_mm': 18.5},
        0.0,
    )
    req2 = PumpControlRequest(
        enabled=True,
        device_id="test-station-1",
        action_id=res1.action_id,
        session_id=res1.session_id,
        manual_override=False,
    )
    with pytest.raises(Exception) as exc_info:
        _run_sync(service.execute_pump_command(req2, current_user=admin_user))
    assert "409" in str(exc_info.value) or "FAO-56" in str(exc_info.value)


def test_pump_control_manual_override_cannot_bypass_fao56_excess_water_interlock():
    service = simulated_mapped_service(fao56={'dr_mm': 15.0, 'decision_status': 'IRRIGATION_RECOMMENDED', 'balance_status': 'OPTIMAL'})
    admin_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=True,
        farm_id=uuid.uuid4(),
    )

    req1 = PumpControlRequest(
        enabled=True,
        device_id="None",
        tb_device_id=service.fixture_device.metadata_['thingsboard_id'],
        soil_moisture_pct=55.0,
        manual_override=True,
    )
    res1 = _run_sync(service.execute_pump_command(req1, current_user=admin_user))
    assert res1.status == "pending_confirmation"
    assert res1.tb_device_id == service.fixture_device.metadata_['thingsboard_id']
    assert res1.device_id == service.fixture_device.id
    service._get_latest_telemetry_for_interlock.return_value = (
        {'dr_mm': 0.0, 'decision_status': 'POSSIBLE_EXCESS_WATER', 'balance_status': 'SURPLUS'},
        0.0,
    )

    with patch("app.services.device_command_service.get_tb_token", return_value="mock_jwt_token"), \
         patch("httpx.AsyncClient") as mock_client:
        mock_inst = AsyncMock()
        mock_inst.post.return_value = SimpleNamespace(status_code=200, json=lambda: {"status": "SUCCESS"})
        mock_inst.__aenter__.return_value = mock_inst
        mock_inst.__aexit__.return_value = None
        mock_client.return_value = mock_inst

        req2 = PumpControlRequest(
            enabled=True,
            device_id="None",
            tb_device_id=service.fixture_device.metadata_['thingsboard_id'],
            action_id=res1.action_id,
            session_id=res1.session_id,
            soil_moisture_pct=55.0,
            manual_override=True,
        )
        with pytest.raises(Exception) as blocked:
            _run_sync(service.execute_pump_command(req2, current_user=admin_user))
        assert '409' in str(blocked.value)
        mock_inst.post.assert_not_called()


@pytest.mark.asyncio
async def test_pump_control_raises_502_when_thingsboard_rejects_all_transports():
    from fastapi import HTTPException
    service = simulated_mapped_service()
    admin_user = User(
        id=uuid.uuid4(),
        role=UserRole.ADMIN.value,
        is_active=True,
        farm_id=uuid.uuid4(),
    )

    with patch("app.services.device_command_service.get_tb_token", return_value="mock_jwt_token"), \
         patch("httpx.AsyncClient") as mock_client:
        mock_inst = AsyncMock()
        mock_inst.post.return_value = SimpleNamespace(status_code=404, json=lambda: {})
        mock_inst.__aenter__.return_value = mock_inst
        mock_inst.__aexit__.return_value = None
        mock_client.return_value = mock_inst

        req_off = PumpControlRequest(enabled=False, tb_device_id=service.fixture_device.metadata_['thingsboard_id'])
        with pytest.raises(HTTPException) as exc_info:
            await service.execute_pump_command(req_off, current_user=admin_user)
        assert exc_info.value.status_code == 502


def test_parse_pump_value_and_runtime_last_known_state():
    from datetime import datetime, timedelta, timezone
    from app.services.telemetry_service import _parse_pump_value, compute_pump_runtime_analytics

    assert _parse_pump_value(True) == 1.0
    assert _parse_pump_value("1.0") == 1.0
    assert _parse_pump_value("1") == 1.0
    assert _parse_pump_value("on") == 1.0
    assert _parse_pump_value(False) == 0.0
    assert _parse_pump_value("0") == 0.0
    assert _parse_pump_value("0.0") == 0.0

    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=24)
    old_ts = int((end - timedelta(hours=2)).timestamp() * 1000)
    analytics = compute_pump_runtime_analytics(
        [{"timestamp": old_ts, "pump": 1.0}],
        start,
        end,
    )
    assert analytics["current_status"] == "STALE"
    assert analytics["last_known_state"] == "ON"

