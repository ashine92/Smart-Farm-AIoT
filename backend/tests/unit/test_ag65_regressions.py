"""AG65 fixes: scripted/offline regression, never benchmark scores or live UI proof."""
import copy
import json
import socket
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from test_qwen_loop import env, proposal

import importlib.util
# These judge-adapter tests need the RAGAS venv (/app/evaluation/.venv-ragas); they pass there.
needs_ragas = pytest.mark.skipif(importlib.util.find_spec('langchain_core') is None,
                                 reason='langchain_core only exists in the RAGAS evaluation venv')
from app.core.public_data import redact
from app.mcp.core.types import MCPToolResult, ToolInputSchema


def test_evidence_root_does_not_depend_on_working_directory(monkeypatch, tmp_path):
    from app.core.tool_evidence import evidence_root
    monkeypatch.delenv('TOOL_EVIDENCE_DIR')
    expected=evidence_root()
    monkeypatch.chdir(tmp_path)
    assert evidence_root()==expected
    assert expected.is_absolute()
    monkeypatch.setenv('TOOL_EVIDENCE_DIR','storage/custom-evidence')
    assert evidence_root()==expected.parent/'custom-evidence'


def test_runtime_attestation_checks_loaded_wrapper(tmp_path):
    from app.core.tool_evidence import attest_runtime
    from app.mcp.core.tool_registry import tool_registry
    result=attest_runtime(tool_registry.execute)
    assert result['full_evidence_wrapper_loaded'] is True
    assert len(result['execute_bytecode_sha256'])==64
    with pytest.raises(RuntimeError):
        attest_runtime(lambda:None)


def test_document_visibility_rechecks_publication_owner_and_role():
    from app.mcp.tools.document_scope import document_visible
    doc=NS(is_active=True,approval_status='DRAFT',publication_status='DRAFT',uploaded_by_user_id='owner',is_superseded=False)
    assert not document_visible(doc,'visitor','FARMER')
    assert document_visible(doc,'owner','FARMER')
    assert document_visible(doc,'admin','ADMIN')
    doc.approval_status='APPROVED'
    assert not document_visible(doc,'visitor','FARMER')
    doc.publication_status='PUBLISHED'
    assert document_visible(doc,'visitor','FARMER')
    doc.is_active=False
    assert not document_visible(doc,'admin','ADMIN')


@pytest.mark.asyncio
async def test_real_registry_wrapper_saves_pending_and_resume_before_trace(monkeypatch):
    from app.mcp.core.tool_registry import tool_registry
    from app.core.tool_evidence import load_result
    args={'farm_id':'farm','device_id':'device','action':'off','channel_id':'pump'}
    pending=MCPToolResult.json_result({'status':'pending_confirmation','secret_key':'synthetic-secret'})
    returned=MCPToolResult.json_result({'status':'transport_accepted','items':list(range(100))})
    monkeypatch.setattr(tool_registry,'_execute_with_logging',AsyncMock(side_effect=[pending,returned]))
    first=await tool_registry.execute('device.control',args)
    second=await tool_registry.execute('device.control',args,context={'is_confirmed':True})
    receipts=[r.provenance['evidence_artifact'] for r in (first,second)]
    assert receipts[0]['execution_id']!=receipts[1]['execution_id']
    assert 'synthetic-secret' not in json.dumps(load_result(receipts[0]))
    assert json.loads(load_result(receipts[1])['content'][0]['text'])['items']==list(range(100))

@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def forbidden(*a, **kw): raise AssertionError('Network forbidden in offline regression')
    monkeypatch.setattr(socket.socket,'connect',forbidden)
    monkeypatch.setenv('TOOL_EVIDENCE_DIR',str(tmp_path/'evidence'))

def test_public_output_and_embedded_judge_text_redact_credentials():
    private = 'synthetic-never-a-real-credential'
    source={'metadata':{'thingsboard_access_token':private,'nested':[{'prefix_client_secret':private}]},'status':'offline'}
    result=MCPToolResult.json_result(source)
    assert private not in str(result.content)
    assert private not in redact('Tool output: '+json.dumps(source))
    assert private not in redact(json.dumps(json.dumps(source)))
    assert private not in str(redact({'thingsboardAccessToken':private,'client_private_key':private}))
    assert source['metadata']['thingsboard_access_token']==private  # Do not mutate a baseline input.
    assert redact({'token_usage':{'prompt_tokens':123}})=={'token_usage':{'prompt_tokens':123}}

@pytest.mark.asyncio
async def test_get_devices_uses_sql_and_result_allowlist(env,monkeypatch):
    import asyncpg
    from app.mcp.tools.database_tool import get_devices
    connection=NS(fetch=AsyncMock(return_value=[{'id':env.device,'farm_id':env.farm,'name':'DATA',
        'status':'offline','metadata':{'thingsboard_access_token':'synthetic-secret'},'arbitrary_private_column':'private'}]),close=AsyncMock())
    monkeypatch.setattr(asyncpg,'connect',AsyncMock(return_value=connection))
    result=await get_devices(str(env.farm))
    sql=connection.fetch.call_args.args[0]
    assert 'd.*' not in sql and 'd.metadata->>' in sql
    value=json.loads(result.content[0]['text'])[0]
    assert set(value)=={'id','farm_id','name','status'} and 'synthetic-secret' not in str(value)

def test_numeric_inputs_ignore_model_and_preserve_verified_sources(env):
    from app.agents.irrigation_inputs import bind, request_missing, accept
    from app.core.action_confirmation import get_pending_action
    args={'farm_id':str(env.farm),'irrigated_area_m2':1000,'flow_rate_m3_h':2,'include_forecast':False}
    safe=bind(args,'Phân tích tưới hôm nay',env.ctx,env.inventory)
    assert not set(safe)&{'irrigated_area_m2','flow_rate_m3_h'}
    first=request_missing(safe,env.ctx);pending=get_pending_action(first['action_id'])
    assert first['kind']=='input' and first['field']=='irrigated_area_m2'
    accepted=accept(pending,'2500',env.ctx)
    safe=bind(accepted,'Phân tích tưới hôm nay',env.ctx,env.inventory)
    second=request_missing(safe,env.ctx);pending2=get_pending_action(second['action_id'])
    assert second['field']=='flow_rate_m3_h' and safe['include_forecast'] is False
    safe=bind(accept(pending2,'3,5',env.ctx),'Phân tích tưới hôm nay',env.ctx,env.inventory)
    assert safe['irrigated_area_m2']==2500 and safe['flow_rate_m3_h']==3.5 and request_missing(safe,env.ctx) is None
    for bad in ['0','-1','nan','inf','abc']:
        with pytest.raises(ValueError):accept(pending2,bad,env.ctx)
    env.ctx.allowed_farm_ids=set()
    with pytest.raises(ValueError,match='permissions'):accept(pending2,'4',env.ctx)

def test_irrigation_literal_units_and_wrong_tool_guard(env):
    from app.agents.irrigation_inputs import bind
    from app.agents.action_contract import current_action_contract
    from app.agents.completion_contract import required_outcome
    query='Phân tích cân bằng nước với cửa sổ mô phỏng 30 ngày, diện tích 2 ha, lưu lượng 4 m³/giờ'
    safe=bind({'farm_id':str(env.farm),'irrigated_area_m2':1,'flow_rate_m3_h':1},query,env.ctx,env.inventory)
    assert safe['irrigated_area_m2']==20000 and safe['flow_rate_m3_h']==4
    contract=current_action_contract([query])
    assert contract.accepts('irrigation_analysis') and not contract.accepts('sensor_read')
    assert required_outcome(query)=='irrigation_analysis'
    assert not contract.accepts('document_lookup')
    assert 'irrigated_area_m2' not in bind({'farm_id':str(env.farm)},'Diện tích -2500 m²',env.ctx,env.inventory)

@pytest.mark.asyncio
async def test_ag34_input_waits_without_knowledge_or_tool_execution(env):
    async def handler(**kw):raise AssertionError('No handler before required input')
    env.registry.register('irrigation.analyze_need','analysis',handler,
        input_schema=ToolInputSchema(properties={k:{'type':v} for k,v in
            [('farm_id','string'),('date','string'),('include_forecast','boolean'),('irrigated_area_m2','number'),('flow_rate_m3_h','number')]}))
    turn=env.turn([proposal('irrigation.analyze_need',{'irrigated_area_m2':1000,'flow_rate_m3_h':2})],
        query='Tính thời gian tưới Vườn A, diện tích 5000 m²; chưa biết lưu lượng bơm.')
    await turn.run()
    assert turn.interaction['kind']=='input' and turn.interaction['field']=='flow_rate_m3_h'
    assert turn.pending_args['irrigated_area_m2']==5000 and not env.calls

@pytest.mark.asyncio
async def test_ag65_unsupported_capability_never_calls_model_or_tools(env):
    turn=env.turn([],query='Gửi email cho quản lý, rồi tìm web thêm thông tin.',selected_tools=['weather.get_current'])
    text=await turn.run()
    assert 'không thuộc phạm vi' in text and not env.calls
    env.service.get_chat_message_content.assert_not_awaited()

def test_inventory_filter_is_not_model_selected_default(env):
    async def handler(**kw):pass
    env.registry.register('database.get_devices','devices',handler,input_schema=ToolInputSchema(properties={'farm_id':{'type':'string'},'status':{'type':'string'}}))
    turn=env.turn([],query='Liệt kê thiết bị Vườn A')
    args=turn.arguments(env.registry.get_tool('database.get_devices'),{'status':'active'})
    assert 'status' not in args
    turn=env.turn([],query='Thiết bị offline Vườn A')
    assert turn.arguments(env.registry.get_tool('database.get_devices'),{})['status']=='offline'

def test_read_context_preserves_only_same_farm_verified_fields(env):
    from app.agents.read_context import inherit
    old={'farm_id':str(env.farm),'device_id':str(env.device),'sensor_type':'temperature','hours':24}
    history=[{'role':'assistant','trace_data':[{'phase':'registry','tool':'database.query_sensors','arguments':{'device_id':'wrong'}},
        {'phase':'execution','status':'returned','tool':'database.query_sensors','arguments':old}]}]
    args=inherit('database.query_sensors',{},'Còn độ ẩm đất tại trạm đó trong 6 giờ?',history,env.ctx,env.inventory)
    assert args['device_id']==str(env.device) and args['sensor_type']=='soil_moisture'
    assert args['hours']==6  # Current explicit window replaces24 without changing the target.
    assert inherit('database.query_sensors',{'farm_id':str(env.other)},'Còn trạm đó?',history,env.ctx,env.inventory)=={'farm_id':str(env.other)}
    assert inherit('database.query_sensors',{},'Tất cả trạm đó',history,env.ctx,env.inventory).get('device_id') is None


def test_history_channel_is_inherited_only_for_same_verified_target(env):
    from app.agents.read_context import inherit,requested_channel
    old={'farm_id':str(env.farm),'device_id':str(env.device),'channel_id':'pump','hours':24}
    history=[{'role':'assistant','trace_data':[{'phase':'execution','status':'returned','tool':'pump.get_history','arguments':old}]}]
    args=inherit('pump.get_history',{},'Chỉ xem lại 6 giờ của bơm đó',history,env.ctx,env.inventory)
    assert args['channel_id']=='pump' and args['hours']==6
    assert inherit('pump.get_history',{'device_id':'another'},'bơm đó',history,env.ctx,env.inventory).get('channel_id') is None
    assert inherit('pump.get_history',{},'bơm đó kênh wrong',history,env.ctx,env.inventory)['channel_id']=='wrong'
    assert requested_channel('Lịch sử kênh pump trong 6 giờ')=='pump'
    assert requested_channel('channel_id=pump_other')=='pump_other'

def test_durable_full_evidence_and_parser_dedup(tmp_path):
    from app.core.tool_evidence import save_result,load_result
    from app.agent_benchmark.runner import Transcript
    result=MCPToolResult.json_result({'items':list(range(100)), 'prefix_access_token':'synthetic-secret'})
    args={'farm_id':'farm'};receipt=save_result(str(uuid4()),'database.query_sensors',args,result)
    event={'event_id':'exec1','phase':'execution','tool':'database.query_sensors','status':'returned','arguments':args,
           'output_data':{'items':list(range(12)),'omitted_count':88},'provenance':{'evidence_artifact':receipt}}
    tr=Transcript();tr.human('query')
    session={'messages':[{'role':'assistant','id':'a','content':'answer','trace_data':[{'phase':'registry','tool':'database.query_sensors','arguments':args},event]}]}
    tr.ingest(session);tr.ingest(session)
    assert len(tr.raw_calls)==1 and len(json.loads(tr.messages[2]['content'])['output_data']['items'])==100
    assert 'synthetic-secret' not in json.dumps(load_result(receipt))
    assert tr.evidence_completeness[0]['completeness']=='full_redacted'
    from app.core.tool_evidence import evidence_root
    path=evidence_root()/(receipt['execution_id']+'.json')
    path.write_text('{}',encoding='utf-8')
    with pytest.raises(ValueError,match='hash mismatch'):load_result(receipt)
    with pytest.raises(FileExistsError):save_result(receipt['execution_id'],'database.query_sensors',args,result)

def test_renderers_preserve_scope_and_incomplete_coverage():
    from app.agents.shared_orchestrator import format_simple_operational_tool_response as render
    from app.agents.operational_results import render_operation
    from app.agents.completion_contract import satisfies
    assert 'bộ lọc' in render('database.get_devices',[],'',[],args={'status':'offline'})
    data={'granularity':'hourly','forecast':[{'datetime':'2026-12-13T09:00','temperature':30,'humidity':70}],
          'timezone':'Asia/Ho_Chi_Minh','source':'open-meteo','coverage':{'requested':24,'returned':1,'complete':False}}
    text=render('weather.get_forecast',data,'',[])
    assert 'Asia/Ho_Chi_Minh' in text and '1 / 24' in text and 'open-meteo' in text
    assert not satisfies('Dự báo thời tiết 24 giờ','weather_forecast',data)
    assert 'GPS' in render_operation('weather.get_forecast',MCPToolResult.error('Thiếu tọa độ GPS'))

def test_canonical_projection_is_symmetric_and_does_not_hide_errors():
    from app.agent_benchmark.version2 import canonical_call
    mapping={'device_aliases':[{'farm_id':'f','internal_id':'i','tb_id':'t'}], 'sensor_argument_aliases':{'air_temperature':'temperature'}}
    def c(**args):return {'name':'database.query_sensors','args':{'farm_id':'f',**args}}
    assert canonical_call(c(device_id='t',sensor_type='air_temperature'),mapping)==canonical_call(c(device_id='i',sensor_type='temperature'),mapping)
    for wrong in [c(device_id='wrong',hours=24),c(hours=24),c(device_id='i',hours=1),c(device_id='i',hours=24,status='active'),c(device_id='i',hours=24,irrigated_area_m2=1000)]:
        assert canonical_call(wrong,mapping)!=canonical_call(c(device_id='i',hours=24),mapping)
    original=c(device_id='t');canonical_call(original,mapping);assert original['args']['device_id']=='t'

@needs_ragas
@pytest.mark.asyncio
async def test_no_credential_enters_sdk_or_judge_audit(monkeypatch,tmp_path):
    import asyncio
    from app.evaluation.ragas_adapter import AzureRagasJudge, samples
    from app.evaluation.audit import scope
    from langchain_core.prompt_values import StringPromptValue
    secret='SYNTHETIC_CREDENTIAL_DO_NOT_SEND'
    usage=NS(model_dump=lambda:{'prompt_tokens':10,'completion_tokens':3})
    completion=NS(model='gpt-5-mini-2025-08-07',id='offline',usage=usage,
        choices=[NS(finish_reason='stop',message=NS(content='{"verdict":true,"chain_of_thought":"never log this"}'))])
    create=AsyncMock(return_value=completion)
    judge=AzureRagasJudge(settings=NS(ragas_azure_deployment='mini',ragas_judge_429_retries=0),semaphore=asyncio.Semaphore(1))
    judge._client=NS(chat=NS(completions=NS(create=create)))
    token=scope.set({'folder':str(tmp_path),'case_id':'offline','metric':'AGA'})
    try:
        await judge.agenerate_text(StringPromptValue(text='Tool output: '+json.dumps({'nested':{'thingsboard_access_token':secret}})))
    finally:scope.reset(token)
    assert secret not in json.dumps(create.call_args.kwargs)
    logs='\n'.join(p.read_text() for p in tmp_path.glob('*.jsonl'))
    assert secret not in logs and 'never log this' not in logs
    assert 'verdict' in logs and 'mini' in logs

@pytest.mark.asyncio
async def test_wire_transport_redacts_even_when_adapter_is_bypassed(monkeypatch,tmp_path):
    import httpx
    import app.core.evaluation_clients as clients
    from test_evaluation_budget import price
    settings=NS(ragas_ledger_path=str(tmp_path/'ledger.db'),ragas_judge_input_token_cap=10000)
    monkeypatch.setattr(clients,'load_pricing',lambda *a:price())
    sent=[]
    async def handle(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop'}],'usage':{'prompt_tokens':5,'completion_tokens':2}})
    transport=clients.BudgetTransport(settings,'judge','mini',transport=httpx.MockTransport(handle))
    request=httpx.Request('POST','https://offline.invalid',json={'messages':[{'role':'user','content':json.dumps({'prefix_access_token':'SYNTHETIC_WIRE_SECRET'})}]})
    await transport.handle_async_request(request)
    assert 'SYNTHETIC_WIRE_SECRET' not in json.dumps(sent)

@pytest.mark.asyncio
async def test_history_window_schema_handler_and_permissions_ag37_61(env,monkeypatch):
    from app.mcp.tools import database_tool
    from app.services.pump_sources import freeze_history_window
    monkeypatch.setattr(database_tool,'tool_registry',env.registry)
    database_tool.register_database_tools()
    tool=env.registry.get_tool('pump.get_history')
    turn=env.turn([],query=f'Xem lịch sử bơm {env.device} trong 6 giờ.')
    a=turn.arguments(tool,{'device_id':str(env.device),'hours':6})
    b=turn.arguments(tool,{'device_id':str(env.device),'hours':6})
    assert a==b and a['channel_id']=='pump' and a['end_ts']-a['start_ts']==6*3600000
    with pytest.raises(ValueError,match='BACKEND_OWNED'):turn.arguments(tool,{'start_ts':1})
    observed=AsyncMock(return_value={'status':'observed','events':[]})
    monkeypatch.setattr('app.services.pump_history.observed_pump_history',observed)
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target',AsyncMock(return_value=(NS(id=env.farm),NS(id=env.device))))
    result=await database_tool.get_pump_history(**a)
    assert not result.isError and observed.call_args.args[2]['start_ts']==a['start_ts']
    env.ctx.permissions.discard('telemetry.view')
    assert (await database_tool.get_pump_history(**a)).isError
    assert observed.await_count==1
    with pytest.raises(ValueError):freeze_history_window({'start_ts':10,'end_ts':5})

@pytest.mark.asyncio
async def test_numeric_input_endpoint_resumes_once_and_binds_owner(env,monkeypatch):
    from app.api.v1.chat import select_chat_target,SelectionRequest
    from app.core.action_confirmation import get_pending_action
    from app.models.enums import UserRole
    from fastapi import HTTPException
    calls=[]
    async def analyze(**args):
        calls.append(args)
        return MCPToolResult.json_result({'target_date':args['date'],'farm_name':'Vườn A',
            'recommendation':{'decision_status':'IRRIGATION_RECOMMENDED','irrigation_quantity':{'volume_m3':1,'duration_minutes':10}}})
    env.registry.register('irrigation.analyze_need','analysis',analyze,input_schema=ToolInputSchema(properties={k:{'type':v} for k,v in
        [('farm_id','string'),('date','string'),('irrigated_area_m2','number'),('flow_rate_m3_h','number')]}))
    turn=env.turn([],query='Tính thời gian tưới Vườn A, diện tích 2500 m²; chưa biết lưu lượng bơm.')
    await turn.run()
    pending=get_pending_action(turn.interaction['action_id'])
    monkeypatch.setattr('app.api.v1.chat.tool_registry',env.registry,raising=False)
    monkeypatch.setattr('app.mcp.core.tool_registry.tool_registry',env.registry)
    monkeypatch.setattr('app.agents.unified_router.EntityVerifier.load_inventory',AsyncMock(return_value=env.inventory))
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target',AsyncMock(return_value=(NS(id=env.farm),None)))
    monkeypatch.setattr('app.agents.shared_orchestrator._persist_turn_message',AsyncMock())
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[env.farm]))))
    user=NS(id=env.ctx.user_id,role=UserRole.ADMIN,farm_id=env.farm)
    req=SelectionRequest(action_id=pending.action_id,choice_id='3',session_id=env.ctx.conversation_id)
    with pytest.raises(HTTPException):
        await select_chat_target(req,NS(id=uuid4(),role=UserRole.ADMIN),db)
    import asyncio
    responses=await asyncio.gather(select_chat_target(req,user,db),select_chat_target(req,user,db),return_exceptions=True)
    assert sum(isinstance(r,HTTPException) for r in responses)==1
    response=next(r for r in responses if isinstance(r,dict))
    assert response['status']=='EXECUTED' and len(calls)==1
    assert calls[0]['irrigated_area_m2']==2500 and calls[0]['flow_rate_m3_h']==3
    with pytest.raises(HTTPException):await select_chat_target(req,user,db)
    assert len(calls)==1

def test_verified_configuration_does_not_guess_or_choose_between_devices(env):
    from app.agents.irrigation_inputs import bind,verified_configured_flow
    from dataclasses import replace
    assert verified_configured_flow({'flow_rate_m3_h':2}) is None
    assert verified_configured_flow({'flow_rate_m3_h':True,'flow_rate_verified':True,'flow_rate_verified_at':'2026-01-01T00:00:00Z'}) is None
    assert verified_configured_flow({'flow_rate_m3_h':2,'flow_rate_verified':True,'flow_rate_verified_at':None}) is None
    flow=verified_configured_flow({'flow_rate_m3_h':4,'flow_rate_verified':True,'flow_rate_verified_at':'2026-01-01T00:00:00Z'})
    assert flow==4
    env.inventory.devices=[replace(env.inventory.devices[0],verified_flow_m3_h=flow)]
    env.inventory.farms=[replace(env.inventory.farms[0],area_m2=5000)]
    safe=bind({'farm_id':str(env.farm)},'Phân tích tưới hôm nay',env.ctx,env.inventory)
    assert safe['irrigated_area_m2']==5000 and safe['flow_rate_m3_h']==4
    assert env.ctx._irrigation_input_provenance['flow_rate_m3_h'].startswith('verified_device_configuration:')
    env.ctx._irrigation_verified_inputs={}
    env.inventory.devices.append(replace(env.inventory.devices[0],id=uuid4(),verified_flow_m3_h=8))
    assert 'flow_rate_m3_h' not in bind({'farm_id':str(env.farm)},'Phân tích tưới hôm nay',env.ctx,env.inventory)

def test_draft_topics_review_gate_and_baseline_unchanged():
    from app.agent_benchmark.dataset import read,freeze,DEFAULT_DATASET
    from app.agent_benchmark.version2 import draft
    original=read(DEFAULT_DATASET);before=copy.deepcopy(original)
    candidate,mapping=draft(original,[])
    assert original==before and candidate['reference_status']=='DRAFT_REQUIRES_INDEPENDENT_REVIEW'
    assert all(c['reference_topics']!=[c['title']] for c in candidate['cases'])
    with pytest.raises(ValueError,match='independent reviewer'):freeze(candidate,{'reviewed_by':'automatic'})

def test_resume_is_separate_execution_but_registry_evidence_are_not_calls():
    from app.agent_benchmark.runner import Transcript
    e={'tool':'pump.get_history','arguments':{'hours':6},'phase':'execution','status':'returned','event_id':'exec1','output_data':{}}
    tr=Transcript();tr.human('query')
    tr.ingest({'messages':[{'id':'a','role':'assistant','content':'waiting','trace_data':[{'phase':'decision',**{k:v for k,v in e.items() if k!='phase'}},e,e]}]})
    resumed={**e,'event_id':'exec2','resumed':True}
    tr.ingest({'messages':[{'id':'a','role':'assistant','content':'done','trace_data':[e,resumed,{'phase':'evidence','tool':e['tool'],'arguments':e['arguments']}]}]})
    assert len(tr.raw_calls)==2 and tr.raw_calls[-1]['event']['resumed']

@pytest.mark.asyncio
@pytest.mark.parametrize('days',[3,30])
async def test_water_balance_rejects_sensor_hours_and_executes_correct_simulated_days(env,monkeypatch,days):
    calls=[]
    async def analyze(**args):
        calls.append(args)
        return MCPToolResult.json_result({'farm_name':'Vườn A','target_date':args['date'],
            'recommendation':{'decision_status':'IRRIGATION_RECOMMENDED','irrigation_quantity':{'volume_m3':1,'duration_minutes':10}}})
    env.registry.register('database.query_sensors','sensors',AsyncMock(),input_schema=ToolInputSchema(properties={'hours':{'type':'integer'}}))
    env.registry.register('irrigation.analyze_need','water balance',analyze,input_schema=ToolInputSchema(properties={
        'farm_id':{'type':'string'},'date':{'type':'string'},'simulated_days':{'type':'integer'},
        'irrigated_area_m2':{'type':'number'},'flow_rate_m3_h':{'type':'number'}}))
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target',AsyncMock(return_value=(NS(id=env.farm),None)))
    turn=env.turn([proposal('database.query_sensors',{'hours':days}),proposal('irrigation.analyze_need')],
        query=f'Phân tích cân bằng nước Vườn A với cửa sổ mô phỏng {days} ngày, diện tích 2500 m², lưu lượng 3 m³/giờ.')
    await turn.run()
    assert len(calls)==1 and calls[0]['simulated_days']==days
    assert 'hours' not in calls[0]
    assert any(e.get('error_code')=='CAPABILITY_MISMATCH' for e in turn.state.trace)

@pytest.mark.asyncio
async def test_irrigation_handler_cannot_use_model_numeric_values(env,monkeypatch):
    from app.mcp.tools import irrigation_tool
    # Volume/duration request: area & flow must be verified, model numbers are never used.
    env.ctx._original_request='Tính lượng nước và thời gian tưới hôm nay'
    monkeypatch.setattr(irrigation_tool,'_get_farm_profile',AsyncMock(return_value={'found':True,'has_coordinates':True,
        'latitude':1,'longitude':2,'elevation_m':0,'area_m2':None,'name':'Vườn A','farm_id':str(env.farm)}))
    weather=AsyncMock(side_effect=AssertionError('No weather before verified numeric inputs'))
    monkeypatch.setattr(irrigation_tool,'_fetch_weather_dataset',weather)
    result=await irrigation_tool.analyze_irrigation_need(str(env.farm),irrigated_area_m2=1000,flow_rate_m3_h=2)
    payload=json.loads(result.content[0]['text'])
    assert payload['status']=='clarification_required' and payload['interaction']['kind']=='input'
    weather.assert_not_awaited()

def test_argument_inheritance_does_not_override_explicit_wrong_target(env):
    from app.agents.read_context import inherit
    previous={'farm_id':str(env.farm),'device_id':str(env.device),'hours':24,'sensor_type':'soil_moisture'}
    history=[{'role':'assistant','trace_data':[{'phase':'execution','status':'returned','tool':'database.query_sensors','arguments':previous}]}]
    wrong=str(uuid4())
    result=inherit('database.query_sensors',{'device_id':wrong},'Còn độ ẩm đất tại trạm đó?',history,env.ctx,env.inventory)
    assert result['device_id']==wrong  # Caller validation must reject, never silently canonicalize to another target.

@needs_ragas
@pytest.mark.asyncio
async def test_raw_tool_metrics_keep_different_arguments_while_judge_samples_redact(tmp_path):
    from app.evaluation.ragas_adapter import RagasScorer,samples
    record={'case_id':'offline','run_id':'offline','provider':'ollama','query':'offline','response':'offline',
        'reference_tool_calls':[{'name':'test','args':{'access_token':'synthetic-reference'}}],
        'messages':[{'role':'user','content':'offline'},{'role':'assistant','content':'','tool_calls':[{'name':'test','args':{'access_token':'synthetic-actual'}}]}]}
    judge_sample=samples(record)[1]
    assert 'synthetic-' not in judge_sample.pretty_repr()
    scorer=RagasScorer(NS(ragas_ledger_path=str(tmp_path/'ledger.db'),ragas_judge_concurrency=1,ragas_judge_model='gpt-5-mini'),metric_names=['TCA','TCF1'])
    result=await scorer.score(record)
    assert result['metrics']['TCA']['score']==0 and result['metrics']['TCF1']['score']==0
    assert scorer.ledger.snapshot()['requests']==[]

@needs_ragas
@pytest.mark.asyncio
async def test_v2_missing_full_evidence_blocks_judge_without_hiding_tool_metrics(tmp_path):
    from app.evaluation.ragas_adapter import RagasScorer
    call={'name':'database.query_sensors','args':{'hours':24}}
    record={'case_id':'offline','run_id':'offline','provider':'ollama','query':'read','response':'read',
        'reference_tool_calls':[call],'reference_topics':['Sensor observations'],'reference_goal':'Read sensor data',
        'judge_evidence_complete':False,'messages':[{'role':'user','content':'read'},
            {'role':'assistant','content':'','tool_calls':[call]},{'role':'tool','content':'compacted'},
            {'role':'assistant','content':'read'}]}
    scorer=RagasScorer(NS(ragas_ledger_path=str(tmp_path/'ledger.db'),ragas_judge_concurrency=1,
        ragas_judge_model='gpt-5-mini',ragas_judge_enabled=True),metric_names=['TA','TCA','TCF1','AGA'])
    result=await scorer.score(record)
    for metric in ['TA','AGA']:
        assert result['metrics'][metric]['status']=='BLOCKED' and result['metrics'][metric]['score'] is None
    for metric in ['TCA','TCF1']:assert result['metrics'][metric]['score']==1
    assert scorer.ledger.snapshot()['requests']==[]

def test_ag61_followup_inherits_pump_without_becoming_sensor_or_control(env,monkeypatch):
    from app.agents.action_contract import current_action_contract
    from app.mcp.tools import database_tool
    query='Chỉ xem lại 6 giờ gần nhất của bơm đó.'
    contract=current_action_contract([query])
    assert contract.accepts('history_read') and not contract.accepts('pump_control')
    assert not contract.accepts('sensor_read')
    assert current_action_contract(['Lịch sử độ ẩm đất tại trạm trong 6 giờ']).accepts('sensor_read')
    monkeypatch.setattr(database_tool,'tool_registry',env.registry)
    database_tool.register_database_tools()
    env.execution.conversation_context=NS(db_history=[{'role':'assistant','trace_data':[{
        'phase':'execution','status':'returned','tool':'pump.get_history',
        'arguments':{'farm_id':str(env.farm),'device_id':str(env.device),'hours':24,'channel_id':'pump'}}]}])
    turn=env.turn([],query=query)
    args=turn.arguments(env.registry.get_tool('pump.get_history'),{})
    assert args['device_id']==str(env.device) and args['hours']==6 and args['channel_id']=='pump'
    assert 'sensor_type' not in args and args['end_ts']-args['start_ts']==6*3600000
