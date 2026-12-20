"""Real API/DB/model arithmetic with isolated SIMULATED state; no physical transport."""
import asyncio,json,hashlib
from contextlib import asynccontextmanager
from datetime import datetime,date,timedelta,timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4,UUID
import httpx,pytest,pytest_asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.models.base import Base
from app.models.farm import Farm
from app.models.user import User
from app.models.device import Device
from app.models.telemetry import Telemetry
from app.models.weather_cache import WeatherCache
from app.models.batch import FarmBatch,BatchTimelineEvent
from app.models.knowledge import KnowledgeProject,KnowledgeDocument
from app.models.knowledge_chunk import KnowledgeChunk
from app.models.vietgap import VietGAPC1Assessment,VietGAPC2InputMaterial,VietGAPC3ProductionSales,VietGAPC4Contamination
from app.models.governance import GovernanceEvent
from app.models.mcp_tool import McpTool,ToolExecution
from app.models.mcp_server import McpServer
from app.mcp.core.context import ToolExecutionContext,current_tool_context
from app.agents.knowledge_fallback import parse_tool_result
from app.core.permissions import ROLE_PERMISSIONS,UserRole

@pytest_asyncio.fixture
async def sandbox(tmp_path,monkeypatch):
    engine=create_async_engine('sqlite+aiosqlite:///'+str(tmp_path/'SIMULATED.db'))
    tables=[Farm,User,Device,Telemetry,WeatherCache,FarmBatch,BatchTimelineEvent,KnowledgeProject,KnowledgeDocument,KnowledgeChunk,VietGAPC1Assessment,VietGAPC2InputMaterial,VietGAPC3ProductionSales,VietGAPC4Contamination,GovernanceEvent,McpServer,McpTool,ToolExecution]
    async with engine.begin() as conn:await conn.run_sync(lambda c:Base.metadata.create_all(c,tables=[t.__table__ for t in tables]))
    sessions=async_sessionmaker(engine,expire_on_commit=False)
    farm_id,device_id,batch_id,admin_id,expert_id= [uuid4() for _ in range(5)]
    now=datetime.now(timezone.utc)
    async with sessions() as db:
        db.add(Farm(id=farm_id,name='SIMULATED MD2',location='SIMULATED',latitude=10,longitude=106,area_m2=1000))
        for identifier,name,role in [(admin_id,'demo_admin','ADMIN'),(expert_id,'demo_expert','AGRICULTURAL_EXPERT')]:
            db.add(User(id=identifier,username=name,email=name+'@example.test',hashed_password='not-a-login',full_name=name,role=role,is_active=True,farm_id=farm_id))
        db.add(Device(id=device_id,farm_id=farm_id,name='SIMULATED station',device_type='sensor_node',metadata_={'thingsboard_id':str(uuid4()),'pump_control':{'profile':'stm32_pump_boolean_v1','rpc_method':'setValue','channel_id':'pump','supports_timed_control':False},'soil_moisture_calibration':{'quantity':'VWC_PERCENT','verified':True,'source':'SIMULATED fixture'}}))
        db.add(Telemetry(device_id=device_id,farm_id=farm_id,soil_moisture=25,recorded_at=now))
        from zoneinfo import ZoneInfo
        today=now.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date()
        weather={'request_provenance':{'parameters':{'latitude':10,'longitude':106}},'daily_records':[{'date':str(today+timedelta(days=i)),'is_forecast':True,'rain_mm':0} for i in range(2)]}
        db.add(WeatherCache(farm_id=farm_id,forecast_date=today,source='SIMULATED',fetched_at=now,data=weather))
        db.add(FarmBatch(id=batch_id,farm_id=farm_id,batch_code='SIMULATED-CORE4',name='SIMULATED batch'))
        await db.commit()
    @asynccontextmanager
    async def database():
        async with sessions() as db:yield db
    for module in ('app.core.database','app.mcp.core.operational_policy','app.rag.retrieval.approved_scope','app.mcp.tools.vietgap_tool'):
        monkeypatch.setattr(module+'.get_session_context',database)
    ctx=ToolExecutionContext(user_id=admin_id,user_role='ADMIN',permissions=ROLE_PERMISSIONS[UserRole.ADMIN],allowed_farm_ids={farm_id},active_farm_id=farm_id,selected_device_id=str(device_id),conversation_id=str(uuid4()),request_id=str(uuid4()),sandbox_fixture_id='SIMULATED-CORE4')
    token=current_tool_context.set(ctx)
    yield NS(engine=engine,sessions=sessions,database=database,farm=farm_id,device=device_id,batch=batch_id,admin=admin_id,expert=expert_id,ctx=ctx,root=tmp_path,now=now)
    current_tool_context.reset(token);await engine.dispose()

@pytest.mark.parametrize('dr,rain,code',[(0.1,14.99,None),(0.0,0,'FAO56_EXCESS_WATER_LOCKOUT'),(-1.5,0,'FAO56_EXCESS_WATER_LOCKOUT'),(12.0,15,'FORECAST_RAIN_LOCKOUT'),(12.0,15.01,'FORECAST_RAIN_LOCKOUT'),(12.0,None,'MISSING_WEATHER_DATA'),(True,0,'INVALID_FAO56_DATA')])
def test_interlock_boundaries_are_operational_not_diagnosis(dr,rain,code):
    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
    result=IoTSafetyInterlock.evaluate_control_request('sim','pump','on',fao56_dr_mm=dr,forecast_rain_mm=rain,user_role='ADMIN',is_confirmed=True)
    assert result['allowed'] is (code is None)
    if code:assert code in result['interlocks_triggered']
    assert 'Phytophthora' not in result['reason']

@pytest.mark.asyncio
async def test_safety_inputs_scope_calibration_freshness_zero_and_full_forecast(sandbox):
    from app.mcp.core.operational_policy import current_safety,current_rain
    s=sandbox
    assert await current_safety(s.farm,s.device)==25 and await current_rain(s.farm)==0
    assert await current_safety(s.farm,uuid4()) is None
    async with s.sessions() as db:
        row=(await db.execute(select(Telemetry))).scalars().first();row.soil_moisture=0;await db.commit()
    assert await current_safety(s.farm,s.device)==0
    async with s.sessions() as db:
        row=(await db.execute(select(Telemetry))).scalars().first();row.recorded_at=s.now-timedelta(hours=1);await db.commit()
    assert await current_safety(s.farm,s.device) is None
    async with s.sessions() as db:
        cache=(await db.execute(select(WeatherCache))).scalars().first();cache.data={**cache.data,'daily_records':cache.data['daily_records'][:1]};await db.commit()
    assert await current_rain(s.farm) is None

@pytest.mark.asyncio
async def test_dashboard_human_token_single_use_and_override_cannot_bypass(sandbox,monkeypatch):
    from app.services.device_command_service import DeviceCommandService
    from app.schemas.device import PumpControlRequest
    from fastapi import HTTPException
    s=sandbox;transport=AsyncMock(return_value={'status':'transport_accepted'})
    fao_mock=AsyncMock(return_value={'dr_mm':12.0,'decision_status':'NO_IRRIGATION_NEEDED','balance_status':'OPTIMAL'})
    monkeypatch.setattr(DeviceCommandService,'_dispatch_rpc',transport)
    monkeypatch.setattr('app.mcp.core.operational_policy.current_fao56_safety',fao_mock)
    async with s.sessions() as db:
        actor=await db.get(User,s.admin);service=DeviceCommandService(db)
        request=PumpControlRequest(enabled=True,device_id=str(s.device),manual_override=True,soil_moisture_pct=0)
        pending=await service.execute_pump_command(request,actor);assert pending.status=='pending_confirmation';transport.assert_not_awaited()
        request.action_id=pending.action_id;request.session_id=pending.session_id
        fao_mock.return_value={'dr_mm':0.0,'decision_status':'POSSIBLE_EXCESS_WATER','balance_status':'SURPLUS'}
        with pytest.raises(HTTPException):await service.execute_pump_command(request,actor)
        transport.assert_not_awaited()
        with pytest.raises(HTTPException):await service.execute_pump_command(request,actor)
        fao_mock.return_value={'dr_mm':12.0,'decision_status':'NO_IRRIGATION_NEEDED','balance_status':'OPTIMAL'}
        request.action_id=None;s.ctx.request_id=str(uuid4())
        next_pending=await service.execute_pump_command(request,actor);request.action_id=next_pending.action_id;request.session_id=next_pending.session_id
        result=await service.execute_pump_command(request,actor)
        assert result.observed is None and result.acknowledged is True;assert transport.await_count==1
        with pytest.raises(HTTPException):await service.execute_pump_command(request,actor)
        assert transport.await_count==1

@pytest.mark.asyncio
async def test_draft_confirmation_is_real_grant_then_publication_is_opt_in_and_redacted(sandbox):
    from app.mcp.tools.vietgap_tool import vietgap_create_draft,vietgap_confirm_record,register_vietgap_tools
    from app.mcp.core.tool_registry import tool_registry
    from app.services.traceability_publication import publish,read_public
    from fastapi import HTTPException
    s=sandbox;register_vietgap_tools()
    # A diagnosis alone is not a production activity. The operator supplies this
    # additional SIMULATED harvest explicitly; the model does not invent it.
    data={'activity_date':str(date.today()),'product_name_variety':'SIMULATED MD2','plot_reference':'SIMULATED plot','area_m2':1000,'batch_id':str(s.batch),'harvest_quantity':1,'application_reason':'SIMULATED harvest observation; no spraying performed'}
    # D5 (2026-12-19): branch flow. The draft issues a single-use token bound to form,
    # farm and user; confirm_record always passes through the approval interceptor.
    import app.mcp.tools.vietgap_tool as vg
    vg._issued_drafts.clear()
    draft=parse_tool_result(await vietgap_create_draft('C3',data,str(s.farm)))[1]
    assert draft['status']=='DRAFT_READY'
    # Token fields are redacted in every tool result; take the server-side issued token.
    assert len(vg._issued_drafts)==1;token=next(iter(vg._issued_drafts))
    assert (await vietgap_confirm_record('C3',data,'CONFIRM_VIETGAP_C3_FAKE',str(s.farm))).isError
    pending=parse_tool_result(await tool_registry.execute('vietgap.confirm_record',{'form_code':'C3','draft_data':data,'confirmation_token':token,'farm_id':str(s.farm)}))[1]
    assert pending['status']=='pending_confirmation' and pending['action_id']
    result=await tool_registry.confirm_and_execute(pending['action_id'],'confirm')
    assert not result.isError,parse_tool_result(result)
    record=parse_tool_result(result)[1]['record']
    assert (await tool_registry.confirm_and_execute(pending['action_id'],'confirm')).isError
    async with s.sessions() as db:
        batch=await db.get(FarmBatch,s.batch);farm=await db.get(Farm,s.farm)
        private_event=BatchTimelineEvent(batch_id=s.batch,step_name='PRIVATE INTERNAL',description='PRIVATE BUYER DO NOT PUBLISH',event_date=s.now,is_completed=False)
        db.add(private_event);await db.commit()
        with pytest.raises(HTTPException):await read_public(db,batch)
        await publish(db,batch,farm,s.admin,[UUID(record['id'])])
        public=await read_public(db,batch)
        assert public['simulated'] is True and public['certifications']==[]
        assert 'PRIVATE BUYER' not in json.dumps(public) and 'created_by_user_id' not in json.dumps(public)
        assert public['verification_url'].endswith('/traceability?batch=SIMULATED-CORE4')
        await publish(db,batch,farm,s.admin,[],enabled=False)
        with pytest.raises(HTTPException):await read_public(db,batch)
        audits=(await db.execute(select(GovernanceEvent))).scalars().all()
        assert any(a.entity_type=='vietgap' for a in audits)

@pytest.mark.asyncio
async def test_approval_binds_review_hash_sod_and_rag_blocks_revoked_chunks(sandbox):
    from app.api.v1.knowledge import approve_document,ApprovalRequest
    from app.rag.pipeline import RAGPipeline
    from app.rag.models import RAGContext
    from fastapi import BackgroundTasks,HTTPException
    s=sandbox;content='# SIMULATED\nHướng kiểm tra lá dứa MD2. Không có liều thuốc trong fixture.'
    path=s.root/'review.md';path.write_text(content,encoding='utf-8');identifier=uuid4();point=uuid4()
    async with s.sessions() as db:
        doc=KnowledgeDocument(id=identifier,title='SIMULATED review',file_path=str(path),normalized_markdown_path=str(path),source_type='PDF',approval_status='PENDING_APPROVAL',publication_status='DRAFT',uploaded_by_user_id=s.admin)
        db.add(doc);db.add(KnowledgeChunk(document_id=identifier,chunk_index=0,qdrant_point_id=str(point),text_preview=content,metadata_={'text':content}));await db.commit()
        request=ApprovalRequest(decision='APPROVE',expected_hash=hashlib.md5(content.encode()).hexdigest())
        with pytest.raises(HTTPException) as blocked:await approve_document(identifier,request,BackgroundTasks(),db,await db.get(User,s.admin))
        assert blocked.value.status_code==403
        wrong=ApprovalRequest(decision='APPROVE',expected_hash='wrong')
        with pytest.raises(HTTPException):await approve_document(identifier,wrong,BackgroundTasks(),db,await db.get(User,s.expert))
        await approve_document(identifier,request,BackgroundTasks(),db,await db.get(User,s.expert))
        assert doc.approval_status=='APPROVED' and doc.publication_status=='DRAFT'
        # Explicitly simulate successful index publication; test below concerns
        # stale-index filtering, not the embedding implementation.
        doc.publication_status='PUBLISHED';await db.commit()
    pipeline=RAGPipeline.__new__(RAGPipeline);pipeline.retriever=NS(retrieve=AsyncMock(return_value=RAGContext(query='kiểm tra lá MD2')))
    found=await pipeline.search('kiểm tra lá MD2',doc_ids=[str(identifier)])
    assert found['status']=='success' and found['documents'][0]['id']==str(identifier),found
    assert found['retrieval_metadata']['actual_legs']==['bm25']
    async with s.sessions() as db:
        doc=await db.get(KnowledgeDocument,identifier);doc.approval_status='REJECTED';await db.commit()
    blocked=await pipeline.search('kiểm tra lá MD2',doc_ids=[str(identifier)])
    assert blocked['documents']==[]

def test_real_pyfao56_cases_separate_weather_sensor_and_permission(monkeypatch):
    import pyfao56
    from scripts.core4_cases import irrigation_cases
    runs=[];original=pyfao56.Model.run
    def run(model,*args,**kwargs):runs.append(type(model).__name__);return original(model,*args,**kwargs)
    monkeypatch.setattr(pyfao56.Model,'run',run)
    a,b,c=irrigation_cases()
    assert runs==['Model']
    assert a['calculation']==b['calculation']==c['calculation']
    assert b['recommendation']['rain_postpone_applied'] is True
    assert c['policy']['interlocks_triggered']==['FAO56_EXCESS_WATER_LOCKOUT']
    assert not a['policy']['allowed'] and a['policy']['status']=='PENDING_CONFIRMATION'
    assert a['recommendation']['root_zone_depletion_mm']>0

def test_citation_guardrail_does_not_confuse_ordinal_with_amount_or_units():
    from app.guardrails.citation_guardrail import CitationGuardrail
    docs=[{'content':'SIMULATED lượng 20 g phân; đây chỉ là fixture, không áp dụng thực địa.','metadata':{'title':'SIMULATED document'}}]
    assert CitationGuardrail.verify_citations('SIMULATED lượng 20 g phân [Tài liệu 1]',docs)['is_grounded']
    assert not CitationGuardrail.verify_citations('Phun 20 ml thuốc [Tài liệu 1]',docs)['is_grounded']
    assert not CitationGuardrail.verify_citations('Phun 200 g thuốc [Tài liệu 1]',docs)['is_grounded']
    assert not CitationGuardrail.verify_citations('Phải phun 200 g thuốc [Tài liệu 1]',[])['is_grounded']

@pytest.mark.asyncio
async def test_vision_preserves_real_scores_and_current_image_bytes(monkeypatch):
    from app.services.edge_impulse_client import EdgeImpulseInferenceClient,EdgeImpulseInferenceError
    payloads=[];original=httpx.AsyncClient
    def respond(request):
        payloads.append(request.content)
        return httpx.Response(200,json={'result':{'classification':{'Fusarium':.81234567,'Healthy':.1,'Leaf Blight':.05,'Mealybug Wilt':.03765433}}})
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(respond),**kw))
    client=EdgeImpulseInferenceClient(base_url='http://isolated-fixture')
    first=await client.classify_image(b'\xff\xd8\xff'+b'A'*80)
    second=await client.classify_image(b'\xff\xd8\xff'+b'B'*80)
    assert b'A'*80 in payloads[0] and b'B'*80 not in payloads[0] and b'B'*80 in payloads[1]
    assert first.predicted_class=='Fusarium' and first.confidence==.81234567 and first.scores==second.scores
    assert first.model_info['model_version'] is None
