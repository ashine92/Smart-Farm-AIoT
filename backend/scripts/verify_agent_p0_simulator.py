"""Real local Qwen + real hybrid shortlist/registry, isolated farm inputs.

No production DB or hardware: all handlers are fixtures except report generation,
GPS/control approval policy. Network allowlist permits ONLY configured Ollama.
"""
import asyncio
from contextlib import ExitStack, asynccontextmanager
from datetime import datetime, timezone
import json, os
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from urllib.parse import urlparse
from uuid import uuid4
import httpx
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
from app.agents.qwen_loop import QwenTurn, compact
from app.agents.intent_router import is_conversational_greeting
from app.agents.unified_router import FarmDeviceInventory, FarmInventoryRecord, DeviceInventoryRecord
from app.core.config import get_settings
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.tool_registry import tool_registry as registry
from app.mcp.core.types import MCPToolResult
from app.mcp.tools import register_all_tools
from app.services.pump_control_mapping import control_bindings
from app.services.report_service import ReportData

CASES = [
 ('irrigation','Phân tích nhu cầu tưới trang trại hôm nay.','irrigation.analyze_need'),
 ('profile','Cho tôi thông tin trang trại dứa, gồm diện tích, địa chỉ và tọa độ GPS.','farm.get'),
 ('gps','Cập nhật GPS trang trại thành vĩ độ 10.8231, kinh độ 106.6297, lý do ‘Kiểm thử GPS’.','farm_location_update'),
 ('sensors','Cho tôi nhiệt độ, độ ẩm không khí, độ ẩm đất, pH và EC mới nhất tại trang trại đang chọn.','database.query_sensors'),
 ('offline','Liệt kê các thiết bị đang OFFLINE trong trang trại hiện tại.','database.get_devices'),
 ('history','Cho tôi lịch sử bật tắt của bơm trong 7 ngày qua.','pump.get_history'),
 ('alarms','Trang trại hiện có những cảnh báo nghiêm trọng nào?','database.get_alarms'),
 ('pdf','Xuất báo cáo một tháng lịch gần nhất dưới dạng PDF.','report.generate'),
 ('greeting','Chào bạn, bạn có thể giúp gì cho tôi?',None),
 ('english','How deep should I dig the furrow to put fertilizer when basal dressing before planting?','knowledge.search'),
]

async def main():
    settings=get_settings(); register_all_tools()
    kernel=Kernel(); service=OllamaChatCompletion(ai_model_id=settings.ollama_model,host=settings.ollama_host,service_id='ollama');kernel.add_service(service)
    agent=NS(settings=settings,kernel=kernel,_stop_events={})
    farm_id,device_id,user_id=uuid4(),uuid4(),uuid4()
    farm=NS(id=farm_id,name='Trang trại dứa simulator',area_m2=1000,location='Fixture',latitude=10.8,longitude=106.6)
    device=NS(id=device_id,farm_id=farm_id,name='Bơm simulator',device_type='sensor_node',metadata_={
        'thingsboard_id':str(uuid4()),'pump_channels':[{'id':'pump','label':'Bơm','keys':['pump']}],
        'pump_control':{'rpc_method':'set_coil','coil_name':'relay_2','channel_id':'pump','supports_timed_control':True}})
    inv=FarmDeviceInventory([FarmInventoryRecord(farm_id,farm.name)], [DeviceInventoryRecord(device_id,farm_id,device.name,'sensor_node',device.metadata_['thingsboard_id'],pump_channels=({'id':'pump','label':'Bơm','keys':['pump']},),control_channels=tuple(control_bindings(device)))])
    root=Path('reports/agent-p0');root.mkdir(parents=True,exist_ok=True)
    report={'scope':__doc__,'model':settings.ollama_model,'hardware_rpc_sent':0,'scenarios':[]}
    original_send=httpx.AsyncClient.send;host=urlparse(settings.ollama_host).hostname
    async def guarded(client,request,*a,**kw):
        if request.url.host!=host:raise AssertionError('SIMULATOR_NETWORK_GUARD: '+request.url.host)
        return await original_send(client,request,*a,**kw)
    class DB:
        async def execute(self,query):
            kind=query.column_descriptions[0]['entity'].__name__
            return NS(scalars=lambda:NS(first=lambda:farm if kind=='Farm' else device if kind=='Device' else None,all=lambda:[]))
    @asynccontextmanager
    async def db():yield DB()
    async def get_report_data(self,db,farm,report_type,from_date,to_date,**kw):
        return ReportData('Báo cáo môi trường — SIMULATOR','R01',farm.name,farm.location,from_date,to_date,
            [('Nguồn','Fixture kiểm thử; không phải dữ liệu trang trại thật')],['Chỉ số','Giá trị'],[['Số đo','Không có dữ liệu trong kỳ']])
    calls=[]
    async def fixture(name,**args):
        calls.append({'tool':name,'arguments':compact(args)})
        now=datetime.now(timezone.utc).isoformat()
        if name=='farm.get':data={'id':str(farm_id),'name':farm.name,'area_m2':1000,'location':'Fixture','latitude':10.8,'longitude':106.6}
        elif name=='farm.list':data={'items':[{'id':str(farm_id),'name':farm.name}],'total':1,'has_more':False}
        elif name=='database.query_sensors':data=[{'farm_id':str(farm_id),'device_id':str(device_id),'station_name':'SIMULATOR','temperature':27,'humidity':65,'soil_moisture':25,'ph':6.2,'ec':1.1,'recorded_at':now,'provenance':{'source':'SIMULATOR','is_simulated':True}}]
        elif name=='database.get_devices':data=[{'id':str(device_id),'name':device.name,'farm_id':str(farm_id),'status':'offline','status_source':'database_fixture'}]
        elif name=='database.get_alarms':data=[]
        elif name=='pump.get_history':data={**args,'status':'NO_HISTORY','events':[],'returned_count':0,'complete':True,'source':'SIMULATOR','message':'Fixture không có lịch sử; không suy diễn chuyển trạng thái.'}
        elif name=='irrigation.analyze_need':data={'status':'INSUFFICIENT_DATA','farm_id':str(farm_id),'recommendation':{'decision_status':'INSUFFICIENT_DATA','urgency_level':'NONE'},'warnings':['SIMULATOR: không đủ thời tiết/telemetry để khuyến nghị.'],'data_mode':'SIMULATED'}
        elif name=='knowledge.search':data={'status':'success','has_sufficient_evidence':True,'documents':[{'id':'fixture-guide','source':'SIMULATOR_GUIDE','content':'Before planting pineapple, basal fertilizer is placed in a furrow. The supplied fixture does not state the furrow depth. Ask for the crop and an approved cultivation source before giving a depth.'}]}
        else:return MCPToolResult.error('SIMULATOR_UNIMPLEMENTED_CAPABILITY: '+name)
        return MCPToolResult.json_result(data)
    chosen=set(filter(None,os.getenv('P0_CASES','').split(',')))
    with ExitStack() as stack:
        stack.enter_context(patch.object(httpx.AsyncClient,'send',guarded))
        stack.enter_context(patch('app.core.database.get_session_context',db))
        stack.enter_context(patch.dict(os.environ,{'SKIP_DB_LOGGING':'1','REPORTS_DIR':str(root/'exports')}))
        stack.enter_context(patch.object(registry,'get_catalog_snapshot',AsyncMock(return_value=NS(get_usable_tools=lambda:registry.list_tools()))))
        for tool in registry.list_tools():
            if tool.name in {'report.generate','farm_location_update','device.control'}:continue
            async def handler(_name=tool.name,**args):return await fixture(_name,**args)
            stack.enter_context(patch.dict(registry._handlers,{tool.name:handler}))
        for case,query,expected in CASES:
            if chosen and case not in chosen:continue
            calls.clear();print('START '+case,flush=True)
            ctx=ToolExecutionContext(user_id=user_id,user_role='ADMIN',permissions={t.required_permission for t in registry.list_tools() if t.required_permission},allowed_farm_ids={farm_id},active_farm_id=farm_id,conversation_id=str(uuid4()),request_id=str(uuid4()),sandbox_fixture_id='p0-simulator')
            token=current_tool_context.set(ctx)
            try:
                execution=NS(identity=NS(request_id=ctx.request_id,conversation_id=ctx.conversation_id,user_id=user_id),farm_context=NS(inventory=inv))
                turn=QwenTurn(agent,service,execution,query,asyncio.Event())
                text=await turn.run()
                names=[e.get('tool') for e in turn.state.trace if e.get('phase')=='validation' and e.get('status')=='accepted']
                record={'case':case,'query':query,'expected':expected,'passed':(expected in names if expected else not names) and (turn.state.reason=='ANSWER' or bool(turn.interaction)),
                        'response':text,'stop_reason':turn.state.reason,'calls':list(calls),'trace':turn.state.trace,
                        'evidence':turn.state.observations,'interaction':turn.interaction,'request_id':ctx.request_id,
                        'duration_ms':turn.turn_duration_ms}
                report['scenarios'].append(record)
                (root/os.getenv('P0_REPORT','real-qwen.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
                print('DONE '+case+' '+str(record['passed'])+' '+turn.state.reason,flush=True)
            finally:current_tool_context.reset(token)
    print('REPORT reports/agent-p0/real-qwen.json',flush=True)

if __name__=='__main__':asyncio.run(main())
