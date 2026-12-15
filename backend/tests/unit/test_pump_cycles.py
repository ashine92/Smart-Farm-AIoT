"""Durable timer and arbitration tests. No real RPC or physical device."""
import asyncio,json,time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
from app.services.pump_cycles import CycleStore,PumpCycleWorker


@pytest.fixture
def rig(tmp_path):
    worker=PumpCycleWorker(tmp_path/'cycles.db')
    worker._task=NS(done=lambda:False)  # tick controlled explicitly, no hardware worker
    worker.execute_reversal=AsyncMock(return_value={'acknowledged':True,'observed':None})
    worker.publish=AsyncMock()
    device=NS(id=uuid4(),farm_id=uuid4())
    binding={'channel_id':'pump','fingerprint':'verified-binding'}
    args=dict(device=device,binding=binding,user_id=str(uuid4()),approval_id='approved-two-leg-payload',session_id='simulator')
    return NS(worker=worker,args=args,send=AsyncMock(return_value={'status':'transport_accepted'}))


def expire(worker,identifier):
    with worker.store.tx() as db:db.execute('UPDATE cycles SET due=? WHERE id=?',(time.time()-.01,identifier))


@pytest.mark.asyncio
@pytest.mark.parametrize('initial',[True,False])
async def test_two_leg_timer_acceptance_deadline_and_replay(rig,initial):
    result=await rig.worker.dispatch(rig.send,**rig.args,enabled=initial,duration_minutes=1/60)
    cycle=result['cycle'];rig.send.assert_awaited_once()
    assert cycle['reversal_action']==('off' if initial else 'on')
    await rig.worker.tick();rig.worker.execute_reversal.assert_not_awaited()
    expire(rig.worker,cycle['cycle_id'])
    await asyncio.gather(rig.worker.tick(),rig.worker.tick())
    rig.worker.execute_reversal.assert_awaited_once()
    assert rig.worker.store.get(cycle['cycle_id'])['status']=='COMPLETED'
    await rig.worker.tick();rig.worker.execute_reversal.assert_awaited_once()


@pytest.mark.asyncio
async def test_worker_restart_recovers_pending_timer_without_original_browser(rig):
    result=await rig.worker.dispatch(rig.send,**rig.args,enabled=True,duration_minutes=1/60)
    recovered=PumpCycleWorker(rig.worker.path)
    recovered.execute_reversal=AsyncMock(return_value={'acknowledged':True})
    recovered.publish=AsyncMock()
    expire(recovered,result['cycle']['cycle_id'])
    await recovered.tick()
    recovered.execute_reversal.assert_awaited_once()


@pytest.mark.asyncio
async def test_new_manual_command_supersedes_timer(rig):
    first=await rig.worker.dispatch(rig.send,**rig.args,enabled=False,duration_minutes=1/60)
    await rig.worker.dispatch(rig.send,**rig.args,enabled=False,duration_minutes=None)
    expire(rig.worker,first['cycle']['cycle_id']);await rig.worker.tick()
    assert rig.worker.store.get(first['cycle']['cycle_id'])['status']=='SUPERSEDED'
    rig.worker.execute_reversal.assert_not_awaited()


@pytest.mark.asyncio
async def test_timed_command_requires_ready_worker_and_approved_duration(rig):
    rig.worker._task=None
    with pytest.raises(ValueError,match='BACKEND_TIMER_UNAVAILABLE'):
        await rig.worker.dispatch(rig.send,**rig.args,enabled=True,duration_minutes=1/60)
    rig.send.assert_not_awaited()
    rig.worker._task=NS(done=lambda:False)
    for duration in (0,float('nan'),61):
        with pytest.raises(ValueError):await rig.worker.dispatch(rig.send,**rig.args,enabled=True,duration_minutes=duration)
    rig.send.assert_not_awaited()


@pytest.mark.asyncio
async def test_policy_denial_on_later_on_does_not_report_success_or_retry(rig):
    result=await rig.worker.dispatch(rig.send,**rig.args,enabled=False,duration_minutes=1/60)
    rig.worker.execute_reversal.side_effect=PermissionError('role revoked or fresh interlock blocked')
    expire(rig.worker,result['cycle']['cycle_id'])
    await rig.worker.tick();await rig.worker.tick()
    assert rig.worker.store.get(result['cycle']['cycle_id'])['status']=='FAILED'
    rig.worker.execute_reversal.assert_awaited_once()


@pytest.mark.asyncio
async def test_ambiguous_initial_on_retains_recovery_off_but_off_never_recovers_on(rig):
    rig.send.side_effect=TimeoutError('simulated transport timeout')
    for enabled,expected in ((True,'RECOVERY_OFF'),(False,'STARTING')):
        with pytest.raises(TimeoutError):await rig.worker.dispatch(rig.send,**rig.args,enabled=enabled,duration_minutes=1/60)
        rows=rig.worker.store.list_scope(str(rig.args['device'].farm_id))
        assert rows[0]['status']==expected
    assert all('approval_id' not in row for row in rows)


def test_atomic_target_leases_and_scope(tmp_path):
    store=CycleStore(tmp_path/'cycles.db')
    def attempt(_):
        try:return store.acquire('farm/device/pump')
        except ValueError:return None
    with ThreadPoolExecutor(max_workers=8) as pool:tokens=list(pool.map(attempt,range(8)))
    assert len([token for token in tokens if token])==1
    store.release('farm/device/pump',next(token for token in tokens if token))
    assert store.acquire('farm/device/pump')
    assert store.list_scope('other-farm')==[]


@pytest.mark.asyncio
async def test_real_backend_countdown_sends_reversal_after_one_second(tmp_path):
    worker=PumpCycleWorker(tmp_path/'real-clock-simulator.db')
    reversed_at=[]
    async def reverse(row):reversed_at.append(time.monotonic());return {'acknowledged':True}
    worker.execute_reversal=reverse;worker.publish=AsyncMock()
    await worker.start()
    try:
        accepted=time.monotonic()
        result=await worker.dispatch(AsyncMock(return_value={'status':'transport_accepted'}),
            device=NS(id=uuid4(),farm_id=uuid4()),binding={'channel_id':'pump','fingerprint':'fixture'},
            enabled=True,duration_minutes=1/60,user_id=str(uuid4()),approval_id='fixture-approved-both-legs')
        await asyncio.sleep(1.6)
        assert len(reversed_at)==1 and reversed_at[0]-accepted>=1
        assert worker.store.get(result['cycle']['cycle_id'])['status']=='COMPLETED'
    finally:await worker.stop()


@pytest.mark.asyncio
async def test_overdue_later_on_expires_instead_of_unexpected_start(rig):
    result=await rig.worker.dispatch(rig.send,**rig.args,enabled=False,duration_minutes=1/60)
    identifier=result['cycle']['cycle_id']
    with rig.worker.store.tx() as db:db.execute('UPDATE cycles SET due=? WHERE id=?',(time.time()-31,identifier))
    await rig.worker.tick()
    assert rig.worker.store.get(identifier)['status']=='EXPIRED'
    rig.worker.execute_reversal.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('case',['inactive','revoked','wet','mapping_changed'])
async def test_real_reversal_service_rechecks_identity_mapping_and_interlock(tmp_path,monkeypatch,case):
    from app.services.device_command_service import DeviceCommandService
    from app.services.pump_control_mapping import control_binding
    from fastapi import HTTPException
    worker=PumpCycleWorker(tmp_path/'policy.db')
    user=NS(id=uuid4(),is_active=case!='inactive',role='VIEWER' if case=='revoked' else 'ADMIN',farm_id=uuid4())
    device=NS(id=uuid4(),farm_id=user.farm_id,name='Simulator',device_type='sensor_node',
        metadata_={'thingsboard_id':str(uuid4()),'pump_control':{'rpc_method':'setValue','channel_id':'pump','supports_timed_control':False}})
    binding=control_binding(device,'pump')
    row={'id':str(uuid4()),'user_id':str(user.id),'payload':json.dumps({'approval_id':'approved-off-then-on',
        'farm_id':str(device.farm_id),'device_id':str(device.id),'channel_id':'pump','enabled':False,
        'binding_hash':'changed' if case=='mapping_changed' else binding['fingerprint']})}
    def result(value):return NS(scalars=lambda:NS(one=lambda:value,all=lambda:[value]))
    db=NS(execute=AsyncMock(side_effect=[result(user),result(device),result(device)]))
    @asynccontextmanager
    async def session():yield db
    monkeypatch.setattr('app.core.database.get_session_context',session)
    monkeypatch.setattr(
        DeviceCommandService,
        '_get_latest_telemetry_for_interlock',
        AsyncMock(return_value=({'dr_mm': 0.0, 'decision_status': 'POSSIBLE_EXCESS_WATER'}, 0)),
    )
    rpc=AsyncMock();monkeypatch.setattr(DeviceCommandService,'_dispatch_rpc',rpc)
    if case=='mapping_changed':
        with pytest.raises(ValueError,match='CONTROL_MAPPING_CHANGED'):await worker.execute_reversal(row)
    else:
        with pytest.raises(HTTPException) as error:await worker.execute_reversal(row)
        assert error.value.status_code==({'inactive':401,'revoked':403,'wet':409}[case])
    rpc.assert_not_awaited()
