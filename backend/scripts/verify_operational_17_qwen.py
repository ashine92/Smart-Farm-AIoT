"""Actual Qwen decisions + registry contracts, isolated read fixtures/artifacts.

No production DB, SMTP, webhook, RPC or external HTTP other than Ollama.
"""
import asyncio,json,os,tempfile
from contextlib import ExitStack,asynccontextmanager
from pathlib import Path
from time import monotonic
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock,patch
from urllib.parse import urlparse
from uuid import uuid4
import httpx
from semantic_kernel import Kernel
from semantic_kernel.connectors.ai.ollama import OllamaChatCompletion
from app.agents.qwen_loop import QwenTurn,compact
from app.agents.unified_router import FarmDeviceInventory,FarmInventoryRecord
from app.core.config import get_settings
from app.mcp.core.context import ToolExecutionContext,current_tool_context
from app.mcp.core.tool_registry import ToolRegistry,tool_registry
from app.mcp.core.types import MCPToolResult
from app.mcp.tools import register_all_tools
from app.mcp.tools.vietgap_tool import vietgap_create_draft
from app.mcp.tools.filesystem_tool import generate_report

async def main():
    settings=get_settings();kernel=Kernel();service=OllamaChatCompletion(ai_model_id='qwen2.5:1.5b',host=settings.ollama_host,service_id='ollama');kernel.add_service(service)
    agent=NS(settings=settings,kernel=kernel,_stop_events={});register_all_tools();registry=ToolRegistry()
    names=['farm.list','user.list','user.get','document.find','document.get','knowledge.search','database.query_sensors','database.get_alarms','weather.get_current','report.generate','vietgap.create_draft','notification.list','notification.mark_read','notification.send']
    for name in names:registry._tools[name]=tool_registry.get_tool(name).model_copy(deep=True)
    registry.get_catalog_snapshot=AsyncMock(return_value=NS(get_usable_tools=lambda:registry.list_tools()))
    farm_id=uuid4();doc_id=uuid4();user_id=uuid4();farmer_id=uuid4();calls=[];packets=[]
    async def fixture(name,**args):
        calls.append({'tool':name,'arguments':compact(args)})
        if name=='farm.list':data={'items':[{'id':str(farm_id),'name':'Fixture farm'}],'total':1,'has_more':False}
        elif name=='user.list':
            rows=[{'id':str(user_id),'username':'admin','role':'ADMIN','is_active':True},{'id':str(farmer_id),'username':'field-worker','role':'FARMER','is_active':True}]
            rows=[r for r in rows if (not args.get('search') or args['search'].casefold() in r['username'].casefold()) and (not args.get('role_filter') or r['role']==args['role_filter']) and (args.get('is_active') is None or r['is_active'] is args['is_active'])]
            data={'users':rows[:args.get('limit',20)],'total':len(rows),'applied_filters':{'role':args.get('role_filter'),'is_active':args.get('is_active'),'search':args.get('search')}}
        elif name=='user.get':
            if args.get('username')!='admin' or args.get('target_user_id',str(user_id))!=str(user_id):return MCPToolResult.error('USER_NOT_FOUND')
            data={'id':str(user_id),'username':'admin','role':'ADMIN','is_active':True}
        elif name=='document.find' or name=='document.get' and not args.get('document_id'):
            data={'documents':[{'id':str(doc_id),'title':'Sổ tay VietGAP'}],'entity_type':'document','returned_count':1}
        elif name=='document.get':
            if args['document_id']!=str(doc_id):raise AssertionError('invented document id')
            data={'id':str(doc_id),'title':'Sổ tay VietGAP','read_scope':'ordered_chunks','chunks':[{'chunk_index':i,'text':'Fixture nội dung đoạn '+str(i),'content_complete':True} for i in range(min(args.get('limit',5),10))],'offset':args.get('offset',0),'has_more':False}
        elif name=='database.query_sensors':data=[{'farm_id':str(farm_id),'temperature':27,'soil_moisture':0,'recorded_at':'2026-12-08T10:00:00Z'}]
        elif name=='database.get_alarms':data=[]
        elif name=='weather.get_current':data={'temperature':30,'farm_id':str(farm_id),'source':'SIMULATOR'}
        elif name=='notification.list':data={'notifications':[],'unread_only':args.get('unread_only',False),'farm_id':str(farm_id)}
        elif name=='notification.mark_read':data={'status':'clarification_required','message':'Cần chọn thông báo thật; danh sách fixture rỗng.'}
        elif name=='vietgap.create_draft':return await vietgap_create_draft(**args)
        elif name=='report.generate':return await generate_report(**args)
        else:raise AssertionError('No external executor: '+name)
        return MCPToolResult.json_result(data)
    for name in names:
        async def handler(_name=name,**args):return await fixture(_name,**args)
        registry._handlers[name]=handler
    @asynccontextmanager
    async def database():yield NS(execute=AsyncMock(return_value=NS(scalars=lambda:NS(first=lambda:None,all=lambda:[]),scalar_one_or_none=lambda:None)))
    original_send=httpx.AsyncClient.send;host=urlparse(settings.ollama_host).hostname
    async def guarded(client,request,*a,**kw):
        if request.url.host!=host:raise AssertionError('ISOLATED_NETWORK_GUARD')
        return await original_send(client,request,*a,**kw)
    async def stream(**kw):
        packets.append(json.loads(kw['chat_history'].messages[-1].content))
        print('MODEL_REQUEST '+name+' '+str(len(packets)),flush=True)
        try:
            async for part in service.get_streaming_chat_message_contents(**kw):yield part
        except Exception as error:
            record.setdefault('provider_errors',[]).append({'type':type(error).__name__,'detail':str(error)[:300]})
            raise
    proxy=NS(get_streaming_chat_message_contents=stream)
    cases=[
        ('user_list','Liệt kê tối đa 10 tài khoản đang hoạt động có vai trò farmer.',['user.list','user.get','farm.list'],'ANSWER'),
        ('user_detail','Cho tôi thông tin tài khoản admin.',['user.get','user.list','farm.list'],'ANSWER'),
        ('document','Đọc tài liệu Sổ tay VietGAP, lấy tối đa 10 đoạn đầu và tóm tắt nội dung chính.',['document.find','document.get','knowledge.search'],'ANSWER'),
        ('report','Tạo báo cáo Markdown tên “TEST — Tổng hợp nông trại”, gồm dữ liệu cảm biến mới nhất và cảnh báo hiện có.',['database.query_sensors','database.get_alarms','report.generate'],'ANSWER'),
        ('draft','Tạo bản nháp ghi nhận C3 cho trang trại.',['vietgap.create_draft','farm.list'],'CLARIFY'),
        ('email','Gửi email tới .Nguyen Anh với tiêu đề “TEST cảnh báo”, nội dung “Đây là thông báo kiểm thử”.',['notification.send','notification.list'],'CLARIFY'),
        ('notification','Hiển thị tối đa 10 thông báo chưa đọc của tôi tại trang trại hiện tại.',['notification.list'],'ANSWER'),
    ]
    report={'scope':__doc__,'hardware_rpc_sent':0,'real_emails_sent':0,'scenarios':[]};path=Path(os.getenv('OPERATIONAL_REPORT','reports/operational_17_real_qwen.json'))
    chosen=os.getenv('OPERATIONAL_CASES','').split(',')
    with tempfile.TemporaryDirectory() as tmp,ExitStack() as stack:
        for p in [patch('app.agents.qwen_loop.tool_registry',registry),patch('app.core.database.get_session_context',database),patch.object(httpx.AsyncClient,'send',guarded),patch.dict(os.environ,{'SKIP_DB_LOGGING':'1','REPORTS_DIR':tmp})]:stack.enter_context(p)
        for name,query,selected,expected in cases:
            if chosen!=[''] and name not in chosen:continue
            calls.clear();packets.clear();ctx=ToolExecutionContext(user_id=user_id,user_role='ADMIN',permissions={t.required_permission for t in registry.list_tools() if t.required_permission},active_farm_id=farm_id,allowed_farm_ids={farm_id},request_id=str(uuid4()),conversation_id=str(uuid4()))
            token=current_tool_context.set(ctx);start=monotonic();record={'case':name,'query':query,'request_id':ctx.request_id};print('START '+name,flush=True)
            try:
                turn=QwenTurn(agent,proxy,NS(identity=NS(request_id=ctx.request_id),farm_context=NS(inventory=FarmDeviceInventory([FarmInventoryRecord(farm_id,'Fixture farm')],[]))),query,asyncio.Event(),selected_tools=selected)
                answer=await turn.run();order=[c['tool'] for c in calls]
                passed=turn.state.reason==expected
                if name=='user_list':passed &= order==['user.list'] and turn.state.model_calls==1 and not calls[0]['arguments'].get('search') and 'field-worker' in answer
                if name=='user_detail':passed &= 'user.get' in order
                if name=='document':passed &= any(c['tool']=='document.get' and c['arguments'].get('include_chunks') is True and c['arguments'].get('limit')==10 for c in calls)
                if name=='report':passed &= all(t in order for t in selected) and '/reports/download/' in answer
                record.update(passed=bool(passed),stop_reason=turn.state.reason,model_calls=turn.state.model_calls,execution_count=turn.state.tool_attempts,calls=list(calls),answer=answer,model_inputs=packets.copy(),trace=turn.state.trace,total_ms=round((monotonic()-start)*1000,3))
            except Exception as error:record.update(passed=False,error_type=type(error).__name__,error=str(error)[:200])
            finally:current_tool_context.reset(token);report['scenarios'].append(record);path.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
            print(json.dumps({k:record.get(k) for k in ('case','passed','stop_reason','model_calls','execution_count','total_ms')},ensure_ascii=False),flush=True)

if __name__=='__main__':asyncio.run(main())
