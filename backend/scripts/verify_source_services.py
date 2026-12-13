"""Read-only live service check with the reported user's real permissions."""
import asyncio,json,time
from pathlib import Path
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.core.permissions import ROLE_PERMISSIONS
from app.models.user import User
from app.models.chat_history import ChatMessage,ChatSession
from app.mcp.core.context import ToolExecutionContext,current_tool_context
from app.mcp.core.catalog import unified_tool_catalog
from app.mcp.core.tool_registry import tool_registry
from app.core.turn_trace import trace_sink

async def main():
    async with get_session_context() as db:
        user=(await db.execute(select(User).join(ChatSession,ChatSession.user_id==User.id)
            .join(ChatMessage,ChatMessage.session_id==ChatSession.id).where(User.is_active.is_(True),
            ChatMessage.content.ilike('%Nắng nóng bao nhiêu%')).order_by(ChatMessage.created_at.desc()).limit(1))).scalars().one()
    ctx=ToolExecutionContext(user_id=user.id,user_role=str(user.role),permissions=set(ROLE_PERMISSIONS[user.role]),
        active_farm_id=user.farm_id,allowed_farm_ids={user.farm_id} if user.farm_id else set())
    ctx._original_request='pH đất trồng dứa'
    from app.mcp.tools import register_all_tools
    register_all_tools();traces=[]
    token=current_tool_context.set(ctx);sink=trace_sink.set(lambda phase,**kw:traces.append({'phase':phase,**kw}))
    report={'scope':'Real registry, real reported user permissions, approved selected documents, no model/device calls','catalog':[]}
    try:
        for _ in range(3):
            started=time.perf_counter()
            snapshot=await unified_tool_catalog.build_snapshot(ctx,registry=tool_registry)
            report['catalog'].append({'ms':round((time.perf_counter()-started)*1000,3),'usable':snapshot.usable_count})
        before=json.loads(Path('reports/question-echo/before.json').read_text(encoding='utf-8'))
        payload=next(t['output_data'] for t in before[0]['trace'] if t.get('phase')=='execution' and t.get('tool')=='knowledge.search')
        doc_ids=list(dict.fromkeys(d['id'] for d in payload.get('documents',[]) if d.get('id')))
        started=time.perf_counter()
        try:
            async with asyncio.timeout(30):
                result=await tool_registry.execute('knowledge.search',{'query':'pH đất trồng dứa','doc_ids':doc_ids},timeout=30)
            report['kb']={'ms':round((time.perf_counter()-started)*1000,3),'result':result.model_dump(mode='json')}
        except TimeoutError:report['kb']={'ms':round((time.perf_counter()-started)*1000,3),'error':'TOOL_TIMEOUT'}
        started=time.perf_counter()
        result=await tool_registry.execute('web.search',{'query':'Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?','official_only':True},timeout=30)
        report['web']={'ms':round((time.perf_counter()-started)*1000,3),'result':result.model_dump(mode='json')}
    finally:
        trace_sink.reset(sink);current_tool_context.reset(token)
    report['trace']=traces
    Path('reports/source-services/after.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'catalog':report['catalog'],'kb_ms':report['kb']['ms'],'kb_error':report['kb'].get('error'),
        'kb_payload':report['kb'].get('result',{}).get('isError'),'web_ms':report['web']['ms'],
        'rag':[t for t in traces if t['phase']=='rag']},ensure_ascii=True))
    await engine.dispose()

if __name__=='__main__':asyncio.run(main())
