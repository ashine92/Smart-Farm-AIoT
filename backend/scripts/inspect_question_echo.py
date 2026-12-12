"""Read only the matching assistant response/trace; no Agent or hardware calls."""
import asyncio,json
from pathlib import Path
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.models.chat_history import ChatMessage
from app.agents.qwen_loop import compact

async def main():
    async with get_session_context() as db:
        rows=(await db.execute(select(ChatMessage).where(ChatMessage.role=='assistant',
            ChatMessage.content.ilike('%Nắng nóng bao nhiêu%')).order_by(ChatMessage.created_at.desc()).limit(3))).scalars().all()
        report=[]
        for row in rows:
            trace=row.trace_data or []
            if isinstance(trace,dict):trace=trace.get('trace',trace.get('steps',[]))
            report.append({'content':row.content,'trace':[compact(t) for t in trace],
                'created_at':str(row.created_at)})
    root=Path('reports/question-echo');root.mkdir(parents=True,exist_ok=True)
    (root/'before.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{'created_at':r['created_at'],'content':r['content'][:250],
        'phases':[t.get('phase') for t in r['trace']] if isinstance(r['trace'],list) else 'compacted'} for r in report],ensure_ascii=False))
    await engine.dispose()

if __name__=='__main__':asyncio.run(main())
