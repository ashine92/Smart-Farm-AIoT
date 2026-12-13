"""Real Qwen + registry metadata/retrieval, read-only simulator executors.

Only Ollama HTTP is allowed. This does not verify live DB, TinyML, RAG or hardware.
"""
import asyncio
from contextlib import asynccontextmanager, ExitStack
import json
import os
from pathlib import Path
from time import monotonic
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock, patch
from urllib.parse import urlparse
from uuid import uuid4
import httpx
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
from app.agents.qwen_loop import QwenTurn, compact
from app.agents.ollama_timing import timed_ollama_client
from app.agents.unified_router import FarmInventoryRecord,FarmDeviceInventory
from app.core.config import get_settings
from app.mcp.core.context import ToolExecutionContext,current_tool_context
from app.mcp.core.tool_registry import ToolRegistry,tool_registry
from app.mcp.core.types import MCPToolResult
from app.mcp.tools import register_all_tools


async def main():
    settings=get_settings().model_copy();kernel=Kernel()
    service=OllamaChatCompletion(ai_model_id='qwen2.5:1.5b',host=settings.ollama_host,service_id='ollama',
                                 client=timed_ollama_client(settings.ollama_host))
    kernel.add_service(service)
    agent=NS(settings=settings,kernel=kernel,_stop_events={})
    farm_id=uuid4();farm={'id':str(farm_id),'name':'Vườn simulator','area_m2':1000,'latitude':10.82,'longitude':106.63}
    inventory=FarmDeviceInventory([FarmInventoryRecord(farm_id,farm['name'])],[])
    register_all_tools();registry=ToolRegistry()
    names=['farm.list','farm.get','classify_pineapple_disease','knowledge.search','weather.get_current','irrigation.analyze_need']
    for name in names:registry._tools[name]=tool_registry.get_tool(name).model_copy(deep=True)
    registry.get_catalog_snapshot=AsyncMock(return_value=NS(get_usable_tools=lambda:registry.list_tools()))
    calls=[];packets=[];blocks=[];current_image=None
    async def farms(limit=20,**kw):
        calls.append({'tool':'farm.list','arguments':{'limit':limit}})
        return MCPToolResult.json_result({'items':[farm],'total':1,'has_more':False,'offset':0,'limit':limit})
    async def detail(**kw):
        calls.append({'tool':'farm.get','arguments':kw});return MCPToolResult.json_result(farm)
    async def vision(**kw):
        assert kw.get('image_url')==current_image
        calls.append({'tool':'classify_pineapple_disease','arguments':{k:v for k,v in kw.items() if k!='image_url'}})
        return MCPToolResult.json_result({'predicted_class':'Fusarium','confidence':0.81,'is_uncertain':False,
            'scores':{'Fusarium':0.81,'Healthy':0.19},'source':'SIMULATED_CLASSIFIER'})
    async def knowledge(**kw):
        calls.append({'tool':'knowledge.search','arguments':kw})
        if 'Fusarium' not in kw.get('query',''):
            return MCPToolResult.json_result({'status':'no_results','has_sufficient_evidence':False,'documents':[]})
        return MCPToolResult.json_result({'documents':[{'id':'fixture-doc-fusarium','document_id':'fixture-doc-fusarium',
            'title':'Fixture Fusarium checks','source':'simulator://fusarium-checks',
            'content':'Fusarium: kiểm tra mẫu mô bằng xét nghiệm xác nhận. Đây là tài liệu mô phỏng, không phải khuyến nghị từ kho thật.'}],
            'has_sufficient_evidence':True,'source':'SIMULATED_RAG'})
    async def unavailable(**kw):
        calls.append({'tool':'weather.get_current','arguments':kw})
        return MCPToolResult.error('SERVICE_UNAVAILABLE: Dịch vụ thời tiết fixture đang lỗi.')
    async def irrigation(**kw):
        assert kw['farm_id'] == str(farm_id)
        calls.append({'tool':'irrigation.analyze_need','arguments':kw})
        fixture = Path(__file__).resolve().parents[1] / 'tests/fixtures/irrigation_analysis.json'
        data = json.loads(fixture.read_text(encoding='utf-8'))
        return MCPToolResult.json_result({**data,'farm_id':str(farm_id),'farm_name':farm['name']})
    registry._handlers.update({'farm.list':farms,'farm.get':detail,'classify_pineapple_disease':vision,
                               'knowledge.search':knowledge,'weather.get_current':unavailable,'irrigation.analyze_need':irrigation})
    @asynccontextmanager
    async def db():
        async def execute(statement):
            entity = statement.column_descriptions[0].get('entity')
            matched = getattr(entity, '__name__', None) == 'Farm' and farm_id in statement.compile().params.values()
            row = NS(**{**farm, 'id':farm_id}) if matched else None
            return NS(scalars=lambda:NS(first=lambda:row))
        yield NS(execute=execute)
    original_send=httpx.AsyncClient.send;host=urlparse(settings.ollama_host).hostname
    async def guarded_send(client,request,*args,**kwargs):
        if request.url.host!=host:
            blocks.append({'host':request.url.host,'path':request.url.path});raise RuntimeError('SIMULATOR_NETWORK_GUARD')
        return await original_send(client,request,*args,**kwargs)
    def capture(history):
        packets.append(json.loads(history.messages[-1].content))
    async def stream(**kw):
        capture(kw['chat_history'])
        async for part in service.get_streaming_chat_message_contents(**kw):yield part
    async def complete(**kw):
        capture(kw['chat_history']);return await service.get_chat_message_content(**kw)
    proxy=NS(get_streaming_chat_message_contents=stream,get_chat_message_content=complete)
    scenarios=[
        ('irrigation','Hôm nay trang trại có cần tưới không?',['irrigation.analyze_need','knowledge.search','weather.get_current'],False),
        ('knowledge','Tra cứu hướng kiểm tra Fusarium trong tài liệu đã duyệt.',['knowledge.search','irrigation.analyze_need','weather.get_current'],False),
        ('single','Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.',['farm.list'],False),
        ('dependent','Phân loại bệnh trong ảnh hiện tại; tra cứu hướng kiểm tra có nguồn đúng nhãn ảnh.',['classify_pineapple_disease','knowledge.search'],True),
        ('accumulated','Phân loại bệnh trong ảnh hiện tại; tra cứu hướng kiểm tra theo nhãn ảnh; cho biết thông tin trang trại hiện tại.',['classify_pineapple_disease','knowledge.search','farm.get'],True),
        ('service_error','Cho biết thời tiết hiện tại của trang trại.',['weather.get_current'],False),
    ]
    chosen=os.getenv('ACCUMULATED_SCENARIOS','').split(',')
    report={'scope':'REAL Qwen2.5:1.5b/registry metadata/hybrid retrieval; SIMULATED read handlers/DB/image/RAG; no control tools',
            'hardware_rpc_sent':0,'blocked_network':blocks,'scenarios':[]}
    path=Path(os.getenv('ACCUMULATED_REPORT','reports/accumulated_qwen_real.json'))
    with ExitStack() as stack:
        for p in [patch('app.agents.qwen_loop.tool_registry',registry),patch('app.core.database.get_session_context',db),
                  patch('app.mcp.core.operational_policy.get_session_context',db),
                  patch.object(httpx.AsyncClient,'send',guarded_send),patch.dict(os.environ,{'SKIP_DB_LOGGING':'1'})]:stack.enter_context(p)
        for case,query,selected,image in scenarios:
            if chosen!=[''] and case not in chosen:continue
            calls.clear();packets.clear();current_image='data:image/png;base64,fixture-'+case if image else None
            ctx=ToolExecutionContext(user_id=uuid4(),user_role='ADMIN',permissions={'farm.view','kb.view','device.view','telemetry.view','irrigation.view'},
                active_farm_id=farm_id,allowed_farm_ids={farm_id},request_id=str(uuid4()),conversation_id=str(uuid4()))
            token=current_tool_context.set(ctx);start=monotonic()
            turn=QwenTurn(agent,proxy,NS(identity=NS(request_id=ctx.request_id),farm_context=NS(inventory=inventory)),
                          query,asyncio.Event(),selected_tools=selected,image_data=current_image)
            print('START '+case,flush=True)
            record={'case':case,'query':query,'request_id':ctx.request_id}
            try:
                record['answer']=await turn.run()
                order=[c['tool'] for c in calls]
                if case=='single':passed=order==['farm.list'] and turn.state.reason=='ANSWER' and turn.state.model_calls==1
                elif case in ('irrigation','knowledge'):passed=order==selected[:1] and turn.state.reason=='ANSWER'
                elif case=='dependent':passed=order==['classify_pineapple_disease','knowledge.search'] and turn.state.reason=='ANSWER'
                elif case=='accumulated':passed=set(order)==set(selected) and len(order)==3 and turn.state.reason=='ANSWER' and any(len(p['observations'])>=2 for p in packets)
                else:passed='weather.get_current' in order and turn.state.reason!='ANSWER'
                record.update(passed=passed,stop_reason=turn.state.reason,model_calls=turn.state.model_calls,
                    executions=list(calls),model_inputs=compact(list(packets)),trace=turn.state.trace,
                    total_ms=round((monotonic()-start)*1000,3),full_evidence_ids=list(turn.evidence_store))
            except Exception as error:record.update(passed=False,error_type=type(error).__name__,error=str(error)[:120])
            finally:
                current_tool_context.reset(token);report['scenarios'].append(record)
                path.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
            print(json.dumps({k:record.get(k) for k in ['case','passed','stop_reason','model_calls','total_ms']},ensure_ascii=False),flush=True)


if __name__=='__main__':asyncio.run(main())
