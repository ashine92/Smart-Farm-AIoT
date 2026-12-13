"""Runtime source receipts, actual handlers + SQLite, external transports isolated."""
import asyncio,json,sys,importlib
from contextlib import asynccontextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx,pytest,pytest_asyncio
from sqlalchemy import select
from app.citations.provenance import begin,capture,finish,record_source,record_reference,safe_url
from app.mcp.core.types import MCPToolResult
from app.mcp.core.context import current_tool_call_id
from app.mcp.core.tool_registry import ToolRegistry
from app.models.knowledge import KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from app.models.notification import Notification
from test_four_core_flows import sandbox


def test_empty_error_and_uninstrumented_plugin_are_honest():
    for result in (MCPToolResult.json_result([]),MCPToolResult.error('service failed'),MCPToolResult.json_result({'status':'pending_confirmation'})):
        active,token=begin('plugin.new_tool',{'farm_id':'literal-scope'},None,'tc-test')
        try:receipt=finish(active,result).provenance
        finally:capture.reset(token)
        assert receipt['scope']['farm_id']=='literal-scope'
        assert receipt['data_sources']==[] and receipt['missing'] and receipt['reference_status']=='not_provided'
        assert receipt['tool_call_id']=='tc-test'
        if not result.isError and receipt['status']=='returned':assert receipt['pagination']['returned_count']==0


def test_no_credentials_image_or_arbitrary_internal_link():
    active,token=begin('plugin.read',{'image_data':'data:image/png;base64,SECRET','token':'secret','limit':0},None,None)
    try:
        record_source('plugin','READ',scope={'token':'do-not-output','sql':'SELECT secret FROM private','unit':'mm'},
                      fields=[{'parameter':'image','value':'data:image/png;base64,SECRET'}],url='https://host.test/a?token=secret')
        value=json.dumps(finish(active,MCPToolResult.json_result({})).provenance)
    finally:capture.reset(token)
    assert 'SECRET' not in value and 'do-not-output' not in value and 'SELECT' not in value
    assert safe_url('https://host.test/a?token=secret') is None
    assert safe_url('/api/v1/admin/secrets') is None
    assert safe_url('javascript:alert(1)') is None
    assert safe_url('https://person:pass@host.test/x') is None


def test_versions_and_observation_times_are_not_deduplicated():
    active,token=begin('test',{},None,'tc')
    try:
        for version in ('v1','v1','v2'):
            record_reference({'document_id':str(uuid4()) if version=='v2' else 'same-doc','title':'Doc','version':version,'verification':'declared'})
        for stamp in ('2026-12-01T00:00:00Z','2026-12-01T00:00:00Z','2026-12-02T00:00:00Z'):
            record_source('telemetry','Sensor',provider='test',data_time=stamp,scope={'device_id':'d'})
        result=finish(active,MCPToolResult.json_result({})).provenance
    finally:capture.reset(token)
    assert len(result['references'])==2 and len(result['data_sources'])==2
    assert result['data_sources'][0]['data_time']!=result['retrieved_at']


@pytest_asyncio.fixture
async def registered(sandbox,monkeypatch):
    from app.mcp.tools import register_all_tools
    from app.mcp.core.tool_registry import tool_registry
    before=(dict(tool_registry._tools),dict(tool_registry._handlers),dict(tool_registry._aliases))
    register_all_tools()
    # Actual handlers imported their DB context by value: point each binding at
    # the isolated SQLite DB, never the developer/production database.
    for name,module in list(sys.modules.items()):
        if name.startswith('app.mcp.tools.') and hasattr(module,'get_session_context'):
            monkeypatch.setattr(module,'get_session_context',sandbox.database)
    monkeypatch.setenv('SKIP_DB_LOGGING','1')
    sandbox.ctx.permissions=set(sandbox.ctx.permissions)|{'kb.view','irrigation.view','notification.view','notification.manage','user.manage'}
    async with sandbox.engine.begin() as conn:await conn.run_sync(lambda c:Notification.__table__.create(c,checkfirst=True))
    sandbox.registry=tool_registry
    yield sandbox
    tool_registry._tools,tool_registry._handlers,tool_registry._aliases=before


@pytest.mark.asyncio
async def test_real_database_handlers_scope_pagination_no_extra_queries(registered):
    s=registered
    result=await s.registry.execute('farm.list',{'limit':10,'offset':0})
    receipt=result.provenance
    assert receipt['data_mode']=='SIMULATED'
    assert receipt['scope']['limit']==10 and receipt['pagination']['returned_count']==1
    assert any(source['provider']=='sqlite' and 'Farm' in source['label'] for source in receipt['data_sources'])
    assert receipt['reference_status']=='not_applicable'
    empty=await s.registry.execute('farm.list',{'limit':10,'offset':50})
    assert empty.provenance['pagination']['returned_count']==0 and empty.provenance['data_sources']


@pytest.mark.asyncio
async def test_document_chunks_reference_is_actual_version_and_scope(registered):
    s=registered;identifier=uuid4();chunk_id=uuid4()
    path=s.root/'approved.md';path.write_text('Kiểm tra lá dứa.',encoding='utf-8')
    async with s.sessions() as db:
        db.add(KnowledgeDocument(id=identifier,title='SIMULATED approved guide',file_path=str(path),source_type='PDF',version='fixture-v2',
            approval_status='APPROVED',publication_status='PUBLISHED',chunk_count=1,uploaded_by_user_id=s.expert))
        db.add(KnowledgeChunk(id=chunk_id,document_id=identifier,chunk_index=0,qdrant_point_id=str(uuid4()),text_preview='Kiểm tra lá dứa.',metadata_={'text':'Kiểm tra lá dứa.','page':7}));await db.commit()
    result=await s.registry.execute('document.get',{'document_id':str(identifier),'include_chunks':True,'limit':10})
    assert not result.isError
    ref=next(ref for ref in result.provenance['references'] if ref.get('chunk_id'))
    assert ref['document_id']==str(identifier) and ref['chunk_id']==str(chunk_id)
    assert ref['version']=='fixture-v2' and ref['physical_page']==7 and ref['snippet']=='Kiểm tra lá dứa.'
    assert ref['verification']=='retrieved' and ref['approval_status']=='APPROVED'
    assert 'score' not in ref


@pytest.mark.asyncio
async def test_cancelled_registry_call_has_scoped_receipt_without_retry(registered):
    s=registered;calls=[];started=asyncio.Event()
    async def slow():calls.append(1);started.set();await asyncio.Event().wait()
    s.registry.register('test.cancel','Test transport',slow)
    task=asyncio.create_task(s.registry.execute('test.cancel',{}));await asyncio.wait_for(started.wait(),2);task.cancel()
    with pytest.raises(asyncio.CancelledError):await task
    assert calls==[1]
    assert any(receipt['tool']=='test.cancel' and receipt['status']=='cancelled' for receipt in s.ctx._turn_provenance.values())


@pytest.mark.asyncio
async def test_source_links_recheck_document_visibility_and_artifact_owner(registered,tmp_path,monkeypatch):
    from app.api.v1.knowledge import get_document_content,view_document_pdf
    from app.services.chat_report_artifacts import persist_markdown,load_owned_report
    from fastapi import HTTPException
    s=registered;identifier=uuid4();file=tmp_path/'private.md';file.write_text('PRIVATE SOURCE')
    async with s.sessions() as db:
        doc=KnowledgeDocument(id=identifier,title='Draft',source_type='PDF',file_path=str(file),approval_status='DRAFT',publication_status='DRAFT',uploaded_by_user_id=s.admin)
        db.add(doc);await db.commit()
        visitor=NS(id=uuid4(),role='FARMER')
        for endpoint in (get_document_content,view_document_pdf):
            with pytest.raises(HTTPException) as denied:await endpoint(identifier,db,visitor)
            assert denied.value.status_code==404
    monkeypatch.setenv('REPORTS_DIR',str(tmp_path/'reports'))
    name,_=persist_markdown('SIMULATED report','fixture',s.ctx)
    with pytest.raises(PermissionError):load_owned_report(name,uuid4())
    assert load_owned_report(name,s.ctx.user_id)[0].is_file()


@pytest.mark.asyncio
async def test_report_inherits_exact_used_sources_and_preserves_manifest(registered,monkeypatch):
    s=registered;monkeypatch.setenv('REPORTS_DIR',str(s.root/'reports'))
    farm=await s.registry.execute('farm.get',{'farm_id':str(s.farm)})
    s.ctx._report_source_execution_ids=[farm.provenance['execution_id']]
    report=await s.registry.execute('report.generate',{'title':'SIMULATED report','content_markdown':'Dữ liệu thật từ SQLite fixture.'})
    assert not report.isError
    assert any(source['source_id']==farm.provenance['data_sources'][0]['source_id'] for source in report.provenance['data_sources'])
    payload=json.loads(report.content[0]['text'])
    manifest=json.loads((s.root/'reports'/payload['filename'].replace('.md','.json')).read_text())
    assert manifest['provenance'][0]['execution_id']==farm.provenance['execution_id']
    s.ctx.request_id=str(uuid4())
    from app.citations.provenance import inherit_report_sources
    active,token=begin('report.generate',{},s.ctx,None)
    try:assert inherit_report_sources(s.ctx)==[]
    finally:capture.reset(token)


@pytest.mark.asyncio
async def test_weather_captures_actual_request_units_and_zero(registered,monkeypatch):
    s=registered
    from app.mcp.tools import weather_tool
    monkeypatch.setattr(weather_tool,'_fetch_weather_cache_for_farm',AsyncMock(return_value=None))
    monkeypatch.setattr(weather_tool,'_fetch_farm_coordinates',AsyncMock(return_value=(10,106,'SIMULATED farm','test')))
    requests=[];RealClient=httpx.AsyncClient
    def transport(request):
        requests.append(request)
        return httpx.Response(200,json={'current':{'time':'2026-12-09T08:00','temperature_2m':0,'relative_humidity_2m':60,'wind_speed_10m':2,'precipitation':0},'current_units':{'temperature_2m':'°C','precipitation':'mm'}})
    monkeypatch.setattr(httpx,'AsyncClient',lambda *args,**kwargs:RealClient(transport=httpx.MockTransport(transport)))
    result=await s.registry.execute('weather.get_current',{'farm_id':str(s.farm)})
    assert len(requests)==1 and requests[0].url.params['latitude']=='10'
    source=next(source for source in result.provenance['data_sources'] if source['source_type']=='weather')
    assert source['scope']['request']['longitude']==106
    assert source['data_time']=='2026-12-09T08:00'
    assert source['fields'][0]['unit']=='°C'
    assert json.loads(result.content[0]['text'])['temperature']==0


def test_declared_method_reference_is_not_a_retrieved_citation():
    active,token=begin('analyze',{},None,None)
    try:
        result=finish(active,MCPToolResult.json_result({'input_provenance':[{'parameter':'Kc','value':0.3,'unit':'-','source':'FAO-56 Table 12 (code declaration)','source_type':'default'}],
            'model_version':'pyfao56 actual-test-version','assumptions':['Chưa hiệu chuẩn.']}))
    finally:capture.reset(token)
    assert result.provenance['references'][0]['verification']=='declared'
    assert 'url' not in result.provenance['references'][0] or result.provenance['references'][0]['url'] is None
    assert result.provenance['data_sources'][0]['state']=='default'


def test_legacy_result_text_is_not_changed_by_provenance():
    result=MCPToolResult.json_result({'value':0,'unit':'mm'});before=list(result.content)
    active,token=begin('new.plugin',{},None,None)
    try:finish(active,result)
    finally:capture.reset(token)
    assert result.content==before and result.provenance['schema_version']==1


def test_weather_receipt_records_actual_request_units_zero_and_declared_contract():
    from app.citations.provenance import weather_receipt
    from urllib.parse import urlsplit, parse_qs
    active,token=begin('weather.get_current',{},None,None)
    try:
        weather_receipt('Open-Meteo','https://api.open-meteo.com/v1/forecast',
            {'latitude':10.7,'longitude':106.6,'wind_speed_unit':'ms','timezone':'Asia/Ho_Chi_Minh'},
            {'current':{'time':'2026-12-09T09:00','precipitation':0,'wind_speed_10m':0},
             'current_units':{'precipitation':'mm','wind_speed_10m':'m/s'}})
        result=finish(active,MCPToolResult.json_result({'source':'Open-Meteo','temperature':0}))
    finally:capture.reset(token)
    sources=[s for s in result.provenance['data_sources'] if s['source_type']=='weather']
    assert len(sources)==1
    source=sources[0]
    assert parse_qs(urlsplit(source['url']).query)['wind_speed_unit']==['ms']
    assert source['data_time']=='2026-12-09T09:00'
    assert source['fields']==[{'parameter':'precipitation','unit':'mm','value':0},
                              {'parameter':'wind_speed_10m','unit':'m/s','value':0}]
    assert result.provenance['references'][0]['verification']=='declared'


@pytest.mark.asyncio
async def test_weather_cache_keeps_zero_units_and_warns_stale_without_inventing_observation_time(monkeypatch):
    from unittest.mock import AsyncMock
    from datetime import datetime,timezone,timedelta
    from app.mcp.tools.weather_tool import _fetch_weather_cache_for_farm
    row={'data':{'current':{'temperature_c':0,'rain_mm':0}},'source':'open-meteo',
         'fetched_at':datetime.now(timezone.utc)-timedelta(hours=1),'farm_name':'SIMULATED',
         'location':'SIMULATED','latitude':0,'longitude':0}
    connection=NS(fetchrow=AsyncMock(return_value=row),close=AsyncMock())
    monkeypatch.setattr('asyncpg.connect',AsyncMock(return_value=connection))
    farm=str(uuid4());active,token=begin('weather.get_current',{'farm_id':farm},None,None)
    try:
        await _fetch_weather_cache_for_farm(farm)
        result=finish(active,MCPToolResult.json_result({'source':'open-meteo','temperature':0}))
    finally:capture.reset(token)
    source,=result.provenance['data_sources']
    assert source['source_type']=='weather_cache' and 'data_time' not in source
    assert source['scope']['latitude']==0
    assert source['fields']==[{'parameter':'temperature_c','value':0,'unit':'°C'},
                              {'parameter':'rain_mm','value':0,'unit':'mm'}]
    assert any('Cache thời tiết đã cũ' in w for w in result.provenance['warnings'])


@pytest.mark.asyncio
async def test_scope_mismatch_is_quarantined_before_synthesis(registered):
    s=registered
    async def wrong(**kwargs):return MCPToolResult.json_result({'farm_id':str(uuid4()),'value':'FOREIGN PRIVATE RESULT'})
    s.registry.register('test.wrong_scope','Test scope mismatch',wrong)
    result=await s.registry.execute('test.wrong_scope',{'farm_id':str(s.farm)})
    assert result.isError and result.provenance['status']=='error'
    assert 'FOREIGN PRIVATE' not in json.dumps(result.model_dump())
    assert result.provenance['data_sources']==[]


@pytest.mark.asyncio
async def test_projection_failure_cannot_reexecute_or_hide_write_result(registered,monkeypatch):
    s=registered;calls=[]
    async def write_once():calls.append(1);return MCPToolResult.json_result({'status':'success','saved':True})
    s.registry.register('test.write','Test isolated write',write_once)
    monkeypatch.setattr('app.citations.provenance.finish',lambda *args:(_ for _ in ()).throw(TypeError('fixture malformed metadata')))
    result=await s.registry.execute('test.write',{})
    assert calls==[1] and not result.isError and json.loads(result.content[0]['text'])['saved'] is True
    assert result.provenance['missing']


@pytest.mark.asyncio
async def test_open_source_preserves_version_and_existing_trace_json(registered):
    from app.api.v1.knowledge import get_document_content
    from app.models.chat_history import ChatSession,ChatMessage
    from app.repositories.chat_history_repository import ChatHistoryRepository
    from app.services.chat_interaction_history import persist_assistant
    from fastapi import HTTPException
    s=registered;identifier=uuid4();path=s.root/'versioned.md';path.write_text('SOURCE VERSION 1')
    async with s.engine.begin() as conn:
        await conn.run_sync(lambda c:ChatSession.__table__.create(c,checkfirst=True))
        await conn.run_sync(lambda c:ChatMessage.__table__.create(c,checkfirst=True))
    async with s.sessions() as db:
        doc=KnowledgeDocument(id=identifier,title='SIMULATED version source',source_type='PDF',file_path=str(path),version='v1',content_hash='fixture-v1-hash',approval_status='APPROVED',publication_status='PUBLISHED',uploaded_by_user_id=s.expert)
        db.add(doc);await db.commit()
        reader=NS(id=uuid4(),role='FARMER')
        content=await get_document_content(identifier,db,reader,expected_version='v1')
        assert content['content']=='SOURCE VERSION 1'
        doc.version='v2';await db.commit()
        with pytest.raises(HTTPException) as changed:await get_document_content(identifier,db,reader,expected_version='v1')
        assert changed.value.status_code==409
        result=await s.registry.execute('farm.get',{'farm_id':str(s.farm)})
        trace=[{'phase':'execution','request_id':s.ctx.request_id,'tool':'farm.get','provenance':result.provenance}]
        saved=await persist_assistant(ChatHistoryRepository(db),s.ctx.conversation_id,str(s.admin),'Kết quả farm',trace,{'request_id':s.ctx.request_id},0)
        await db.commit();await db.refresh(saved)
        assert saved.trace_data==trace
