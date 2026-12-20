"""Current-turn target, approval and grounded operational regression tests."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest
import app.models
from app.agents.operational_requests import plan_operation, resolve_target, irrigation_slots, operation_for_query
from app.agents.operational_results import diagnose_with_evidence, render_operation
from app.agents.unified_router import FarmInventoryRecord, DeviceInventoryRecord, FarmDeviceInventory, EntityVerifier, RouteMode
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult
from app.mcp.tools import register_all_tools
from app.core.action_confirmation import get_pending_action, list_user_interactions

F1,F2,D1,D2 = [UUID(f'11497658-c7a1-43a8-a1f2-a973af70537{i}') for i in range(4)]
GPS = 'Cập nhật GPS trang trại thành vĩ độ 10.8231, kinh độ 106.6297, lý do ‘Kiểm thử GPS’.'
HISTORY = 'Xem lịch sử bật tắt của bơm trong 7 ngày qua.'
CONTROL = 'Bật bơm test <device_id> trong 5 phút.'

@pytest.mark.skip(reason='Timed pump runs (duration/preview) were removed by the 2026-12-18 DS62 decision; obsolete contract.')
@pytest.mark.asyncio
async def test_pump_parameter_edit_creates_new_approval_before_rpc(scope,runtime):
    from app.api.v1.chat import confirm_action,ActionConfirmRequest
    from fastapi import HTTPException
    initial=await tool_registry.execute('device.control',{'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5})
    first=json.loads(initial.content[0]['text'])
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[F1,F2]))))
    user=NS(id=scope.user_id,role='ADMIN',farm_id=F1)
    request=ActionConfirmRequest(action_id=first['action_id'],session_id=scope.conversation_id,
        pump_preview=True,pump_action='on',duration_seconds=5)
    response=await confirm_action(request,user,db)
    new=response['interaction'];assert new['action_id']!=first['action_id']
    assert new['duration_minutes']==5/60 and get_pending_action(first['action_id']).status=='CANCELLED'
    runtime.rpc.assert_not_awaited()
    with pytest.raises(HTTPException):await confirm_action(request,user,db)
    confirmed=await confirm_action(ActionConfirmRequest(action_id=new['action_id'],session_id=scope.conversation_id),user,db)
    assert confirmed['status']=='EXECUTED'
    runtime.rpc.assert_awaited_once()
    assert runtime.rpc.call_args.kwargs['duration_minutes']==5/60
    from pathlib import Path
    output=Path(__file__).resolve().parents[2]/'reports/agent-p0'
    output.mkdir(parents=True,exist_ok=True)
    (output/'pump-preview.json').write_text(json.dumps({'scope':'Actual registry/approval/interlock; mocked RPC simulator only',
        'initial':first['interaction'],'revised':new,'confirmed':confirmed},ensure_ascii=False,default=str),encoding='utf-8')
    with pytest.raises(HTTPException):await confirm_action(ActionConfirmRequest(action_id=new['action_id'],session_id=scope.conversation_id),user,db)
IRRIGATION = 'Hôm nay trang trại có cần tưới không? Diện tích tưới 1.000 m², lưu lượng bơm 5 m³/giờ.'

@pytest.fixture
def scope():
    register_all_tools()
    ctx=ToolExecutionContext(user_id=uuid4(),user_role='ADMIN',permissions={'farm.manage','farm.view','device.control','device.view','telemetry.view','irrigation.analyze','irrigation.view','kb.view'},allowed_farm_ids={F1,F2},active_farm_id=F1,conversation_id=str(uuid4()),request_id=str(uuid4()))
    token=current_tool_context.set(ctx)
    yield ctx
    current_tool_context.reset(token)


@pytest.mark.skip(reason='Timed pump runs (duration/preview) were removed by the 2026-12-18 DS62 decision; obsolete contract.')
@pytest.mark.asyncio
async def test_failed_preview_preserves_previous_approval(scope,runtime):
    from app.api.v1.chat import confirm_action,ActionConfirmRequest
    initial=await tool_registry.execute('device.control',{'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5})
    data=json.loads(initial.content[0]['text'])
    runtime.safety.return_value=90
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[F1,F2]))))
    response=await confirm_action(ActionConfirmRequest(action_id=data['action_id'],session_id=scope.conversation_id,
        pump_preview=True,pump_action='on',duration_seconds=10),NS(id=scope.user_id,role='ADMIN',farm_id=F1),db)
    assert response['status']=='PENDING'
    assert get_pending_action(data['action_id']).status=='PENDING'
    assert 'quá ẩm' in response['message']
    runtime.rpc.assert_not_awaited()


@pytest.mark.skip(reason='Timed pump runs (duration/preview) were removed by the 2026-12-18 DS62 decision; obsolete contract.')
@pytest.mark.asyncio
async def test_off_duration_preview_preserves_duration_and_discloses_later_on(scope,runtime):
    result=await tool_registry.execute('device.control',{'farm_id':str(F1),'device_id':str(D1),'action':'off','duration_minutes':5/60})
    data=json.loads(result.content[0]['text'])
    assert data['status']=='pending_confirmation'
    assert data['interaction']['reversal_action']=='on'
    assert data['interaction']['duration_minutes']==5/60
    runtime.rpc.assert_not_awaited()

@pytest.fixture
def inventory():
    return FarmDeviceInventory(farms=[FarmInventoryRecord(F1,'Vườn A'),FarmInventoryRecord(F2,'Vườn B')],devices=[DeviceInventoryRecord(D1,F1,'Bơm A','pump',str(D1)),DeviceInventoryRecord(D2,F1,'Bơm B','pump',str(D2)),DeviceInventoryRecord(uuid4(),F1,'Cảm biến','sensor_node'),DeviceInventoryRecord(uuid4(),F1,'Gateway','gateway')])

@pytest.fixture
def snapshot():
    return NS(resolve=lambda name: NS(enabled=True,in_active_catalog=True,tool=tool_registry.get_tool(name)))


def test_all_five_current_turn_routes(scope,inventory,snapshot):
    gps=plan_operation(GPS,scope,inventory,snapshot)
    assert gps.primary_tool_name=='farm_location_update' and gps.mode==RouteMode.DIRECT_TOOL
    assert gps.resolved_arguments=={'latitude':10.8231,'longitude':106.6297,'reason':'Kiểm thử GPS','farm_id':str(F1)}
    scope.selected_device_id=str(D2)
    history=plan_operation(HISTORY,scope,inventory,snapshot)
    args = history.resolved_arguments
    assert {k: args[k] for k in ('farm_id', 'device_id', 'days')} == {'farm_id':str(F1),'device_id':str(D2),'days':7}
    assert args['channel_id'] == 'pump' and args['end_ts']-args['start_ts'] == 7*86400000
    assert not history.needs_confirmation
    control=plan_operation(CONTROL,scope,inventory,snapshot)
    assert {k:control.resolved_arguments[k] for k in ('farm_id','device_id','action')}=={'farm_id':str(F1),'device_id':str(D2),'action':'on'}
    assert 'duration_minutes' not in control.resolved_arguments
    assert control.resolved_arguments['channel_id']=='pump'
    irrigation=plan_operation(IRRIGATION,scope,inventory,snapshot)
    assert irrigation.primary_tool_name=='irrigation.analyze_need'
    assert irrigation.resolved_arguments['irrigated_area_m2']==1000 and irrigation.resolved_arguments['flow_rate_m3_h']==5
    assert 'device_id' not in irrigation.resolved_arguments
    assert EntityVerifier.extract_device_mention(IRRIGATION) is None
    assert EntityVerifier.extract_device_mention('Bơm số 5')=='PUMP_05'
    image=plan_operation('Cây này có bệnh gì?',scope,inventory,snapshot,image_data='CURRENT_IMAGE')
    assert image.primary_tool_name=='classify_pineapple_disease' and image.resolved_arguments['image_data']=='CURRENT_IMAGE'

@pytest.mark.parametrize('area,flow,expected',[('1.000 m²','5 m³/giờ',1000),('1000 m2','5 m3/h',1000),('1 ha','5 m3/h',10000),('1,5 ha','5,5 m3/h',15000)])
def test_quantity_units(area,flow,expected):
    slots=irrigation_slots(f'Diện tích {area}, lưu lượng {flow}')
    assert slots['irrigated_area_m2']==expected
    assert slots['flow_rate_m3_h']==(5.5 if ',' in flow else 5)
    assert slots['date']==datetime.now(__import__('zoneinfo').ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()


def test_selections_keep_parameters_and_only_pumps(scope,inventory,snapshot):
    history=plan_operation(HISTORY,scope,inventory,snapshot)
    interaction=history.interaction
    assert interaction['kind']=='selection' and interaction['confirm_label']=='Xem lịch sử'
    assert {x['id'] for x in interaction['choices']}=={str(D1),str(D2)}
    pending=get_pending_action(interaction['action_id'])
    assert pending.arguments['days'] == 7 and pending.arguments['farm_id'] == str(F1)
    assert pending.arguments['end_ts']-pending.arguments['start_ts'] == 7*86400000
    args,next_selection,error=resolve_target(pending.tool_name,{**pending.arguments,'device_id':str(D2)},scope,inventory)
    assert not next_selection and not error and args['days']==7 and args['device_id']==str(D2)
    scope.active_farm_id=None
    gps=plan_operation(GPS,scope,inventory,snapshot)
    assert gps.interaction['field']=='farm_id'
    assert len(gps.interaction['choices'])==2
    assert get_pending_action(gps.interaction['action_id']).arguments['latitude']==10.8231
    scope.allowed_farm_ids=set()
    assert 'chưa được cấp quyền' in plan_operation(GPS,scope,inventory,snapshot).response_message


def test_explicit_device_wins_and_foreign_is_blocked(scope,inventory,snapshot):
    scope.selected_device_id=str(D1)
    route=plan_operation(f'Bật bơm {D2} trong 5 phút',scope,inventory,snapshot)
    assert route.resolved_arguments['device_id']==str(D2)
    foreign=uuid4()
    route=plan_operation(f'Bật bơm {foreign} trong 5 phút',scope,inventory,snapshot)
    assert route.mode==RouteMode.CLARIFY and 'không thuộc' in route.response_message
    inventory.devices=[]
    scope.selected_device_id=None
    assert 'mapping/capability' in plan_operation(HISTORY,scope,inventory,snapshot).response_message


@pytest.fixture
def runtime(scope,monkeypatch):
    farm=NS(id=F1,name='Vườn A',latitude=0,longitude=0,location='Khu A',updated_at=None)
    device=NS(id=D1,farm_id=F1,name='Bơm A',device_type='pump',metadata_={'thingsboard_id':str(D1),'supports_timed_control':True})
    async def target(name,args,ctx):
        if UUID(str(args.get('farm_id') or ctx.active_farm_id)) not in (ctx.allowed_farm_ids or set()):
            raise ValueError('FORBIDDEN_SCOPE')
        if args.get('device_id') and args['device_id']!=str(D1):
            raise ValueError('FORBIDDEN_SCOPE')
        return farm,device
    fake_db=MagicMock(commit=AsyncMock(),refresh=AsyncMock())
    fake_db.execute=AsyncMock(return_value=NS(scalars=lambda:NS(first=lambda:None)))
    @asynccontextmanager
    async def db(): yield fake_db
    monkeypatch.setattr('app.core.database.get_session_context',db)
    monkeypatch.setattr('app.mcp.tools.farm_tool.get_session_context',db)
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target',AsyncMock(side_effect=target))
    monkeypatch.setattr('app.mcp.core.operational_policy.current_rain',AsyncMock(return_value=0.0))
    safety=AsyncMock(return_value=25.0)
    monkeypatch.setattr('app.mcp.core.operational_policy.current_safety',safety)
    repo=MagicMock();repo.return_value.get_by_id=AsyncMock(return_value=farm)
    monkeypatch.setattr('app.mcp.tools.farm_tool.FarmRepository',repo)
    weather=NS(invalidate_cache=AsyncMock())
    monkeypatch.setattr('app.services.weather.get_weather_service',lambda:weather)
    rpc=AsyncMock(return_value={'status':'transport_accepted','observed':False,'is_simulated':True})
    monkeypatch.setattr('app.services.device_command_service.DeviceCommandService._dispatch_rpc',rpc)
    async def simulated_control(self,device_id,enabled,db_device,channel_id=None,duration_minutes=None,**kwargs):
        return await self._dispatch_rpc(device_id=device_id,enabled=enabled,db_device=db_device,channel_id=channel_id,duration_minutes=duration_minutes)
    monkeypatch.setattr('app.services.device_command_service.DeviceCommandService._dispatch_control',simulated_control)
    async def execute(name,arguments,timeout=30,context=None):
        return await tool_registry._execute_internal(name,arguments,timeout,context,current_tool_context.get())
    monkeypatch.setattr(tool_registry,'execute',AsyncMock(side_effect=execute))
    return NS(farm=farm,device=device,rpc=rpc,db=fake_db,safety=safety,weather=weather)


@pytest.mark.asyncio
async def test_gps_confirmation_and_actual_handler_once(scope,runtime):
    args={'farm_id':str(F1),'latitude':10.8231,'longitude':106.6297,'reason':'Kiểm thử GPS'}
    result=await tool_registry.execute('farm_location_update',args)
    data=json.loads(result.content[0]['text'])
    assert data['interaction']['farm_name']=='Vườn A'
    assert data['interaction']['current_coordinates']['latitude']==0
    assert runtime.farm.latitude==0
    runtime.db.commit.assert_not_awaited()
    success=await tool_registry.confirm_and_execute(data['action_id'],'confirm')
    assert not success.isError
    assert runtime.farm.latitude==10.8231 and runtime.farm.longitude==106.6297
    assert '10.8231' in render_operation('farm_location_update',success)
    runtime.db.commit.assert_awaited_once()
    runtime.weather.invalidate_cache.assert_awaited_once()
    assert (await tool_registry.confirm_and_execute(data['action_id'],'confirm')).isError
    runtime.db.commit.assert_awaited_once()

@pytest.mark.asyncio
@pytest.mark.parametrize('mode',['reject','expired','permission','scope','tamper','other_user'])
async def test_gps_no_write_on_invalid_confirmation(scope,runtime,mode):
    result=await tool_registry.execute('farm_location_update',{'farm_id':str(F1),'latitude':10,'longitude':106})
    pending=get_pending_action(json.loads(result.content[0]['text'])['action_id'])
    if mode=='reject': await tool_registry.confirm_and_execute(pending.action_id,'reject')
    elif mode=='expired': pending.expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
    elif mode=='permission': scope.permissions=set()
    elif mode=='scope': scope.allowed_farm_ids=set()
    elif mode=='tamper': pending.arguments['latitude']=50
    else: scope.user_id=uuid4()
    result=await tool_registry.confirm_and_execute(pending.action_id,'confirm')
    assert result.isError
    runtime.db.commit.assert_not_awaited()
    runtime.rpc.assert_not_awaited()

@pytest.mark.asyncio
async def test_pump_approval_five_minutes_and_replay(scope,runtime):
    args={'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5}
    result=await tool_registry.execute('device.control',args)
    data=json.loads(result.content[0]['text'])
    assert data['interaction']['duration_minutes']==5
    runtime.rpc.assert_not_awaited()
    assert (await tool_registry.execute('device.control',args,context={'is_confirmed':True})).isError
    results=await asyncio.gather(tool_registry.confirm_and_execute(data['action_id'],'confirm'),tool_registry.confirm_and_execute(data['action_id'],'confirm'))
    assert sum(not result.isError for result in results)==1
    runtime.rpc.assert_awaited_once()
    assert runtime.rpc.call_args.kwargs['duration_minutes']==5
    assert runtime.rpc.call_args.kwargs['device_id']==str(D1)
    assert 'Chưa có dữ liệu xác minh' in render_operation('device.control',next(r for r in results if not r.isError))
    assert (await tool_registry.confirm_and_execute(data['action_id'],'confirm')).isError

@pytest.mark.asyncio
@pytest.mark.parametrize('after_card',[False,True])
async def test_pump_missing_or_changed_safety(scope,runtime,monkeypatch,after_card):
    # D3 (2026-12-19): the branch gates pumps on the FAO-56 root-zone balance; a raw
    # soil-moisture reading is informational only. Safety is re-checked on confirmation.
    args={'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5,'soil_moisture_pct':10}
    fao=AsyncMock(return_value={'dr_mm':20.0,'raw_mm':10.0,'taw_mm':40.0,'decision_status':'IRRIGATE','balance_status':'DEFICIT'} if after_card else {})
    monkeypatch.setattr('app.mcp.core.operational_policy.current_fao56_safety',fao)
    result=await tool_registry.execute('device.control',args)
    if after_card:
        data=json.loads(result.content[0]['text'])
        fao.return_value={'dr_mm':0.0,'decision_status':'POSSIBLE_EXCESS_WATER','balance_status':'SURPLUS'}
        result=await tool_registry.confirm_and_execute(data['action_id'],'confirm')
        assert result.isError
        assert 'FAO-56' in render_operation('device.control',result)
        runtime.rpc.assert_not_awaited()
    else:
        assert not result.isError
        data=json.loads(result.content[0]['text'])
        assert data['interaction']['warnings']
        runtime.rpc.assert_not_awaited()
        confirmed=await tool_registry.confirm_and_execute(data['action_id'],'confirm')
        assert not confirmed.isError
        runtime.rpc.assert_awaited_once()

@pytest.mark.asyncio
async def test_pump_reject_never_sends_rpc(scope,runtime):
    result=await tool_registry.execute('device.control',{'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5})
    action_id=json.loads(result.content[0]['text'])['action_id']
    await tool_registry.confirm_and_execute(action_id,'reject')
    assert (await tool_registry.confirm_and_execute(action_id,'confirm')).isError
    runtime.rpc.assert_not_awaited()

@pytest.mark.asyncio
@pytest.mark.parametrize('label',['Fusarium','Healthy','Leaf Blight','Mealybug Wilt'])
async def test_vision_every_label_grounded(label):
    text=f'{label}: kiểm tra các biểu hiện tại thực địa và đối chiếu tài liệu.'
    registry=NS(execute=AsyncMock(return_value=MCPToolResult.json_result({'documents':[{'content':text,'source':'fixture-guide.pdf','metadata':{'title':'Hướng dẫn kiểm tra','document_id':'fixture-doc','chunk_id':'fixture-chunk'}}]})))
    trace=[]
    result=MCPToolResult.json_result({'predicted_class':label,'confidence':0.6,'is_uncertain':True,'scores':{label:0.6},'crop':'MD2'})
    response,citations=await diagnose_with_evidence(result,'Dứa bị đổi màu',registry,trace)
    assert label in registry.execute.call_args.args[1]['query']
    assert registry.execute.call_args.args[0]=='knowledge.search'
    assert '60.0%' in response and 'nhận định sơ bộ' in response
    assert citations and citations[0]['chunk_id']=='fixture-chunk' and citations[0]['document_code']=='fixture-doc'

@pytest.mark.asyncio
@pytest.mark.parametrize('rag',[MCPToolResult.error('service failed'),MCPToolResult.json_result({'documents':[]}),MCPToolResult.json_result({'documents':[{'content':'Fusarium: dùng thuốc ABC','source':'wrong.pdf'}]})])
async def test_vision_no_wrong_treatment(rag):
    registry=NS(execute=AsyncMock(return_value=rag))
    response,citations=await diagnose_with_evidence(MCPToolResult.json_result({'predicted_class':'Mealybug Wilt','confidence':0.9}), 'Ảnh dứa',registry,[])
    assert 'Chưa tìm được hướng dẫn đủ căn cứ' in response and 'ABC' not in response and not citations

@pytest.mark.asyncio
async def test_current_images_do_not_leak_between_turns(scope,inventory,snapshot):
    for image in ['CURRENT_IMAGE_1','CURRENT_IMAGE_2']:
        route=plan_operation('Cây dứa bị bệnh gì?',scope,inventory,snapshot,image_data=image)
        assert route.resolved_arguments['image_data']==image
        assert not any(key in route.resolved_arguments for key in ['image_id','image_url'])


def test_structured_events_and_no_approval_tokens_in_debug(scope,inventory,snapshot):
    from app.citations.manager import unpack_stream_chunk
    from app.agents.operational_requests import interaction_event
    route=plan_operation(HISTORY,scope,inventory,snapshot)
    event=unpack_stream_chunk(interaction_event(route.interaction))
    assert event['interaction']['kind']=='selection' and 'content' not in event
    debug=unpack_stream_chunk('[CHAT_DEBUG]'+json.dumps({'error_code':'MISSING_CRITICAL_SENSOR_DATA','request_id':'req-1','token':'secret','action_id':'secret'})+'[/CHAT_DEBUG]')
    assert 'secret' not in json.dumps(debug)
    assert list_user_interactions(scope.user_id,scope.conversation_id)

@pytest.mark.asyncio
async def test_irrigation_error_has_no_fabricated_result():
    response=render_operation('irrigation.analyze_need',MCPToolResult.error('timeout'))
    assert 'Chưa thể' in response and 'FAO' not in response and 'phút' not in response

@pytest.mark.asyncio
async def test_selection_api_keeps_seven_days_and_blocks_replay(scope,inventory,snapshot,runtime,monkeypatch):
    from app.api.v1.chat import select_chat_target, SelectionRequest
    from fastapi import HTTPException
    planned=plan_operation(HISTORY,scope,inventory,snapshot)
    calls=[]
    windows=[]
    frozen=get_pending_action(planned.interaction['action_id']).arguments.copy()
    async def handler(farm_id=None,device_id=None,days=7,hours=None,start_ts=None,end_ts=None,channel_id=None):
        calls.append((farm_id,device_id,days))
        windows.append((start_ts,end_ts,channel_id))
        return MCPToolResult.json_result({'history':[],'days_queried':days})
    monkeypatch.setitem(tool_registry._handlers,'pump.get_history',handler)
    monkeypatch.setattr(EntityVerifier,'load_inventory',AsyncMock(return_value=inventory))
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[F1,F2]))))
    user=NS(id=scope.user_id,role='ADMIN',farm_id=F1)
    request=SelectionRequest(action_id=planned.interaction['action_id'],choice_id=str(D1),session_id=scope.conversation_id,selected_farm_id=str(F1))
    result=await select_chat_target(request,user,db)
    assert result['status']=='EXECUTED' and '7 ngày' in result['message']
    assert calls==[(str(F1),str(D1),7)]
    assert windows==[(frozen['start_ts'],frozen['end_ts'],'pump')]
    with pytest.raises(HTTPException):await select_chat_target(request,user,db)
    assert len(calls)==1

@pytest.mark.asyncio
async def test_selection_api_rechecks_farm_context_and_permission(scope,inventory,snapshot,runtime,monkeypatch):
    from app.api.v1.chat import select_chat_target, SelectionRequest
    from fastapi import HTTPException
    planned=plan_operation(HISTORY,scope,inventory,snapshot)
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[F1,F2]))))
    user=NS(id=scope.user_id,role='ADMIN',farm_id=F1)
    request=SelectionRequest(action_id=planned.interaction['action_id'],choice_id=str(D1),session_id=scope.conversation_id,selected_farm_id=str(F2))
    with pytest.raises(HTTPException):await select_chat_target(request,user,db)
    runtime.rpc.assert_not_awaited()
    assert get_pending_action(request.action_id).status=='PENDING'

@pytest.mark.asyncio
async def test_duplicate_request_has_one_pending_and_one_dispatch(scope,runtime):
    args={'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5}
    first=await tool_registry.execute('device.control',args)
    second=await tool_registry.execute('device.control',dict(args))
    token=json.loads(first.content[0]['text'])['action_id']
    assert token==json.loads(second.content[0]['text'])['action_id']
    await tool_registry.confirm_and_execute(token,'confirm')
    again=await tool_registry.execute('device.control',args)
    assert json.loads(again.content[0]['text'])['status']=='already_processed'
    runtime.rpc.assert_awaited_once()

@pytest.mark.asyncio
async def test_timed_transport_contract_no_untimed_fallback(scope,runtime,monkeypatch):
    from app.services.device_command_service import DeviceCommandService
    # Restore actual transport implementation, with HTTP and authentication simulated.
    original = __import__('inspect').getsourcefile(DeviceCommandService)
    import importlib.util
    spec=importlib.util.spec_from_file_location('timed_transport_under_test',original)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    posts=[]
    async def post(url,**kwargs):
        posts.append((url,kwargs['json']))
        return NS(status_code=200)
    client=NS(post=post)
    @asynccontextmanager
    async def http(*args,**kwargs):yield client
    monkeypatch.setattr(module.httpx,'AsyncClient',http)
    monkeypatch.setattr(module,'get_tb_token',AsyncMock(return_value='private-test-token'))
    with patch('app.websocket.manager.ws_manager.broadcast_all',AsyncMock()) as broadcast:
        result=await module.DeviceCommandService()._dispatch_rpc(str(D1),True,runtime.device,duration_minutes=5)
    commands=[body for url,body in posts if '/rpc/' in url]
    assert commands==[{'method':'set_coil','params':{'coil_name':'pump','value':True,'duration_seconds':300}}]
    assert len(posts)==1  # No extra telemetry or shared-attribute writes.
    assert broadcast.call_args.args[0]['type']=='DEVICE_COMMAND_STATUS'
    assert result.get('observed') is not True
    posts.clear();runtime.device.metadata_['supports_timed_control']=False
    with pytest.raises(ValueError):await module.DeviceCommandService()._dispatch_rpc(str(D1),True,runtime.device,duration_minutes=5)
    assert not posts

@pytest.mark.asyncio
async def test_weather_safety_is_rechecked_after_approval(scope,runtime,monkeypatch):
    rain=AsyncMock(return_value=0)
    monkeypatch.setattr('app.mcp.core.operational_policy.current_rain',rain)
    args={'farm_id':str(F1),'device_id':str(D1),'action':'on','duration_minutes':5}
    pending=await tool_registry.execute('device.control',args)
    action_id=json.loads(pending.content[0]['text'])['action_id']
    rain.return_value=20
    result=await tool_registry.confirm_and_execute(action_id,'confirm')
    # Guard unchanged (FORECAST_RAIN_LOCKOUT); the branch wording names the forecast amount instead of 'mưa lớn'.
    rendered=render_operation('device.control',result)
    assert result.isError and 'mưa dự báo' in rendered and 'hoãn tưới' in rendered
    runtime.rpc.assert_not_awaited()


@pytest.mark.asyncio
async def test_weather_failure_cannot_erase_known_wet_reading(scope,runtime,monkeypatch):
    # D3 (2026-12-19): "known wet" is the FAO-56 excess-water state; a weather outage cannot clear it.
    monkeypatch.setattr('app.mcp.core.operational_policy.current_fao56_safety',AsyncMock(return_value={'dr_mm':0.0,'decision_status':'POSSIBLE_EXCESS_WATER','balance_status':'SURPLUS'}))
    monkeypatch.setattr('app.mcp.core.operational_policy.current_rain',AsyncMock(side_effect=RuntimeError('simulated unavailable weather')))
    result=await tool_registry.execute('device.control',{'farm_id':str(F1),'device_id':str(D1),'action':'on'})
    assert result.isError and 'FAO-56' in render_operation('device.control',result)
    runtime.rpc.assert_not_awaited()


@pytest.mark.asyncio
async def test_manual_without_timer_uses_approval_then_single_rpc(scope,runtime):
    runtime.safety.return_value=None
    result=await tool_registry.execute('device.control',{'farm_id':str(F1),'device_id':str(D1),'action':'on'})
    assert not result.isError
    pending=json.loads(result.content[0]['text'])
    confirmed=await tool_registry.confirm_and_execute(pending['action_id'],'confirm')
    assert not confirmed.isError
    runtime.rpc.assert_awaited_once()
    assert runtime.rpc.call_args.kwargs['duration_minutes'] is None

@pytest.mark.asyncio
async def test_irrigation_missing_gps_never_uses_system_location(scope,monkeypatch):
    from app.mcp.tools.irrigation_tool import analyze_irrigation_need
    profile={'found':True,'has_coordinates':False,'latitude':None,'longitude':None,'name':'Vườn A'}
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._get_farm_profile',AsyncMock(return_value=profile))
    weather=AsyncMock()
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._fetch_weather_dataset',weather)
    result=await analyze_irrigation_need(farm_id=str(F1),irrigated_area_m2=1000,flow_rate_m3_h=5)
    assert result.isError and 'GPS' in render_operation('irrigation.analyze_need',result)
    weather.assert_not_awaited()

@pytest.mark.asyncio
async def test_irrigation_missing_weather_never_computes_fake_fao(scope,monkeypatch):
    from app.mcp.tools.irrigation_tool import analyze_irrigation_need
    profile={'found':True,'has_coordinates':True,'latitude':10.8,'longitude':106.6,'elevation_m':10,'area_m2':None,'name':'Vườn A'}
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._get_farm_profile',AsyncMock(return_value=profile))
    monkeypatch.setattr('app.mcp.tools.irrigation_tool._fetch_weather_dataset',AsyncMock(side_effect=ValueError('missing day')))
    with patch('app.mcp.tools.irrigation_tool.FAO56IrrigationService') as calculator:
        result=await analyze_irrigation_need(farm_id=str(F1),irrigated_area_m2=1000,flow_rate_m3_h=5)
    assert result.isError and 'thời tiết thực' in render_operation('irrigation.analyze_need',result)
    calculator.assert_not_called()

@pytest.mark.asyncio
async def test_weather_dataset_refuses_missing_days_and_offline_data(monkeypatch):
    from app.mcp.tools.irrigation_tool import _fetch_weather_dataset
    from datetime import date
    service=NS(fetch_dataset=AsyncMock(return_value=NS(source='OFFLINE-CLIMATOLOGY',daily_records=[])))
    monkeypatch.setattr('app.services.weather.get_weather_service',lambda:service)
    with pytest.raises(ValueError):await _fetch_weather_dataset(10.8,106.6,10,target_dt=date(2026,12,6))
    service.fetch_dataset.return_value=NS(source='OPEN-METEO',daily_records=[NS(date=date(2026,12,6))])
    with pytest.raises(ValueError):await _fetch_weather_dataset(10.8,106.6,10,days=7,target_dt=date(2026,12,6))

@pytest.mark.asyncio
async def test_selection_then_control_approval_preserves_origin_farm(scope,inventory,snapshot,runtime,monkeypatch):
    from app.api.v1.chat import select_chat_target, SelectionRequest
    route=plan_operation(CONTROL,scope,inventory,snapshot)
    monkeypatch.setattr(EntityVerifier,'load_inventory',AsyncMock(return_value=inventory))
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[F1,F2]))))
    result=await select_chat_target(SelectionRequest(action_id=route.interaction['action_id'],choice_id=str(D1),session_id=scope.conversation_id,selected_farm_id=str(F1)),NS(id=scope.user_id,role='ADMIN',farm_id=F1),db)
    assert result['interaction']['kind']=='approval'
    pending=get_pending_action(result['interaction']['action_id'])
    assert pending.origin_farm_id==str(F1) and 'duration_minutes' not in pending.arguments
    assert (await tool_registry.confirm_and_execute(pending.action_id,'confirm')).isError is False
    runtime.rpc.assert_awaited_once()
