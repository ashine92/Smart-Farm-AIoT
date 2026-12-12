"""Test-only ASGI transport for current workspace code, with real auth/DB/tools.

No production restart, provider switch, role override, or mocked response. Only
the chat stream endpoint and read-only source tools are accepted by this harness.
Authorization is received privately on stdin; stdout contains SSE bytes only.
"""
import asyncio,json,sys,os,copy
wire=sys.stdout.buffer
sys.stdout=sys.stderr

async def main():
    request=json.loads(sys.stdin.buffer.read())
    from app.main import app
    from app.api.v1 import chat
    from app.mcp.tools import register_all_tools
    provider=os.environ.get('VERIFY_PROVIDER','ollama')
    if provider=='azure':
        from app.core.evaluation_budget import BudgetLedger
        if not chat.agent.settings.evaluation_budget_enabled:raise RuntimeError('ACCOUNTED_AZURE_REQUIRED')
        if BudgetLedger(chat.agent.settings.ragas_ledger_path).snapshot()['total_usd_including_reserved']>=9.9:
            raise RuntimeError('TARGET_BUDGET_RESERVE_REQUIRED')
        # Private worker process only. The running API server/provider is never
        # switched, restarted or configured by this verification transport.
        isolated=copy.copy(chat.agent);isolated.active_provider='azure'
        isolated._stop_events={};isolated._request_stop_events={}
        isolated.kernel.get_service(service_id='azure')
        chat.agent=isolated
    elif chat.agent.active_provider!='ollama':raise RuntimeError('LOCAL_QWEN_REQUIRED')
    register_all_tools()
    body=request['body']
    selected=body.get('selected_tools')
    allowed={'farm.get','database.get_devices'} if provider=='azure' else {'knowledge.search','web.search'}
    if not selected or set(selected)-allowed:
        raise RuntimeError('READ_ONLY_SOURCE_TOOL_SELECTION_REQUIRED')
    raw=json.dumps(body,ensure_ascii=True).encode('ascii')
    sent=False
    async def receive():
        nonlocal sent
        if not sent:
            sent=True
            return {'type':'http.request','body':raw,'more_body':False}
        await asyncio.Future()
    async def send(message):
        if message['type']=='http.response.start':
            if message['status']!=200:
                wire.write(('data: '+json.dumps({'error':'HTTP_'+str(message['status'])})+'\n\n').encode());wire.flush()
        elif message['type']=='http.response.body':
            wire.write(message.get('body',b''));wire.flush()
    scope={'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'POST',
        'scheme':'http','path':'/api/v1/chat/stream','raw_path':b'/api/v1/chat/stream','query_string':b'',
        'headers':[(b'content-type',b'application/json'),(b'authorization',request['authorization'].encode())],
        'client':('127.0.0.1',0),'server':('127.0.0.1',3003),'root_path':''}
    await app(scope,receive,send)

if __name__=='__main__':asyncio.run(main())
