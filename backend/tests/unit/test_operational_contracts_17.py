"""Regressions use real handlers/state/renderers, not canned final answers."""
import asyncio
import json
from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
import httpx
import pytest
from app.agents.knowledge_fallback import parse_tool_result
from app.agents.completion_contract import satisfies
from app.agents.structured_results import render_structured,render_public_fields
from app.agents.turn_context import evidence_projection
from app.mcp.core.types import MCPToolResult,ToolInputSchema
from test_qwen_loop import env,proposal

@pytest.fixture(autouse=True)
def isolate_registry_database(monkeypatch):
    @asynccontextmanager
    async def db():
        yield NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(first=lambda:None,all=lambda:[]),scalar_one_or_none=lambda:None)))
    monkeypatch.setattr('app.core.database.get_session_context',db)

@pytest.mark.parametrize('part,wrong,right',[
 ('Tạo bản nháp ghi nhận C3 cho trang trại','farm_list','draft_create'),
 ('Cho tôi thông tin tài khoản admin','user_list','user_detail'),
 ('Gửi email tới Nguyen Anh','notification_list','email_send'),
 ('Đọc tài liệu Sổ tay','document_lookup','document_read'),
 ('Tạo báo cáo Markdown tên TEST','alarm_read','report_create'),
 ('Dữ liệu cảm biến mới nhất','weather_read','sensor_read'),
])
def test_intermediate_lookup_cannot_satisfy_final_outcome(part,wrong,right):
    assert not satisfies(part,wrong,{'status':'success'})

@pytest.mark.asyncio
async def test_farm_list_then_draft_does_not_finish_early_or_invent_fields(env):
    e=env;calls=[]
    async def farms():calls.append('farm');return MCPToolResult.json_result({'items':[],'total':0})
    from app.mcp.tools.vietgap_tool import vietgap_create_draft
    async def draft(**args):calls.append('draft');return await vietgap_create_draft(**args)
    e.registry.register('farm.list','Liệt kê trang trại',farms)
    e.registry.register('vietgap.create_draft','Tạo bản nháp C3',draft,ToolInputSchema(properties={'form_code':{'type':'string'},'data':{'type':'object'}},required=['form_code','data']),operation_kind='draft_create')
    turn=e.turn([proposal('farm.list'),proposal('vietgap.create_draft',{'form_code':'C3','data':{}})],query='Tạo bản nháp ghi nhận C3 cho trang trại.',selected_tools=['farm.list','vietgap.create_draft'])
    text=await turn.run()
    # Branch design: the shortlist follows the requested operation kind, so an unneeded
    # farm.list lookup is refused (TOOL_OUTSIDE_SHORTLIST) and never executed.
    assert calls==['draft'] and turn.state.reason=='CLARIFY'
    assert any(t.get('reason')=='TOOL_OUTSIDE_SHORTLIST' or t.get('code')=='TOOL_OUTSIDE_SHORTLIST' for t in turn.state.trace)
    assert not turn.goal_status()['all_parts_satisfied']
    assert 'activity_date' in text
    draft_evidence=[v for v in turn.evidence_store.values() if isinstance(v,dict) and 'preview' in v]
    # No value is invented for the draft: every previewed field is still empty.
    assert draft_evidence and not any(v not in (None,'',[],{}) for v in draft_evidence[-1]['preview'].values())

@pytest.mark.asyncio
async def test_user_list_finishes_once_and_renders_without_json(env):
    e=env;calls=[];e.ctx.permissions.add('user.manage')
    async def users(**args):
        calls.append(args);return MCPToolResult.json_result({'users':[{'id':str(uuid4()),'username':'u','role':'FARMER','is_active':True}], 'total':1,'page':1,'page_size':10,'applied_filters':args})
    e.registry.register('user.list','Liệt kê tài khoản',users,ToolInputSchema(properties={'role_filter':{'type':'string'},'is_active':{'type':'boolean'},'limit':{'type':'integer'}}),operation_kind='user_list')
    turn=e.turn([proposal('user.list',{'role_filter':'FARMER','is_active':True,'limit':10})]*3,query='Liệt kê tối đa 10 tài khoản đang hoạt động có vai trò farmer.',selected_tools=['user.list'])
    text=await turn.run()
    assert len(calls)==1 and turn.state.model_calls==1 and turn.state.reason=='ANSWER'
    assert '| Vai trò |' in text and '{' not in text

@pytest.mark.asyncio
async def test_evidence_id_cannot_become_document_entity_or_execute(env):
    e=env
    async def read(**args):raise AssertionError('must not execute')
    e.registry.register('document.get','Đọc tài liệu',read,ToolInputSchema(properties={'document_id':{'type':'string','format':'uuid','x-entity-collection':'documents'}}),operation_kind='document_read')
    turn=e.turn([proposal('document.get',{'document_id':'e1'})],query='Đọc tài liệu.',selected_tools=['document.get'])
    await turn.run()
    assert turn.state.reason=='CLARIFY' and turn.state.tool_attempts==0

@pytest.mark.asyncio
async def test_each_tool_has_fresh_deadline_but_turn_budget_is_shared(env,monkeypatch):
    e=env;e.agent.settings.qwen_tool_timeout=.4;e.agent.settings.qwen_turn_timeout=2
    async def a():await asyncio.sleep(.25);return MCPToolResult.json_result({'value':'a'})
    async def b():await asyncio.sleep(.25);return MCPToolResult.json_result({'value':'b'})
    e.registry._handlers['check.a']=a;e.registry._handlers['check.b']=b
    # This tests handler deadlines, not a live DB catalog override lookup.
    from contextlib import asynccontextmanager
    @asynccontextmanager
    async def catalog_db():
        yield NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(first=lambda:None))))
    monkeypatch.setattr('app.core.database.get_session_context',catalog_db)
    turn=e.turn([proposal('check.a'),proposal('check.b'),{'action':'answer','coverage':{'r1':['e1'],'r2':['e2']}}])
    await turn.run()
    assert turn.state.reason=='ANSWER' and turn.state.tool_attempts==2
    assert 0 < turn.state.remaining < 2
    spans=[x for x in turn.state.trace if x.get('invocation_timeout_seconds')]
    assert len(spans)==2 and all(x['invocation_timeout_seconds']<=.4 for x in spans)

def test_projection_deduplicates_content_not_source_metadata():
    full={'documents':[{'id':'d','content':'same'}],'evidence':[{'text':'same','metadata':{'unit':'mm','warnings':['uncertain']}}]}
    projected=evidence_projection(full)
    assert 'text' not in projected['evidence'][0]
    assert projected['evidence'][0]['metadata']['warnings']==['uncertain']
    assert full['evidence'][0]['text']=='same'

@pytest.mark.parametrize('name,data,required',[
 ('notification.list',{'notifications':[],'unread_only':True},'không có thông báo chưa đọc'),
 ('vietgap.get_form',{'form_code':'C3','columns':['Ngày','Lượng'],'rows':[],'standard_code':'TCVN fixture'},'Biểu mẫu trống'),
 ('vietgap.check_completeness',{'forms':[{'form_code':'C4','total_records':0,'completeness_score':None,'status':'NEEDS_APPLICABILITY'}]},'không phải chứng nhận'),
 ('toc.query',{'matches':[{'title':'Quản lý nước tưới','target_pdf_page':None,'section_path':['Chăm sóc','Nước']}],'source':'markdown_headings'},'Quản lý nước tưới'),
 ('knowledge.search',{'documents':[{'id':'d','source':'UBND Lâm Đồng','content':'| Giống | cm |\n| Queen | 20–30 |'}]},'Queen'),
 ('web.search',{'results':[{'title':'Nguồn','url':'https://www.fao.org/test','snippet':'trích đoạn','publisher':'FAO'}]},'https://www.fao.org/test'),
])
def test_public_renderers_do_not_dump_json(name,data,required):
    text=render_structured(name,data)
    assert required in text and '"documents"' not in text and '"status"' not in text
    assert 'MD2' not in text

def test_generic_renderer_hides_credentials_and_keeps_zero_units():
    text=render_public_fields('fixture',{'value':0,'unit':'mm','password_hash':'SECRET','access_token':'SECRET'})
    assert 'SECRET' not in text and '| value | 0 |' in text and 'mm' in text

def test_rag_renderer_keeps_source_warnings_without_changing_table_labels():
    text=render_structured('knowledge.search',{'warnings':['OCR chưa đối chiếu'], 'documents':[{'content':'| Giống | cm |\n| Queen | 20–30 |','metadata':{'warnings':['Đơn vị cần kiểm tra']}}]})
    assert 'OCR chưa đối chiếu' in text and 'Đơn vị cần kiểm tra' in text
    assert 'Queen' in text and 'MD2' not in text

def test_empty_alarm_result_has_explicit_scope():
    from app.agents.operational_results import render_operation
    assert 'Không có cảnh báo' in render_operation('database.get_alarms',MCPToolResult.json_result([]))

@pytest.mark.asyncio
async def test_alarm_all_is_not_a_fake_severity_filter_and_renderer_uses_real_fields(env,monkeypatch):
    from app.mcp.tools.database_tool import get_alarms
    from app.agents.operational_results import render_operation
    connection=NS(fetch=AsyncMock(return_value=[{'id':str(uuid4()),'alarm_type':'low_soil_moisture','message':'Dry','triggered_at':'2026-12-08T10:00:00Z','severity':'WARNING','status':'ACTIVE'}]),close=AsyncMock())
    connect=AsyncMock(return_value=connection)
    monkeypatch.setattr('asyncpg.connect',connect)
    result=await get_alarms(farm_id=str(env.farm),severity='all')
    assert not result.isError and 'a.severity =' not in connection.fetch.call_args.args[0]
    rendered=render_operation('database.get_alarms',result)
    assert 'low_soil_moisture' in rendered and '2026-12-08T10:00:00Z' in rendered
    connect.reset_mock()
    assert (await get_alarms(farm_id=str(env.farm),severity='unknown')).isError
    connect.assert_not_awaited()

def test_user_role_filter_does_not_become_username_search(env):
    env.registry.register('user.list','Accounts',AsyncMock(),ToolInputSchema(properties={'role_filter':{'type':'string'},'search':{'type':'string'},'is_active':{'type':'boolean'}}),operation_kind='user_list')
    turn=env.turn([],query='Liệt kê tối đa 10 tài khoản đang hoạt động có vai trò farmer.')
    args=turn.arguments(env.registry.get_tool('user.list'),{'search':'farmer'})
    assert args['role_filter']=='FARMER' and args['is_active'] is True and 'search' not in args

@pytest.mark.asyncio
async def test_notification_invalid_or_missing_id_never_opens_database(env,monkeypatch):
    from app.mcp.tools.notification_tool import mark_notification_read
    db=AsyncMock(side_effect=AssertionError('no database'))
    monkeypatch.setattr('app.core.database.get_session_context',db)
    invalid=await mark_notification_read('1234567890abcdef')
    missing=await mark_notification_read()
    assert invalid.isError and parse_tool_result(missing)[1]['status']=='clarification_required'
    db.assert_not_called()

@pytest.mark.asyncio
async def test_report_artifact_roundtrip_owner_and_idempotency(env,tmp_path,monkeypatch):
    from app.mcp.tools.filesystem_tool import generate_report
    from app.services.chat_report_artifacts import load_owned_report
    monkeypatch.setenv('REPORTS_DIR',str(tmp_path))
    a=parse_tool_result(await generate_report('TEST — Tổng hợp nông trại','Cảm biến: 0 mm.'))[1]
    b=parse_tool_result(await generate_report('TEST — Tổng hợp nông trại','Cảm biến: 0 mm.'))[1]
    assert a['filename']==b['filename'] and len(list(tmp_path.glob('*.md')))==1
    path,meta=load_owned_report(a['filename'],env.ctx.user_id)
    assert '0 mm' in path.read_text() and meta['farm_id']==str(env.farm)
    with pytest.raises(PermissionError):load_owned_report(a['filename'],uuid4())
    with pytest.raises(FileNotFoundError):load_owned_report('../escape',env.ctx.user_id)

@pytest.mark.asyncio
async def test_report_write_failure_never_reports_success(env,monkeypatch):
    from app.mcp.tools.filesystem_tool import generate_report
    monkeypatch.setattr('app.services.chat_report_artifacts.persist_markdown',lambda *a:(_ for _ in ()).throw(OSError('disk full')))
    assert (await generate_report('TEST','content')).isError

@pytest.mark.asyncio
async def test_markdown_toc_does_not_invent_pdf_pages(tmp_path):
    from app.mcp.tools.toc_tool import _extract_toc_from_markdown_file
    path=tmp_path/'content.md';path.write_text('# Quản lý nước tưới\n'+('\n'*100))
    data=_extract_toc_from_markdown_file(path,'fixture')
    assert data['source']=='markdown_headings' and data['toc_entries'][0]['target_pdf_page'] is None

@pytest.mark.parametrize('error,code',[(ValueError('Unsupported query field: d'),'PROTOCOL_OR_SCHEMA_ERROR'),(PermissionError('401'),'AUTHENTICATION_REQUIRED'),(PermissionError('403'),'AUTHORIZATION_DENIED'),(TimeoutError(),'SERVICE_TIMEOUT')])
def test_drive_health_error_classification(error,code):
    from app.mcp.client.health import classify_mcp_failure
    assert classify_mcp_failure(error)[0]==code

@pytest.mark.asyncio
async def test_sensor_alarm_report_keeps_goals_and_uses_verified_sources(env,tmp_path,monkeypatch):
    e=env;e.ctx.permissions.add('farm_log.create');monkeypatch.setenv('REPORTS_DIR',str(tmp_path));calls=[]
    async def sensors():calls.append('sensor');return MCPToolResult.json_result([{'farm_id':str(e.farm),'temperature':27,'soil_moisture':0,'recorded_at':'2026-12-08T10:00:00Z'}])
    async def alarms():calls.append('alarm');return MCPToolResult.json_result([])
    from app.mcp.tools.filesystem_tool import generate_report
    async def report(**args):calls.append('report');return await generate_report(**args)
    e.registry.register('database.query_sensors','Đọc dữ liệu cảm biến mới nhất',sensors,operation_kind='sensor_read')
    e.registry.register('database.get_alarms','Đọc cảnh báo hiện có',alarms,operation_kind='alarm_read')
    e.registry.register('report.generate','Tạo báo cáo Markdown',report,ToolInputSchema(properties={'farm_id':{'type':'string'},'title':{'type':'string'},'content_markdown':{'type':'string'}},required=['title','content_markdown']),operation_kind='report_create')
    query='Tạo báo cáo Markdown tên “TEST — Tổng hợp nông trại”, gồm dữ liệu cảm biến mới nhất và cảnh báo hiện có.'
    turn=e.turn([proposal('database.query_sensors'),proposal('database.get_alarms'),proposal('report.generate',{'title':'wrong title'})],query=query,selected_tools=['database.query_sensors','database.get_alarms','report.generate'])
    text=await turn.run()
    assert calls==['sensor','alarm','report'] and turn.state.reason=='ANSWER'
    artifact=next(tmp_path.glob('*.md')).read_text()
    assert 'TEST — Tổng hợp nông trại' in artifact and 'FABRICATED VALUES' not in artifact
    assert 'e1' in artifact and 'e2' in artifact and '27' in artifact
    assert '/api/v1/reports/download/' in text
    from pathlib import Path
    Path('reports/operational_17_report_trace.json').write_text(json.dumps({'scope':'scripted model; real registry/renderers/artifact file; simulator sources','query':query,'trace':turn.state.trace,'answer':text,'calls':calls},ensure_ascii=False,indent=2))

@pytest.mark.asyncio
async def test_drive_health_only_discovery_never_calls_search(monkeypatch):
    from app.api.v1.google_drive_mcp import test_google_drive_connection,GoogleDriveToolCallRequest
    client=NS(endpoint_url='https://drivemcp.googleapis.com/mcp/v1',list_tools=AsyncMock(return_value=[]),call_tool=AsyncMock(side_effect=AssertionError('no business call')),disconnect=AsyncMock())
    monkeypatch.setattr('app.api.v1.google_drive_mcp.GoogleDriveMcpClient',lambda **kw:client)
    monkeypatch.setattr('app.api.v1.google_drive_mcp.GoogleOAuthService',lambda db:NS(get_valid_access_token=AsyncMock(return_value='sandbox-only')))
    result=await test_google_drive_connection(GoogleDriveToolCallRequest(tool_name='tools/list'),NS(),NS(id=uuid4()))
    assert result.data['status']=='PASS' and result.data['rpc_method']=='tools/list'
    client.list_tools.assert_awaited_once();client.call_tool.assert_not_awaited()
    from fastapi import HTTPException
    with pytest.raises(HTTPException):await test_google_drive_connection(GoogleDriveToolCallRequest(tool_name='search_files',arguments={'query':'dứa MD2'}),NS(),NS(id=uuid4()))

@pytest.mark.asyncio
async def test_toc_roman_number_is_not_a_substring_of_vietnamese_topic(monkeypatch):
    from app.mcp.tools.toc_tool import query_document_toc
    monkeypatch.setattr('app.mcp.tools.document_tool.get_document',AsyncMock(return_value=MCPToolResult.json_result({'title':'Book'})))
    monkeypatch.setattr('app.mcp.tools.toc_tool._load_document_toc',lambda _: {'toc_entries':[
        {'number':'I','title':'Chương I: THÔNG TIN CHUNG','level':1,'target_pdf_page':12},
        {'number':'3.6','title':'Quản lý nước tưới và độ ẩm','level':2,'target_pdf_page':49},
        {'number':'3.6.1','title':'Quản lý nước tưới','level':3,'target_pdf_page':49}]})
    data=parse_tool_result(await query_document_toc('quản lý nước tưới',doc_id=str(uuid4())))[1]
    assert [m['number'] for m in data['matches']]==['3.6','3.6.1']
    assert data['matches'][-1]['target_pdf_page']==49

@pytest.mark.asyncio
async def test_document_lookup_then_first_chunks_satisfy_read_and_summary_once(env):
    e=env;e.ctx.permissions.add('kb.view');doc_id=str(uuid4());calls=[]
    async def find(query):calls.append('find');return MCPToolResult.json_result({'documents':[{'id':doc_id,'title':'Sổ tay'}]})
    async def read(**args):
        calls.append('read');assert args['document_id']==doc_id and args['include_chunks'] and args['limit']==10 and args['offset']==0
        return MCPToolResult.json_result({'id':doc_id,'title':'Sổ tay','read_scope':'ordered_chunks','chunks':[{'chunk_index':i,'text':f'Nội dung {i}','content_complete':True} for i in range(10)],'offset':0,'has_more':False})
    e.registry.register('document.find','Tìm tài liệu',find,ToolInputSchema(properties={'query':{'type':'string'}},required=['query']),operation_kind='document_lookup')
    e.registry.register('document.get','Đọc tài liệu',read,ToolInputSchema(properties={'document_id':{'type':'string','x-entity-collection':'documents'},'include_chunks':{'type':'boolean'},'limit':{'type':'integer'},'offset':{'type':'integer'}}),operation_kind='document_read')
    turn=e.turn([proposal('document.find',{'query':'Sổ tay'}),proposal('document.get',{'document_id':doc_id})],query='Đọc tài liệu Sổ tay, lấy tối đa 10 đoạn đầu và tóm tắt nội dung chính.',selected_tools=['document.find','document.get'])
    text=await turn.run()
    assert calls==['find','read'] and turn.state.reason=='ANSWER' and turn.state.model_calls==2
    assert turn.part_evidence=={'r1':['e2'],'r2':['e2']}
    assert 'Nội dung 9' in text and 'chưa khẳng định đã đọc toàn bộ' in text
    from pathlib import Path
    Path('reports/operational_17_document_trace.json').write_text(json.dumps({'scope':'scripted decisions; actual registry/context/renderers; fixture catalog/chunks','trace':turn.state.trace,'answer':text},ensure_ascii=False,indent=2))

def test_embedding_cpu_batch_is_bounded_without_changing_vectors(monkeypatch):
    from app.rag.embeddings.bge_m3 import EmbeddingService
    from unittest.mock import Mock
    model=Mock();model.encode.return_value={'dense_vecs':[[1.,0.],[0.,1.]],'lexical_weights':[{},{}]}
    service=EmbeddingService(model_name='fixture',device='cpu');service._model=model;service._initialized=True
    result=service._encode_hybrid_sync(['first','second'])
    assert model.encode.call_args.kwargs['batch_size']==1
    assert result[0].dense==[1.,0.] and result[1].dense==[0.,1.]

@pytest.mark.asyncio
async def test_email_resolves_before_approval_and_sandbox_executes_once(env,monkeypatch):
    e=env;e.ctx.permissions.add('alarm.manage')
    from app.mcp.tools.notification_tool import register_notification_tools
    monkeypatch.setattr('app.mcp.tools.notification_tool.tool_registry',e.registry);register_notification_tools()
    sent=[]
    async def sink(**args):sent.append(args);return MCPToolResult.json_result({'status':'sent','type':'email','recipient':args['recipient']})
    e.registry._handlers['notification.send']=sink
    unresolved=await e.registry.execute('notification.send',{'type':'email','recipient':'.Nguyen Anh','subject':'TEST cảnh báo','message':'Đây là thông báo kiểm thử'})
    assert parse_tool_result(unresolved)[1]['status']=='clarification_required' and not sent
    pending=await e.registry.execute('notification.send',{'type':'email','recipient':'sandbox@example.invalid','subject':'TEST cảnh báo','message':'Đây là thông báo kiểm thử'})
    data=parse_tool_result(pending)[1];assert data['status']=='pending_confirmation' and not sent
    approved=await e.registry.confirm_and_execute(data['action_id'],'confirm')
    assert not approved.isError and len(sent)==1 and sent[0]['subject']=='TEST cảnh báo'
    replay=await e.registry.confirm_and_execute(data['action_id'],'confirm')
    assert replay.isError and len(sent)==1

def test_wrong_role_result_is_not_evidence_or_an_entity_source(env):
    e=env
    async def users():pass
    e.registry.register('user.list','Danh sách tài khoản',users,operation_kind='user_list')
    turn=e.turn([],query='Liệt kê tài khoản vai trò farmer')
    observation=turn.observe('user.list',{'role_filter':'FARMER','is_active':True},MCPToolResult.json_result({'users':[{'id':str(uuid4()),'username':'farmer','role':'ADMIN','is_active':True}]}))
    assert observation['is_error'] and not turn.known_entity_ids('users')

def test_literal_username_does_not_include_sentence_period_or_change_actor(env):
    from app.agents.qwen_loop import account_name_reference
    assert account_name_reference('Cho tôi thông tin tài khoản admin.')=='admin'
    assert account_name_reference('Cho tôi thông tin tài khoản “admin.”.')=='admin.'
    async def handler(**args):pass
    env.registry.register('user.get','Chi tiết tài khoản',handler,ToolInputSchema(properties={'username':{'type':'string'}}),operation_kind='user_detail')
    original_actor=env.ctx.user_id
    turn=env.turn([],query='Cho tôi thông tin tài khoản admin.')
    args=turn.arguments(env.registry.get_tool('user.get'),{'username':'wrong-user'})
    assert args['username']=='admin' and env.ctx.user_id==original_actor

@pytest.mark.asyncio
async def test_embedding_timeout_does_not_recompute_same_query(monkeypatch):
    import time
    from app.rag.embeddings.bge_m3 import EmbeddingService
    from unittest.mock import Mock
    model=Mock()
    def encode(*a,**kw):time.sleep(.04);return {'dense_vecs':[[1.,0.]],'lexical_weights':[{}]}
    model.encode.side_effect=encode
    service=EmbeddingService(model_name='fixture',device='cpu');service._initialized=True;service._model=model
    with pytest.raises(TimeoutError):await asyncio.wait_for(service.encode_single_query('same query'),.001)
    result=await service.encode_single_query('same query')
    assert model.encode.call_count==1 and result.dense==[1.,0.]

def test_model_guessed_alarm_severity_never_reaches_the_handler(env):
    # 2026-12-20: "high" / "mild,moderate,severe" are not AlarmSeverity values; the handler would refuse to query.
    env.registry.register('database.get_alarms','Alarms',AsyncMock(),ToolInputSchema(properties={'farm_id':{'type':'string'},'severity':{'type':'string'}}),operation_kind='alarm_read')
    tool=env.registry.get_tool('database.get_alarms')
    turn=env.turn([],query='Có cảnh báo nào đang kích hoạt liên quan tới độ mặn hay EC không?')
    for guess in ('high','mild,moderate,severe'):
        assert 'severity' not in turn.arguments(tool,{'severity':guess})
    turn=env.turn([],query='Liệt kê cảnh báo nghiêm trọng đang mở.')
    assert turn.arguments(tool,{'severity':'high'})['severity']=='critical'
