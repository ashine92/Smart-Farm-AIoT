"""Target identity, conversational references and real approval pipeline, simulated transport only."""
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import httpx
import pytest

from app.agents.operational_requests import resolve_target
from app.agents.target_resolution import verified_previous_target, reference_intent
from app.agents.unified_router import DeviceInventoryRecord, FarmInventoryRecord, FarmDeviceInventory
from app.core.action_confirmation import get_pending_action, list_user_interactions
from app.mcp.core.context import current_tool_context, ToolExecutionContext
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.services.pump_control_mapping import control_bindings


@pytest.fixture
def targets():
    farm, a, b, tb = uuid4(), uuid4(), uuid4(), uuid4()
    ctx = ToolExecutionContext(user_id=uuid4(), user_role='ADMIN', permissions={'device.view','device.control','telemetry.view'},
        active_farm_id=farm, allowed_farm_ids={farm}, conversation_id=str(uuid4()), request_id=str(uuid4()))
    token = current_tool_context.set(ctx)
    channels = ({'id':'pump','label':'Bơm','keys':['pump']},)
    inventory = FarmDeviceInventory([FarmInventoryRecord(farm,'Vườn A')],
        [DeviceInventoryRecord(a,farm,'Trạm A','sensor_node',str(tb),pump_channels=channels),
         DeviceInventoryRecord(b,farm,'Trạm B','sensor_node',str(uuid4()),pump_channels=channels)])
    ctx._previous_target = {'farm_id':str(farm),'device_id':str(a),'channel_id':'pump','source':'verified_session_execution'}
    yield NS(ctx=ctx, inv=inventory, farm=farm, a=a, b=b, tb=tb)
    current_tool_context.reset(token)


def test_other_station_excludes_previous_even_if_ui_and_model_repeat_a(targets):
    e=targets
    e.ctx.selected_device_id=str(e.a)
    args, card, error=resolve_target('pump.get_history',{'days':30,'device_id':str(e.a)},e.ctx,e.inv,'Xem lịch sử ở trạm khác trong 30 ngày qua',True)
    assert not error and card['kind']=='selection' and [c['id'] for c in card['choices']]==[str(e.b)]
    pending=get_pending_action(card['action_id'])
    assert pending.target_resolution['mode']=='different'
    e.ctx._target_request={**pending.target_resolution,'selection_resolved':True}
    selected, next_card, error=resolve_target('pump.get_history',{**pending.arguments,'device_id':str(e.b)},e.ctx,e.inv,require_selection=True)
    assert not error and not next_card and selected['device_id']==str(e.b)
    assert selected['start_ts']==args['start_ts'] and selected['end_ts']==args['end_ts']
    assert selected['end_ts']-selected['start_ts']==30*86400000


def test_other_station_without_reference_still_requires_selection(targets):
    e=targets; e.ctx._previous_target={}; e.inv.devices=e.inv.devices[:1]
    _,card,error=resolve_target('pump.get_history',{'days':30},e.ctx,e.inv,'trạm khác')
    assert card and not error and len(card['choices'])==1


def test_no_other_station_never_switches_farm_or_reuses_a(targets):
    e=targets
    e.inv.devices=[e.inv.devices[0],replace(e.inv.devices[1],farm_id=uuid4())]
    _,card,error=resolve_target('pump.get_history',{'days':30},e.ctx,e.inv,'trạm khác')
    assert not card and error.code=='NO_ALTERNATE_TARGET'


def test_other_pump_excludes_exact_channel_but_keeps_other_channel_on_same_station(targets):
    e=targets;e.inv.devices=e.inv.devices[:1]
    e.inv.devices[0]=replace(e.inv.devices[0],pump_channels=(
        {'id':'pump','label':'Kênh cũ','keys':['pump']}, {'id':'second','label':'Kênh mới','keys':['pump2']}))
    args,card,error=resolve_target('pump.get_history',{'days':30},e.ctx,e.inv,'bơm khác')
    assert not error and len(card['choices'])==1 and 'Kênh cũ' not in card['choices'][0]['label']
    pending=get_pending_action(card['action_id']);e.ctx._target_request={**pending.target_resolution,'selection_resolved':True}
    result,card,error=resolve_target('pump.get_history',{**args,'device_id':str(e.a)},e.ctx,e.inv)
    assert not error and not card and result['channel_id']=='second'


def test_followup_inherits_verified_a_but_explicit_b_wins_and_bad_id_is_blocked(targets):
    e=targets
    a,card,error=resolve_target('pump.get_history',{'days':30},e.ctx,e.inv,'xem tiếp lịch sử trạm đó')
    assert not error and not card and a['device_id']==str(e.a)
    b,_,error=resolve_target('pump.get_history',{'days':30},e.ctx,e.inv,f'Xem trạm device_id={e.b}')
    assert not error and b['device_id']==str(e.b)
    _,_,error=resolve_target('pump.get_history',{'days':30},e.ctx,e.inv,'device_id=invalid')
    assert error.code=='INVALID_TARGET'


def test_reference_is_only_from_successful_backend_metadata_in_same_farm(targets):
    e=targets
    event={'phase':'execution','status':'returned','tool':'pump.get_history','request_id':'turn-a',
           'arguments':{'farm_id':str(e.farm),'device_id':str(e.a),'channel_id':'pump'}}
    assert verified_previous_target([{'role':'user','content':str(e.a)}],e.inv,{e.farm}) is None
    assert verified_previous_target([{'role':'assistant','trace_data':[{**event,'status':'error'}]}],e.inv,{e.farm}) is None
    assert verified_previous_target([{'role':'assistant','trace_data':[event]}],e.inv,{e.farm},e.farm)['device_id']==str(e.a)
    assert verified_previous_target([{'role':'assistant','trace_data':[event]}],e.inv,set(),e.farm) is None


def test_old_telemetry_target_is_not_control_authority_and_test_is_not_simulator(targets):
    e=targets; e.ctx.selected_device_id=str(e.a)
    _,card,error=resolve_target('device.control',{'action':'on','duration_minutes':5},e.ctx,e.inv,'Bật bơm test trong 5 phút',True)
    assert not card and error.code=='CONTROL_MAPPING_MISSING' and 'telemetry' in str(error).lower()
    control=replace(e.inv.devices[1],device_type='pump')
    e.inv.devices[1]=control
    _,card,error=resolve_target('device.control',{'action':'on','duration_minutes':5},e.ctx,e.inv,'Bật bơm test trong 5 phút',True)
    assert not error and [c['id'] for c in card['choices']]==[str(e.b)]
    assert get_pending_action(card['action_id']).arguments['duration_minutes']==5


def test_explicit_wrong_capability_is_not_misreported_as_permissions(targets):
    e=targets
    _,card,error=resolve_target('device.control',{'device_id':str(e.a),'action':'on'},e.ctx,e.inv,f'Bật device_id={e.a}')
    assert not card and error.code=='CONTROL_MAPPING_MISSING'
    e.inv.devices[0]=replace(e.inv.devices[0],farm_id=uuid4())
    _,_,error=resolve_target('device.control',{'device_id':str(e.a),'action':'on'},e.ctx,e.inv,f'device_id={e.a}')
    assert error.code=='DEVICE_FARM_MISMATCH'


def test_mapping_provenance_is_backend_owned_and_false_string_never_grants_timed_control(targets):
    device=NS(id=targets.b,device_type='sensor_node',metadata_={'thingsboard_id':str(targets.tb),
        'pump_control':{'rpc_method':'set_coil','coil_name':'relay_2','source':'standalone_contract','supports_timed_control':'false'}})
    assert control_bindings(device)==[]  # malformed bool/missing channel must not become a binding
    device.metadata_['pump_control'].update(channel_id='pump',supports_timed_control=False)
    binding=control_bindings(device)[0]
    assert binding['source']=='explicit_mapping' and binding['supports_timed_control'] is False


@pytest.fixture
def control_runtime(targets,monkeypatch):
    e=targets
    farm=NS(id=e.farm,name='Vườn giả lập',latitude=0,longitude=0)
    device=NS(id=e.b,farm_id=e.farm,name='Bơm test',device_type='sensor_node',metadata_={
        'thingsboard_id':str(e.inv.devices[1].tb_id),
        'pump_control':{'rpc_method':'set_coil','coil_name':'irrigation_2','channel_id':'pump','supports_timed_control':True}})
    e.inv.devices[1]=replace(e.inv.devices[1],control_channels=tuple(control_bindings(device)),name=device.name)
    class DB:
        async def execute(self,query):
            kind=query.column_descriptions[0]['entity'].__name__
            return NS(scalars=lambda:NS(first=lambda:farm if kind=='Farm' else device))
    @asynccontextmanager
    async def db(): yield DB()
    monkeypatch.setattr('app.mcp.core.operational_policy.get_session_context',db)
    fao56=AsyncMock(return_value={'dr_mm': 14.5, 'raw_mm': 22.5, 'taw_mm': 45.0, 'decision_status': 'NO_IRRIGATION_NEEDED', 'balance_status': 'OPTIMAL'})
    monkeypatch.setattr('app.mcp.core.operational_policy.current_fao56_safety',fao56)
    monkeypatch.setattr('app.mcp.core.operational_policy.current_rain',AsyncMock(return_value=0))
    rpc=AsyncMock(return_value={'status':'transport_accepted','observed':False})
    monkeypatch.setattr('app.services.device_command_service.DeviceCommandService._dispatch_rpc',rpc)
    register_all_tools()
    async def execute(name,arguments,timeout=30,context=None):
        return await tool_registry._execute_internal(name,arguments,timeout,context,current_tool_context.get())
    monkeypatch.setattr(tool_registry,'execute',execute)
    monkeypatch.setenv('SKIP_DB_LOGGING','1')
    return NS(e=e,device=device,rpc=rpc,fao56=fao56)


@pytest.mark.asyncio
@pytest.mark.parametrize('mode',['approve','reject','expired','changed_mapping','changed_safety','changed_permission'])
@pytest.mark.parametrize('duration',[1,5])
async def test_mapping_approval_and_fresh_checks_never_double_execute(control_runtime,mode,duration):
    r=control_runtime;e=r.e
    args,card,error=resolve_target('device.control',{'action':'on','duration_minutes':duration},e.ctx,e.inv,f'Bật bơm test trong {duration} phút',True)
    assert not error and not card and args['device_id']==str(e.b)
    assert args['channel_id']=='pump'
    result=await tool_registry.execute('device.control',args)
    from app.agents.knowledge_fallback import parse_tool_result
    data=parse_tool_result(result)[1]
    assert data['status']=='pending_confirmation'
    pending=get_pending_action(data['action_id'])
    assert pending.arguments['duration_minutes']==duration and pending.interaction['device_name']=='Bơm test'
    r.rpc.assert_not_awaited()
    if mode=='expired': pending.expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
    if mode=='changed_mapping': r.device.metadata_['pump_control']['coil_name']='different_coil'
    if mode=='changed_safety': r.fao56.return_value={'dr_mm': 0.0, 'decision_status': 'POSSIBLE_EXCESS_WATER', 'balance_status': 'SURPLUS'}
    if mode=='changed_permission': e.ctx.permissions.remove('device.control')
    result=await tool_registry.confirm_and_execute(pending.action_id,'reject' if mode=='reject' else 'confirm')
    if mode=='approve':
        assert not result.isError
        r.rpc.assert_awaited_once()
        assert r.rpc.call_args.kwargs['device_id']==r.device.metadata_['thingsboard_id']
        assert r.rpc.call_args.kwargs['duration_minutes']==duration and r.rpc.call_args.kwargs['channel_id']=='pump'
    else: r.rpc.assert_not_awaited()
    await tool_registry.confirm_and_execute(pending.action_id,'confirm')
    assert r.rpc.await_count==(1 if mode=='approve' else 0)


@pytest.mark.asyncio
@pytest.mark.parametrize('duration',[5/60,1,5])
async def test_exact_rpc_mapping_uses_one_rpc_without_untimed_or_shared_fallback(targets,monkeypatch,duration):
    from app.services.device_command_service import DeviceCommandService
    real_client=httpx.AsyncClient; posts=[]
    def handler(request):
        posts.append((request.url.path,json.loads(request.content)))
        return httpx.Response(202)
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw:real_client(transport=httpx.MockTransport(handler),**kw))
    monkeypatch.setattr('app.services.device_command_service.get_tb_token',AsyncMock(return_value='fixture'))
    d=NS(id=targets.b,device_type='sensor_node',metadata_={'thingsboard_id':str(targets.tb),
        'pump_control':{'channel_id':'pump','rpc_method':'set_coil','coil_name':'relay_2','supports_timed_control':True}})
    result=await DeviceCommandService()._dispatch_rpc(str(targets.tb),True,d,duration,channel_id='pump')
    commands=[body for url,body in posts if '/rpc/' in url]
    assert commands==[{'method':'set_coil','params':{'coil_name':'relay_2','value':True,'duration_seconds':duration*60}}]
    assert not any('SHARED_SCOPE' in url for url,body in posts)
    posts.clear();d.metadata_['pump_control']['supports_timed_control']=False
    with pytest.raises(ValueError): await DeviceCommandService()._dispatch_rpc(str(targets.tb),True,d,5,channel_id='pump')
    assert posts==[]


@pytest.mark.asyncio
@pytest.mark.parametrize('duration',[1,5])
async def test_selection_to_approval_pipeline_and_trace_with_scripted_model(control_runtime,monkeypatch,duration):
    import asyncio, copy
    from pathlib import Path
    from app.agents.qwen_loop import QwenTurn
    from app.agents.unified_router import EntityVerifier
    from app.api.v1.chat import select_chat_target,SelectionRequest,confirm_action,ActionConfirmRequest
    from fastapi import HTTPException
    r=control_runtime;e=r.e
    service=NS(get_chat_message_content=AsyncMock(side_effect=[
        NS(content=json.dumps({'action':'call_tool','tool_name':'device.control','arguments':{'action':'on'},'purpose':'Gửi yêu cầu có xác nhận'})),
        NS(content=json.dumps({'action':'answer','coverage':{'r1':['e1']}}))]))
    agent=NS(_stop_events={},kernel=MagicMock(),settings=NS(qwen_tool_selection_timeout=2,qwen_decision_streaming=False))
    execution=NS(identity=NS(request_id=e.ctx.request_id,conversation_id=e.ctx.conversation_id,user_id=e.ctx.user_id),farm_context=NS(inventory=e.inv))
    monkeypatch.setattr('app.agents.qwen_loop.tool_registry',tool_registry)
    monkeypatch.setattr(tool_registry,'get_catalog_snapshot',AsyncMock(return_value=NS(get_usable_tools=lambda:[tool_registry.get_tool('device.control')])))
    monkeypatch.setattr('app.agents.qwen_loop.tool_shortlist_builder.get_hybrid_shortlist',AsyncMock(return_value=([tool_registry.get_tool('device.control')],{'retrieval_method':'simulator_fixture'})))
    monkeypatch.setattr(EntityVerifier,'load_inventory',AsyncMock(return_value=e.inv))
    monkeypatch.setattr('app.agents.shared_orchestrator._persist_turn_message',AsyncMock())
    r.rpc.return_value['is_simulated']=True
    turn=QwenTurn(agent,service,execution,f'Bật bơm trong {duration} phút.',asyncio.Event(),selected_tools=['device.control'])
    await turn.run()
    assert turn.interaction and turn.interaction['kind']=='selection', (turn.state.reason, turn.response(), turn.state.trace)
    original=copy.deepcopy(turn.state.trace)
    r.rpc.assert_not_awaited()
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[e.farm]))))
    user=NS(id=e.ctx.user_id,role='ADMIN',farm_id=e.farm)
    selected=await select_chat_target(SelectionRequest(action_id=turn.interaction['action_id'],session_id=e.ctx.conversation_id,choice_id=str(e.b)),user,db)
    approval=selected['interaction']
    assert approval['kind']=='approval' and approval.get('duration_minutes') is None
    assert approval['device_name']=='Bơm test' and approval['channel_id']=='pump'
    assert any(t.get('phase')=='execution' and t.get('status')=='pending_confirmation' for t in turn.state.trace)
    r.rpc.assert_not_awaited()
    completed=await confirm_action(ActionConfirmRequest(action_id=approval['action_id'],session_id=e.ctx.conversation_id),user,db)
    assert completed['status']=='EXECUTED'
    r.rpc.assert_awaited_once()
    with pytest.raises(HTTPException):
        await confirm_action(ActionConfirmRequest(action_id=approval['action_id'],session_id=e.ctx.conversation_id),user,db)
    r.rpc.assert_awaited_once()
    def safe(value):
        if isinstance(value,dict):return {k:('[REDACTED]' if k in {'action_id','resume_action_id'} else safe(v)) for k,v in value.items()}
        return [safe(v) for v in value] if isinstance(value,list) else value
    report={'scope':'Scripted model decisions, REAL resolver/registry/policy/approval endpoints, SIMULATED DB and command transport',
            'before_approval_commands':0,'after_approval_commands':1,'after_replay_commands':1,
            'initial_trace':original,'approval':approval,'final_trace':turn.state.trace,
            'command_arguments':{k:v for k,v in r.rpc.call_args.kwargs.items() if k!='db_device'}}
    filename='pump_one_minute_simulator_trace.json' if duration==1 else 'pump_target_simulator_trace.json'
    Path('reports',filename).write_text(json.dumps(safe(report),ensure_ascii=False,indent=2,default=str),encoding='utf-8')
