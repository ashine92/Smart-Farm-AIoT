import copy
from dataclasses import replace
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
import pytest
import httpx
from fastapi import HTTPException

from app.services.pump_control_mapping import prepare_control_metadata, control_bindings, control_binding, mapping_issues, CONTROL_PROFILE
from app.services.device_command_service import DeviceCommandService
from app.schemas.device import PumpControlRequest, DeviceUpdate
from app.agents.operational_requests import resolve_target
from app.core.action_confirmation import get_pending_action
from test_pump_target_resolution import targets, control_runtime


def metadata(**fields):
    return {'thingsboard_id':str(uuid4()),'pump_control':{'channel_id':'pump','rpc_method':'setValue',**fields}}


def test_firmware_profile_is_fixed_untimed_and_preserves_other_metadata():
    source={'thingsboard_id':str(uuid4()),'pump_control':{'profile':CONTROL_PROFILE},'custom':'keep'}
    saved=prepare_control_metadata(source)
    assert saved['custom']=='keep' and source['pump_control']=={'profile':CONTROL_PROFILE}
    binding=control_binding(NS(metadata_=saved,device_type='sensor_node'))
    assert binding['rpc_method']=='setValue' and binding['channel_id']=='pump'
    assert not binding['supports_timed_control']
    with pytest.raises(ValueError): prepare_control_metadata({**source,'pump_control':{'profile':CONTROL_PROFILE,'supports_timed_control':True}})


@pytest.mark.parametrize('entry',[
    {'rpc_method':'setValue'}, {'channel_id':123,'rpc_method':'setValue'},
    {'channel_id':'pump','rpc_method':'arbitraryShell'},
    {'channel_id':'pump','rpc_method':'set_coil','coil_name':3},
    {'channel_id':'pump','rpc_method':'set_coil','coil_name':'pump','supports_timed_control':'true'},
    {'channel_id':'pump','rpc_method':'setValue','supports_timed_control':True},
    {'channel_id':'pump','rpc_method':'setValue','tb_device_id':str(uuid4())},
])
def test_invalid_mapping_is_rejected_at_configuration_and_resolver(entry):
    source={'thingsboard_id':str(uuid4()),'pump_control':entry}
    with pytest.raises(ValueError,match='CONTROL_MAPPING_INVALID'): prepare_control_metadata(source)
    assert control_bindings(NS(metadata_=source,device_type='sensor_node'))==[]


def test_duplicate_channels_and_invalid_transport_do_not_become_control_authority():
    source=metadata()
    source['pump_channels']=[{'id':'pump','control':{'rpc_method':'setValue'}}]
    with pytest.raises(ValueError,match='duplicate'):prepare_control_metadata(source)
    source=metadata();source['thingsboard_id']='not-a-uuid'
    with pytest.raises(ValueError,match='uuid_required'):prepare_control_metadata(source)


def dashboard_service(r):
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[r.device]))))
    svc=DeviceCommandService(db)
    svc._get_latest_telemetry_for_interlock=AsyncMock(return_value=({'dr_mm':18.0,'decision_status':'IRRIGATION_RECOMMENDED','balance_status':'OPTIMAL'},0.))
    return svc


@pytest.mark.asyncio
async def test_dashboard_and_chat_share_mapping_target_and_approval(control_runtime,caplog):
    from app.services.pump_cycles import pump_cycle_worker
    caplog.set_level('INFO',logger='app.services.device_command_service')
    r=control_runtime;e=r.e;svc=dashboard_service(r)
    await pump_cycle_worker.start()
    try:
        chat_args,_,error=resolve_target('device.control',{'action':'on','duration_minutes':1},e.ctx,e.inv,'Bật bơm test trong 1 phút',True)
        assert not error
        user=NS(id=e.ctx.user_id,is_active=True,role='ADMIN',farm_id=e.farm)
        command=PumpControlRequest(enabled=True,device_id=str(e.b),duration_minutes=1)
        pending=await svc.execute_pump_command(command,user)
        assert pending.action_id not in caplog.text
        r.rpc.assert_not_awaited()
        bound=get_pending_action(pending.action_id).arguments
        assert bound['channel_id']==chat_args['channel_id'] and bound['control_binding_hash']==chat_args['control_binding_hash']
        assert pending.tb_device_id==r.device.metadata_['thingsboard_id']
        command.action_id=pending.action_id
        command.session_id=pending.session_id  # Resume the same session-bound approval.
        await svc.execute_pump_command(command,user)
        r.rpc.assert_awaited_once()
        assert r.rpc.call_args.kwargs['db_device'].id==e.b
        assert r.rpc.call_args.kwargs['duration_minutes'] is None and r.rpc.call_args.kwargs['channel_id']=='pump'
        with pytest.raises(HTTPException):await svc.execute_pump_command(command,user)
        r.rpc.assert_awaited_once()
    finally:
        await pump_cycle_worker.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize('change',['mapping','duration','permission','safety','channel'])
async def test_dashboard_resume_rechecks_binding_and_fresh_conditions(control_runtime,change):
    r=control_runtime;e=r.e;svc=dashboard_service(r)
    user=NS(id=e.ctx.user_id,is_active=True,role='ADMIN',farm_id=e.farm)
    command=PumpControlRequest(enabled=True,device_id=str(e.b),duration_minutes=1,soil_moisture_pct=1)
    pending=await svc.execute_pump_command(command,user);command.action_id=pending.action_id
    if change=='mapping':r.device.metadata_['pump_control']['coil_name']='another_coil'
    if change=='duration':command.duration_minutes=2
    if change=='permission':user.role='UNKNOWN'
    if change=='safety':svc._get_latest_telemetry_for_interlock.return_value=({'dr_mm':0.0,'decision_status':'POSSIBLE_EXCESS_WATER'},0.)
    if change=='channel':command.channel_id='unregistered'
    with pytest.raises(HTTPException):await svc.execute_pump_command(command,user)
    r.rpc.assert_not_awaited()


@pytest.mark.asyncio
async def test_telemetry_only_unknown_target_and_untimed_profile_never_send_rpc(control_runtime):
    r=control_runtime;e=r.e;svc=dashboard_service(r)
    user=NS(id=e.ctx.user_id,is_active=True,role='ADMIN',farm_id=e.farm)
    r.device.metadata_.pop('pump_control')
    with pytest.raises(HTTPException) as err:await svc.execute_pump_command(PumpControlRequest(enabled=True,device_id=str(e.b)),user)
    assert err.value.error_code=='CONTROL_MAPPING_MISSING'
    r.device.metadata_=prepare_control_metadata({**r.device.metadata_,'pump_control':{'profile':CONTROL_PROFILE}})
    pending=await svc.execute_pump_command(PumpControlRequest(enabled=True,device_id=str(e.b),duration_minutes=1),user)
    assert pending.status=='pending_confirmation'
    with pytest.raises(HTTPException):await svc.execute_pump_command(PumpControlRequest(enabled=True,device_id=str(uuid4())),user)
    r.rpc.assert_not_awaited()


@pytest.mark.asyncio
async def test_existing_update_api_merges_metadata_and_checks_new_farm_access(control_runtime,monkeypatch):
    from app.api.v1.device import update_device
    r=control_runtime;e=r.e
    repo=NS(get_by_id=AsyncMock(return_value=r.device),update=AsyncMock(side_effect=lambda d,values:d))
    monkeypatch.setattr('app.api.v1.device.DeviceRepository',lambda db:repo)
    access=AsyncMock();monkeypatch.setattr('app.api.v1.device.require_farm_access',access)
    db=NS(commit=AsyncMock(),refresh=AsyncMock())
    await update_device(e.b,DeviceUpdate(metadata={'protocol':'MQTT'}),db,NS(role='ADMIN'))
    saved=repo.update.call_args.args[1]['metadata_']
    assert saved['pump_control']==r.device.metadata_['pump_control'] and saved['protocol']=='MQTT'
    access.side_effect=[None,HTTPException(status_code=403)]
    repo.update.reset_mock()
    with pytest.raises(HTTPException):await update_device(e.b,DeviceUpdate(farm_id=uuid4()),db,NS(role='ADMIN'))
    repo.update.assert_not_awaited()


@pytest.mark.asyncio
async def test_configuration_permission_remains_device_manage():
    from app.core.permissions import require_permission
    from app.core.exceptions import ForbiddenException
    with pytest.raises(ForbiddenException):await require_permission('device.manage')(NS(role='FARMER'))


@pytest.mark.asyncio
@pytest.mark.parametrize('standalone,enabled,status',[(False,True,200),(False,False,200),(False,True,504),(True,True,504)])
async def test_firmware_rpc_contract_is_boolean_and_never_retried(standalone,enabled,status,monkeypatch):
    source={'thingsboard_id':str(uuid4())}
    if not standalone:source=prepare_control_metadata({**source,'pump_control':{'profile':CONTROL_PROFILE}})
    device=NS(id=uuid4(),device_type='pump' if standalone else 'sensor_node',name='Fixture',metadata_=source)
    requests=[];real_client=httpx.AsyncClient
    def handler(request):
        import json
        requests.append((request.url.path,json.loads(request.content)))
        return httpx.Response(status if '/rpc/' in request.url.path else 200)
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw:real_client(transport=httpx.MockTransport(handler),**kw))
    monkeypatch.setattr('app.services.device_command_service.get_tb_token',AsyncMock(return_value='fixture-not-real'))
    svc=DeviceCommandService()
    if status==200:
        await svc._dispatch_rpc(source['thingsboard_id'],enabled,device,channel_id='pump')
    else:
        with pytest.raises(HTTPException) as error:await svc._dispatch_rpc(source['thingsboard_id'],enabled,device,channel_id='pump')
        assert error.value.status_code==502
    rpc=[body for path,body in requests if '/rpc/' in path]
    shared=[body for path,body in requests if 'SHARED_SCOPE' in path]
    assert len(rpc)==1
    assert rpc[0]==({'method':'set_coil','params':{'coil_name':'pump','value':enabled}} if standalone else {'method':'setValue','params':enabled})
    value=rpc[0]['params']['value'] if standalone else rpc[0]['params']
    assert type(value) is bool and value is enabled
    assert shared==[{'pump':int(enabled)}]
    assert not any('timeseries' in path for path,_ in requests)
