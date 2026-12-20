import json
from contextlib import asynccontextmanager
from datetime import date,timedelta
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4
import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine,async_sessionmaker
from app.agents.knowledge_fallback import parse_tool_result
from app.models.farm import Farm
from app.models.device import Device
from app.models.base import Base
from test_qwen_loop import env

@pytest.mark.asyncio
async def test_device_profile_api_roundtrip_on_off_preserves_json(tmp_path):
    from fastapi import FastAPI
    from app.api.v1.device import router
    from app.core.dependencies import get_db,get_current_user
    from app.models.enums import UserRole
    engine=create_async_engine('sqlite+aiosqlite:///'+str(tmp_path/'device.db'))
    async with engine.begin() as conn:await conn.run_sync(lambda c:Base.metadata.create_all(c,tables=[Farm.__table__,Device.__table__]))
    sessions=async_sessionmaker(engine,expire_on_commit=False);farm_id,device_id=uuid4(),uuid4()
    async with sessions() as db:
        db.add(Farm(id=farm_id,name='Fixture',location='Simulator'))
        db.add(Device(id=device_id,farm_id=farm_id,name='Station',device_type='sensor_node',metadata_={'custom':{'keep':0},'thingsboard_id':str(uuid4()),'is_active':True}))
        await db.commit()
    app=FastAPI();app.include_router(router)
    async def database():
        async with sessions() as db:yield db
    app.dependency_overrides[get_db]=database
    app.dependency_overrides[get_current_user]=lambda:NS(id=uuid4(),role=UserRole.ADMIN,is_active=True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as client:
        for profile in ({'profile':'stm32_pump_boolean_v1'},None):
            saved=await client.put('/devices/'+str(device_id),json={'metadata':{'pump_control':profile},'is_active':False})
            assert saved.status_code==200,saved.text
            loaded=await client.get('/devices/'+str(device_id))
            assert loaded.status_code==200,loaded.text
            meta=loaded.json()['data']['metadata']
            assert meta['custom']=={'keep':0} and meta['is_active'] is False
            assert (meta['pump_control'] or {}).get('profile')==('stm32_pump_boolean_v1' if profile else None)
            if profile:assert meta['pump_control']['supports_timed_control'] is False
    await engine.dispose()

@pytest.mark.asyncio
async def test_document_catalog_read_order_scope_and_no_fake_uuid(env,tmp_path,monkeypatch):
    from app.models.knowledge import KnowledgeDocument,KnowledgeProject
    from app.models.knowledge_chunk import KnowledgeChunk
    from app.models.user import User
    from app.mcp.tools.document_tool import find_documents,get_document
    engine=create_async_engine('sqlite+aiosqlite:///'+str(tmp_path/'docs.db'))
    async with engine.begin() as conn:await conn.run_sync(lambda c:Base.metadata.create_all(c,tables=[Farm.__table__,User.__table__,KnowledgeProject.__table__,KnowledgeDocument.__table__,KnowledgeChunk.__table__]))
    sessions=async_sessionmaker(engine,expire_on_commit=False);doc_id=uuid4();hidden=uuid4()
    async with sessions() as db:
        db.add(KnowledgeDocument(id=doc_id,title='Sổ tay VietGAP',source_type='PDF',file_path='fixture',approval_status='APPROVED',publication_status='PUBLISHED',chunk_count=12))
        db.add(KnowledgeDocument(id=hidden,title='Sổ tay VietGAP draft',source_type='PDF',file_path='fixture',approval_status='DRAFT',publication_status='DRAFT'))
        for i in reversed(range(12)):db.add(KnowledgeChunk(document_id=doc_id,chunk_index=i,qdrant_point_id=str(uuid4()),text_preview='Preview',metadata_={'text':f'Full ordered text {i}','page':i+1}))
        await db.commit()
    @asynccontextmanager
    async def database():
        async with sessions() as db:yield db
    monkeypatch.setattr('app.mcp.tools.document_tool.get_session_context',database)
    env.ctx.permissions.add('kb.view')
    found=parse_tool_result(await find_documents('Sổ tay VietGAP'))[1]
    assert [d['id'] for d in found['documents']]==[str(doc_id)]
    result=parse_tool_result(await get_document(str(doc_id),include_chunks=True,limit=10,offset=0))[1]
    assert [c['chunk_index'] for c in result['chunks']]==list(range(10))
    assert result['has_more'] and result['read_scope']=='ordered_chunks'
    assert all(c['content_complete'] for c in result['chunks'])
    assert (await get_document(str(hidden))).isError
    assert (await get_document('e1')).isError
    await engine.dispose()

@pytest.mark.asyncio
async def test_rag_publisher_scope_is_enforced_and_original_table_is_unchanged(env,monkeypatch):
    from app.mcp.tools.rag_tool import search_knowledge
    from app.agents.structured_results import render_structured
    chosen,other=str(uuid4()),str(uuid4())
    def doc(identifier,publisher):return NS(id=identifier,title='Quy trình '+publisher,publisher=publisher,author_or_organization=None,metadata_={},publication_date=None,original_file_path=None,file_path=None,document_number=None,version=None,source_url=None,trust_tier=None)
    docs=[doc(chosen,'UBND tỉnh Lâm Đồng'),doc(other,'Đơn vị khác')]
    @asynccontextmanager
    async def database():yield NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:docs))))
    monkeypatch.setattr('app.core.database.get_session_context',database)
    content='| Giống | Chiều cao chồi (cm) |\n| Queen | 20–30 |'
    pipeline=NS(search=AsyncMock(return_value={'status':'success','has_sufficient_evidence':True,'documents':[{'id':chosen,'chunk_id':'one','content':content},{'id':other,'chunk_id':'two','content':'OTHER TABLE'}],'evidence':[{'document_id':chosen,'text':content},{'document_id':other,'text':'OTHER TABLE'}]}))
    monkeypatch.setattr('app.mcp.tools.rag_tool.get_rag_pipeline',lambda:pipeline)
    env.ctx._original_request='Tìm chiều cao chồi trong tài liệu của UBND tỉnh Lâm Đồng.'
    result=await search_knowledge('chiều cao chồi')
    assert pipeline.search.call_args.kwargs['doc_ids']==[chosen]
    data=parse_tool_result(result)[1];text=render_structured('knowledge.search',data)
    assert 'Queen' in text and 'MD2' not in text and 'OTHER TABLE' not in text

@pytest.mark.asyncio
async def test_open_meteo_request_units_coordinates_and_missing_data(monkeypatch):
    from app.services.weather.open_meteo import OpenMeteoProvider
    original=httpx.AsyncClient;requests=[];missing=False
    def respond(request):
        requests.append(dict(request.url.params));lat=float(request.url.params['latitude'])
        daily={'time':['2026-12-08'],'temperature_2m_max':[None if missing else lat+20],
            'temperature_2m_min':[20],'wind_speed_10m_mean':[0],'precipitation_sum':[0],
            'relative_humidity_2m_mean':[70],'shortwave_radiation_sum':[18]}
        return httpx.Response(200,json={'daily':daily,'current':{}})
    monkeypatch.setattr(httpx,'AsyncClient',lambda **kw:original(transport=httpx.MockTransport(respond),**kw))
    provider=OpenMeteoProvider()
    a=await provider.get_weather_dataset(10,106);b=await provider.get_weather_dataset(11,107)
    assert requests[0]['wind_speed_unit']=='ms' and requests[0]['timezone']=='Asia/Ho_Chi_Minh'
    assert requests[0]['longitude']!=requests[1]['longitude'] and a.daily_records[0].tmax_c!=b.daily_records[0].tmax_c
    assert a.daily_records[0].rain_mm==0 and a.daily_records[0].wind_speed_10m_ms==0
    missing=True
    with pytest.raises(ValueError,match='WEATHER_DATA_INCOMPLETE'):await provider.get_weather_dataset(10,106)

def test_fao56_available_water_equation_independent_reference():
    # FAO-56 Eq 82: 1000 * (.32-.12) * .8 = 160 mm; not copied from app defaults.
    from app.services.irrigation import get_default_md2_parameters,WeatherInputDataset,DailyWeatherRecord,FAO56IrrigationService
    crop,soil=get_default_md2_parameters();soil.thetaFC.value=.32;soil.thetaWP.value=.12;soil.theta0.value=.30
    crop.Zrini.value=.8;crop.Zrmax.value=.8
    start=date(2026,12,1)
    weather=WeatherInputDataset(latitude=10,records=[DailyWeatherRecord(date=start+timedelta(days=i),tmax_c=30,tmin_c=20,rhmean_pct=70,solar_radiation_mj_m2=18,wind_speed_m_s=2,rain_mm=0) for i in range(5)])
    output=FAO56IrrigationService().calculate(weather,crop,soil)
    assert all(r.taw_mm.value==pytest.approx(160) for r in output.daily_results)
    assert all(0<=r.ks.value<=1 and 0<=r.dr_mm.value<=160 for r in output.daily_results)
    soil.thetaWP.value=.22
    changed=FAO56IrrigationService().calculate(weather,crop,soil)
    assert changed.latest_result.taw_mm.value==pytest.approx(80)
    assert changed.latest_result.raw_mm.value!=output.latest_result.raw_mm.value

@pytest.mark.asyncio
async def test_c4_empty_is_unknown_not_certified(monkeypatch):
    from app.services.vietgap_service import VietGAPFormService as Service
    for code in ('c1','c2','c3','c4'):monkeypatch.setattr(Service,'get_'+code,AsyncMock(return_value=NS(rows=[],total_records=0)))
    db=NS(execute=AsyncMock(return_value=NS(scalar_one_or_none=lambda:NS(name='Fixture'))))
    result=await Service.check_completeness(db,uuid4())
    assert result.forms[-1].status=='NEEDS_APPLICABILITY'
    assert result.forms[-1].completeness_score is None and result.overall_compliance is None

@pytest.mark.asyncio
async def test_empty_c3_does_not_invent_area_variety_or_planting_date():
    from app.services.vietgap_service import VietGAPFormService as Service
    from app.agents.structured_results import render_structured
    db=NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(all=lambda:[]))))
    projection=await Service.get_c3(db,uuid4())
    assert projection.header_info.area_m2 is None and projection.header_info.area_ha is None
    assert projection.header_info.product_name_variety is None and projection.header_info.planting_date is None
    text=render_structured('vietgap.get_form',{**projection.model_dump(),'form_code':'C3'})
    assert 'Biểu mẫu trống' in text and 'Dứa MD2' not in text and '10000' not in text
    assert Service.export_pdf('C3',projection).startswith(b'%PDF')
    assert Service.export_excel('C3',projection).startswith(b'PK')

def test_irrigation_quantity_independent_mm_to_volume_duration_reference():
    from app.services.irrigation.fao56_service import FAO56DailyResult,FAO56CalculationOutput,ValueWithProvenance
    from app.services.irrigation import IrrigationDecisionService,IrrigationSystemParameters,DataSourceType,SensorObservationInput
    def value(n,unit='mm'):return ValueWithProvenance(n,unit,DataSourceType.COMPUTED)
    daily=FAO56DailyResult(date=date(2026,12,8),year=2026,doy=342,et0_mm_day=value(5),etc_mm_day=value(4),eta_mm_day=value(4),taw_mm=value(40),raw_mm=value(10),dr_mm=value(20),depletion_fraction=value(.5,'-'),ks=value(.8,'-'),rain_mm=value(0),irrigation_mm=value(0),deep_percolation_mm=value(0),root_depth_m=value(.3,'m'))
    output=FAO56CalculationOutput(status='SUCCESS',crop_name='Pineapple',cultivar='MD2',parameter_calibration_status='CALIBRATED',daily_results=[daily],latest_result=daily)
    system=IrrigationSystemParameters(irrigated_area_m2=1000,flow_rate_m3_per_hour=5);system.efficiency.value=.8
    recommendation=IrrigationDecisionService().evaluate(output,system)
    quantity=recommendation.irrigation_quantity
    # 20 mm / .8 = 25 mm; 25 litres/m² * 1000 m² = 25,000 litres;
    # 25 m³ / 5 m³/hour = 5 hours, independently from implementation constants.
    assert quantity.net_depth_mm==20 and quantity.gross_depth_mm==25
    assert quantity.volume_m3==25 and quantity.volume_liters==25000 and quantity.duration_minutes==300
    system.irrigated_area_m2=None
    missing=IrrigationDecisionService().evaluate(output,system).irrigation_quantity
    assert missing.volume_m3 is None and missing.duration_minutes is None
    # D4 (2026-12-19): branch decision logic kept. A sensor reading never overrides the
    # FAO-56 depletion itself; how UNIT_UNVERIFIED readings feed conflict detection is
    # left to the branch's decision_service and not asserted here.
    sensor=SensorObservationInput(soil_moisture_vwc_pct=0,sensor_status='UNIT_UNVERIFIED')
    uncalibrated=IrrigationDecisionService().evaluate(output,system,sensor=sensor)
    assert uncalibrated.root_zone_depletion_mm==20

@pytest.mark.asyncio
async def test_user_filters_and_exact_lookup_use_database_not_username_guess(env,tmp_path,monkeypatch):
    from app.models.user import User
    from app.models.enums import UserRole
    from app.mcp.tools.user_tool import list_users,get_user
    from app.agents.structured_results import render_structured
    engine=create_async_engine('sqlite+aiosqlite:///'+str(tmp_path/'accounts.db'))
    async with engine.begin() as conn:
        await conn.run_sync(lambda c:Base.metadata.create_all(c,tables=[Farm.__table__,User.__table__]))
    sessions=async_sessionmaker(engine,expire_on_commit=False)
    identities={name:uuid4() for name in ('admin','not_named_farmer','farmer','inactive')}
    async with sessions() as db:
        for name,role,active in [('admin',UserRole.ADMIN,True),('not_named_farmer',UserRole.FARMER,True),('farmer',UserRole.ADMIN,True),('inactive',UserRole.FARMER,False)]:
            db.add(User(id=identities[name],username=name,email=name+'@example.test',full_name=name,hashed_password='never-render-this-hash',role=role,is_active=active))
        await db.commit()
    @asynccontextmanager
    async def database():
        async with sessions() as db:yield db
    monkeypatch.setattr('app.mcp.tools.user_tool.get_session_context',database)
    env.ctx.permissions.add('user.manage')
    try:
        listed=parse_tool_result(await list_users(role_filter='FARMER',is_active=True,limit=10))[1]
        assert [row['username'] for row in listed['users']]==['not_named_farmer']
        assert listed['total']==1 and listed['applied_filters']['role']=='FARMER'
        detail=parse_tool_result(await get_user(username='admin'))[1]
        assert detail['id']==str(identities['admin']) and detail['role']=='ADMIN'
        assert (await get_user(target_user_id=str(identities['farmer']),username='admin')).isError
        text=render_structured('user.get',detail)
        assert 'never-render-this-hash' not in text and 'admin@example.test' not in text
        assert env.ctx.user_role=='ADMIN'
    finally:
        await engine.dispose()
