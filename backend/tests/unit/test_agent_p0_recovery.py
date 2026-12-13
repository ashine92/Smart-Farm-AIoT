"""Terminal recovery, stable references, field coverage and preview safety."""
import asyncio
from datetime import datetime
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest
from app.agents.action_contract import current_action_contract
from app.agents.intent_router import is_conversational_greeting
from app.agents.qwen_loop import normalize_canonical_call
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.services.chat_report_artifacts import previous_calendar_month, persist_pdf, load_owned_report
from test_qwen_loop import env, proposal


def test_scope_defaults_and_alias_have_identical_fingerprint(env):
    env.registry.register('scope.read','Read scope',AsyncMock(),ToolInputSchema(properties={'farm_id':{'type':'string'},'limit':{'type':'integer','default':10}}),aliases=['scope.alias'])
    tool=env.registry.get_tool('scope.read')
    a=normalize_canonical_call(tool,{},env.ctx)
    b=normalize_canonical_call(tool,{'farm_id':str(env.farm).upper(),'limit':10.0},env.ctx)
    assert a==b
    assert normalize_canonical_call('scope.alias',{'farm_id':str(env.farm),'limit':10},env.ctx)[0]=='scope.read'


@pytest.mark.asyncio
async def test_first_duplicate_terminal_then_finalization_has_no_tools(env):
    turn=env.turn([proposal('check.a')]*2+[
        {'evidence_ids':['e1'],'missing_parts':['r2']}])
    text=await turn.run()
    assert len(env.calls)==1 and turn.state.decisions==2
    assert turn.state.reason=='ANSWER_PARTIAL' and turn.state.invalid==0
    assert turn.state.trace[-1]['acquisition_stop']=='DUPLICATE_CALL'
    assert turn.state.consecutive_duplicates==1 and 'check.a' in text
    packet=json.loads(env.service.get_chat_message_content.call_args.kwargs['chat_history'].messages[-1].content)
    assert 'tools' not in packet and packet['observations'][0]['id']=='e1'
    assert any(x.get('status')=='reconciled' and x['phase']=='finalization' for x in turn.state.trace)


@pytest.mark.asyncio
async def test_failed_fingerprint_stops_without_repair(env):
    handler=AsyncMock(return_value=MCPToolResult.error('FORBIDDEN_SCOPE'))
    env.registry._handlers['check.a']=handler
    turn=env.turn([proposal('check.a')]*5)
    await turn.run()
    assert turn.state.reason=='ANSWER_PARTIAL' and turn.state.decisions==2
    handler.assert_awaited_once()
    assert turn.repair_tool is None


@pytest.mark.asyncio
async def test_final_model_timeout_keeps_both_evidence_and_deadline(env):
    turn=env.turn([],query='Kiểm tra A; Kiểm tra B; Kiểm tra C')
    turn.observe('check.a',{},MCPToolResult.json_result({'value':17,'unit':'mm'}))
    turn.observe('check.b',{},MCPToolResult.json_result({'value':34,'unit':'mm'}))
    turn.state.reason='TIMEOUT';turn.state.remaining=.03
    async def slow(**kw): await asyncio.sleep(1)
    env.service.get_chat_message_content.side_effect=slow
    await turn.finalize_evidence()
    text=turn.response()
    assert '17' in text and '34' in text and turn.state.remaining==0
    assert len(turn.evidence_store)==2 and not env.calls


@pytest.mark.asyncio
async def test_tool_timeout_closes_running_card(env):
    env.agent.settings.qwen_tool_timeout=.01
    async def slow():await asyncio.sleep(1)
    env.registry._handlers['check.a']=slow
    turn=env.turn([proposal('check.a')],query='Kiểm tra A')
    await turn.run()
    events=[]
    while not turn.events.empty(): events.append(turn.events.get_nowait())
    tools=[e for e in events if e.get('_event_kind')=='tool_event']
    assert tools[-1]['status']=='error' and tools[0]['tool_call_id']==tools[-1]['tool_call_id']
    assert not any(e['status']=='success' for e in tools)


@pytest.mark.asyncio
async def test_resumed_execution_cannot_spend_finalization_reserve(env):
    from app.agents.qwen_loop import execute_pending_call
    turn=env.turn([])
    turn.state.remaining=turn._finalization_reserve
    called=[]
    async def work():called.append(True)
    pending=NS(qwen_turn=turn,session_id=env.ctx.conversation_id,action_id='fixture-only',
               tool_name='check.a',arguments={})
    result=await execute_pending_call(pending,work())
    assert result.isError and not called
    assert turn._finalization_reserve==30 and turn.state.remaining>29


@pytest.mark.asyncio
async def test_farm_profile_one_result_covers_all_fields(env):
    env.registry.register('farm.get','Hồ sơ trang trại',AsyncMock(return_value=MCPToolResult.json_result({
        'id':str(env.farm),'name':'Vườn A','area_m2':1000,'location':'Fixture','latitude':0,'longitude':106})),
        ToolInputSchema(properties={'farm_id':{'type':'string'}}),operation_kind='farm_profile')
    turn=env.turn([proposal('farm.get')],query='Cho tôi thông tin trang trại dứa, gồm diện tích, địa chỉ và tọa độ GPS.')
    turn.observe('farm.get',{'farm_id':str(env.farm)},await env.registry._handlers['farm.get'](),tool=env.registry.get_tool('farm.get'))
    assert turn.goal_status()['all_parts_satisfied']


def test_sensor_five_fields_accumulate_without_weather(env):
    env.registry.register('sensor.read','Số đo',AsyncMock(),operation_kind='sensor_read')
    turn=env.turn([],query='Cho tôi nhiệt độ, độ ẩm không khí, độ ẩm đất, pH và EC mới nhất tại trang trại đang chọn.')
    tool=env.registry.get_tool('sensor.read');args={'farm_id':str(env.farm)}
    turn.observe(tool.name,args,MCPToolResult.json_result([{'temperature':27,'humidity':70,'soil_moisture':21,'ph':6.1}]),tool=tool)
    assert not turn.goal_status()['all_parts_satisfied']
    turn.observe(tool.name,{**args,'sensor_type':'ec'},MCPToolResult.json_result([{'ec':1.2}]),tool=tool)
    assert turn.goal_status()['all_parts_satisfied']
    assert set(turn.evidence_store)=={'e1','e2'}


@pytest.mark.parametrize('query,allowed,blocked',[
    ('Cập nhật GPS trang trại thành vĩ độ 10.8231, kinh độ 106.6297.', 'farm_location_update','weather_forecast'),
    ('Cho tôi thông tin trang trại dứa, gồm diện tích, địa chỉ và tọa độ GPS.','farm_profile','irrigation_analysis'),
    ('How deep should I dig the furrow to put fertilizer when basal dressing before planting?',None,'pump_control'),
    ('Trang trại hiện có những cảnh báo nghiêm trọng nào?','alarm_read','email_send'),
    ('Liệt kê các thiết bị đang OFFLINE trong trang trại hiện tại.','device_inventory','history_read')])
def test_capability_contract_rejects_wrong_operation(query,allowed,blocked):
    contract=current_action_contract([query])
    assert contract.accepts(allowed) and not contract.accepts(blocked)


def test_greeting_with_capabilities_is_not_business_evidence():
    assert is_conversational_greeting('Chào bạn, bạn có thể giúp gì cho tôi?')
    assert not is_conversational_greeting('Chào bạn, cho tôi nhiệt độ trang trại mới nhất.')


@pytest.mark.asyncio
async def test_actual_qwen_greeting_never_loads_catalog_or_calls_model(env):
    turn=env.turn([],query='Chào bạn, bạn có thể giúp gì cho tôi?')
    text=await turn.run()
    assert 'Xin chào' in text and turn.state.reason=='ANSWER'
    assert not env.calls and turn.state.model_calls==0
    env.registry.get_catalog_snapshot.assert_not_awaited()


def test_calendar_month_and_owned_pdf_roundtrip(env,tmp_path,monkeypatch):
    monkeypatch.setenv('REPORTS_DIR',str(tmp_path))
    window=previous_calendar_month(datetime(2026,1,15,tzinfo=ZoneInfo('Asia/Ho_Chi_Minh')))
    assert window['from_date']=='2025-12-01T00:00:00+07:00'
    assert window['to_date']=='2025-12-31T23:59:59.999999+07:00'
    from app.services.report_service import ReportData,ReportService
    data=ReportData('Báo cáo kiểm thử','R01','Vườn simulator','Fixture',
        datetime.fromisoformat(window['from_date']),datetime.fromisoformat(window['to_date']),[],['Chỉ số','Giá trị'],[['Số đo','Không có dữ liệu']])
    pdf=ReportService().render_pdf(data)
    name,size=persist_pdf('Báo cáo kiểm thử',pdf,env.ctx,window)
    path,meta=load_owned_report(name,env.ctx.user_id)
    assert path.read_bytes().startswith(b'%PDF') and size>1000
    assert persist_pdf('Báo cáo kiểm thử',pdf,env.ctx,window)==(name,size)
    with pytest.raises(PermissionError):load_owned_report(name,'another-user')
    assert meta['farm_id']==str(env.farm)


@pytest.mark.asyncio
async def test_pdf_real_aggregation_has_no_synthetic_measurements(env,tmp_path,monkeypatch):
    from contextlib import asynccontextmanager
    from app.mcp.tools.filesystem_tool import generate_report
    from app.agents.knowledge_fallback import parse_tool_result
    from pathlib import Path
    import fitz
    farm=NS(id=env.farm,name='Vườn simulator',location='Fixture',crop_type=None)
    @asynccontextmanager
    async def db():
        yield NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(first=lambda:farm,all=lambda:[]))))
    monkeypatch.setattr('app.core.database.get_session_context',db)
    output=Path(__file__).resolve().parents[2]/'reports/agent-p0/pdf-verified'
    monkeypatch.setenv('REPORTS_DIR',str(output))
    env.ctx.permissions.update({'farm.view','telemetry.view','alarm.view'})
    window=previous_calendar_month(datetime(2026,12,11,tzinfo=ZoneInfo('Asia/Ho_Chi_Minh')))
    result=await generate_report('Kiểm thử tháng lịch',report_format='pdf',farm_id=str(env.farm),**window)
    data=parse_tool_result(result)[1]
    assert not result.isError and data['format']=='pdf'
    path,manifest=load_owned_report(data['filename'],env.ctx.user_id)
    doc=fitz.open(path);text=' '.join(''.join(page.get_text() for page in doc).split())
    assert '01/11/2026' in text and '30/11/2026' in text
    assert 'Không có số đo trong kỳ' in text
    assert '28.5' not in text and '62.4' not in text and 'Cân bằng nước tối ưu' not in text
    assert manifest['from_date']==window['from_date']
    doc[0].get_pixmap(matrix=fitz.Matrix(1.3,1.3)).save(str(output/'page1.png'))
