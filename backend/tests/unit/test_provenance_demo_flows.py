"""Export reproducible UI cases from real registry/handlers; all transports isolated."""
import json,os
from datetime import datetime,timedelta
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
from zoneinfo import ZoneInfo
import httpx,pytest
from app.mcp.core.types import MCPToolResult
from app.agents.operational_results import render_operation
from app.agents.structured_results import render_public_fields
from app.models.knowledge import KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from test_tool_provenance import registered
from test_four_core_flows import sandbox

@pytest.mark.asyncio
async def test_all_tool_families_produce_runtime_ui_receipts(registered,monkeypatch):
    s=registered;requests=[];RealClient=httpx.AsyncClient
    from app.models.device import Device
    async with s.sessions() as db:
        device=await db.get(Device,s.device)
        device.metadata_={**device.metadata_,'pump_channels':[{'id':'pump','label':'Bơm SIMULATED','keys':['pump']}]}
        await db.commit()
    today=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    times=[str(today+timedelta(days=i)) for i in range(-7,4)]
    weather={'current':{'time':str(today)+'T08:00','temperature_2m':29,'relative_humidity_2m':70,'wind_speed_10m':2,'precipitation':0},
        'current_units':{'temperature_2m':'°C','precipitation':'mm'},'daily_units':{'temperature_2m_max':'°C','precipitation_sum':'mm'},
        'daily':{'time':times,**{key:[value]*len(times) for key,value in {
            'temperature_2m_max':32,'temperature_2m_min':24,'relative_humidity_2m_mean':70,'relative_humidity_2m_max':90,'relative_humidity_2m_min':50,
            'wind_speed_10m_mean':2,'precipitation_sum':0,'precipitation_probability_max':0,'shortwave_radiation_sum':18,'et0_fao_evapotranspiration':4}.items()}}}
    def transport(request):
        requests.append({'method':request.method,'host':request.url.host,'path':request.url.path,'params':dict(request.url.params)})
        assert request.method=='GET','No RPC/POST transport is allowed'
        if request.url.host=='api.open-meteo.com':return httpx.Response(200,json=weather)
        if 'timeseries' in request.url.path:
            end=int(request.url.params.get('endTs',s.now.timestamp()*1000));return httpx.Response(200,json={'pump':[{'ts':end-1000,'value':False},{'ts':end,'value':0}]})
        raise AssertionError('Unexpected external transport '+str(request.url))
    monkeypatch.setattr(httpx,'AsyncClient',lambda *args,**kwargs:RealClient(transport=httpx.MockTransport(transport)))
    from app.mcp.tools import weather_tool
    monkeypatch.setattr(weather_tool,'_fetch_weather_cache_for_farm',AsyncMock(return_value=None))
    monkeypatch.setattr(weather_tool,'_fetch_farm_coordinates',AsyncMock(return_value=(10,106,'SIMULATED MD2','fixture')))
    monkeypatch.setattr('app.services.pump_history.get_tb_token',AsyncMock(return_value='SIMULATED-not-a-token'))
    from app.services.edge_impulse_client import EdgeImpulseInferenceClient
    inference=AsyncMock(return_value=NS(predicted_class='Fusarium',confidence=.723456,scores={'Fusarium':.723456,'Healthy':.276544},is_uncertain=False,uncertainty_reason=None,warnings=[],timing={},model_info={'engine':'SIMULATED inference transport','model_version':'fixture-v1','labels':['Fusarium','Healthy']}))
    monkeypatch.setattr(EdgeImpulseInferenceClient,'classify_image',inference)
    from app.mcp.tools import web_search
    monkeypatch.setattr(web_search,'_search_provider',lambda *args:[{'title':'SIMULATED search snippet','href':'https://example.test/simulated-source','body':'Dữ liệu tìm kiếm mô phỏng, không phải tài liệu chuyên môn được kiểm chứng.'}])
    doc=uuid4();chunk=uuid4();path=s.root/'approved-ui.md'
    path.write_text('# SIMULATED\n## Quản lý nước tưới\nKiểm tra độ ẩm tại ruộng trước khi quyết định tưới.\n\n| Chỉ tiêu | Giá trị |\n|---|---|\n| MD2 | 20 |',encoding='utf-8')
    async with s.sessions() as db:
        db.add(KnowledgeDocument(id=doc,title='SIMULATED hướng dẫn MD2',file_path=str(path),source_type='PDF',embedding_status='completed',approval_status='APPROVED',publication_status='PUBLISHED',version='SIMULATED-v1',chunk_count=1,uploaded_by_user_id=s.expert))
        db.add(KnowledgeChunk(id=chunk,document_id=doc,chunk_index=0,qdrant_point_id=str(uuid4()),text_preview='Kiểm tra độ ẩm tại ruộng trước khi quyết định tưới.',metadata_={'text':'Kiểm tra độ ẩm tại ruộng trước khi quyết định tưới.','page':3}));await db.commit()
    from app.mcp.tools import toc_tool,table_tool
    monkeypatch.setattr(toc_tool,'_load_document_toc',lambda identifier:toc_tool._extract_toc_from_markdown_file(path,identifier))
    monkeypatch.setattr(table_tool,'_load_document_tables',lambda identifier:table_tool._extract_tables_from_markdown_file(path,identifier))
    from app.rag.pipeline import RAGPipeline
    from app.rag.models import RAGContext
    pipeline=RAGPipeline.__new__(RAGPipeline);pipeline.retriever=NS(retrieve=AsyncMock(return_value=RAGContext(query='độ ẩm tưới')))
    monkeypatch.setattr('app.mcp.tools.rag_tool.get_rag_pipeline',lambda:pipeline)
    monkeypatch.setenv('REPORTS_DIR',str(s.root/'reports'))
    s.registry.register('fixture.plugin','SIMULATED plugin without provenance',lambda:None)
    async def plugin():return MCPToolResult.json_result({'status':'success','value':'SIMULATED opaque plugin payload'})
    s.registry._handlers['fixture.plugin']=plugin
    cases=[('database','farm.get',{'farm_id':str(s.farm)}),('users','user.list',{'limit':10,'is_active':True}),
        ('notifications','notification.list',{'farm_id':str(s.farm),'unread_only':True,'limit':10}),
        ('devices','database.get_devices',{'farm_id':str(s.farm)}),
        ('pump_history','pump.get_history',{'farm_id':str(s.farm),'device_id':str(s.device),'days':7}),
        ('weather','weather.get_current',{'farm_id':str(s.farm)}),
        ('irrigation','irrigation.analyze_need',{'farm_id':str(s.farm),'date':str(today)}),
        ('document','document.get',{'document_id':str(doc),'include_chunks':True,'limit':10}),
        ('toc','toc.query',{'doc_id':str(doc),'query':'Quản lý nước'}),
        ('table','table.query',{'query':'MD2','doc_ids':[str(doc)]}),
        ('knowledge','knowledge.search',{'query':'độ ẩm tưới','doc_ids':[str(doc)]}),
        ('vision','classify_pineapple_disease',{'farm_id':str(s.farm),'image_data':'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVQIHWP4z8DwHwAFgAI/ScLbtAAAAABJRU5ErkJggg=='}),
        ('vietgap','vietgap.get_form',{'farm_id':str(s.farm),'form_code':'C3'}),
        ('web','web.search',{'query':'SIMULATED irrigation source','max_results':3}),
        ('plugin','fixture.plugin',{})]
    fixtures=[]
    for family,name,args in cases:
        s.ctx.request_id=str(uuid4())
        result=await s.registry.execute(name,args)
        assert result.provenance and result.provenance['tool']==name
        assert not result.isError,(name,result.content)
        payload=json.loads(result.content[0]['text'])
        body=render_operation(name,result,args=args) or render_public_fields(name,payload)
        fixtures.append({'family':family,'tool':name,'request_id':s.ctx.request_id,'provenance':result.provenance,'content':'**SIMULATED · Kiểm thử handler và UI**\n\n'+body})
        if family=='database':s.ctx._report_source_execution_ids=[result.provenance['execution_id']]
    # Report inherits only explicitly selected same-turn sources, not old turns.
    s.ctx.request_id=str(uuid4());farm=await s.registry.execute('farm.get',{'farm_id':str(s.farm)})
    s.ctx._report_source_execution_ids=[farm.provenance['execution_id']]
    report=await s.registry.execute('report.generate',{'title':'SIMULATED provenance report','content_markdown':'Dữ liệu từ fixture, không phải báo cáo sản xuất.'})
    assert not report.isError
    fixtures.append({'family':'report','tool':'report.generate','request_id':s.ctx.request_id,'provenance':report.provenance,'content':'**SIMULATED** · Artifact đã tạo trong thư mục test riêng.'})
    s.ctx.request_id=str(uuid4())
    pending=await s.registry.execute('device.control',{'farm_id':str(s.farm),'device_id':str(s.device),'action':'on'})
    assert json.loads(pending.content[0]['text'])['status']=='pending_confirmation'
    fixtures.append({'family':'control','tool':'device.control','request_id':s.ctx.request_id,'provenance':pending.provenance,'content':'**SIMULATED** · Đang chờ xác nhận; chưa gửi RPC.'})
    assert all(req['method']=='GET' for req in requests)
    assert len([item for item in fixtures if item['provenance']['references']])>=4
    assert all('SIMULATED-not-a-token' not in json.dumps(item) for item in fixtures)
    if os.getenv('EXPORT_PROVENANCE_UI')=='1':
        target=Path('/app/reports/tool-provenance');target.mkdir(parents=True,exist_ok=True)
        (target/'ui-fixtures.json').write_text(json.dumps({'data_mode':'SIMULATED','cases':fixtures,'transport_requests':requests,'rpc_requests':0,'email_requests':0,'model_inference':'mock'},ensure_ascii=False,indent=2),encoding='utf-8')
