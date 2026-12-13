"""Recover the persisted result of the real browser test, without new inference."""
import asyncio,json
from pathlib import Path
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.models.chat_history import ChatMessage

async def main():
    async with get_session_context() as db:
        request=(await db.execute(select(ChatMessage).where(ChatMessage.role=='user',
            ChatMessage.content.startswith('Theo tài liệu nội bộ đã chọn, pH đất trồng dứa'))
            .order_by(ChatMessage.created_at.desc()).limit(1))).scalars().one()
        answer=(await db.execute(select(ChatMessage).where(ChatMessage.session_id==request.session_id,
            ChatMessage.role=='assistant',ChatMessage.created_at>=request.created_at)
            .order_by(ChatMessage.created_at.desc()).limit(1))).scalars().one()
        trace=answer.trace_data or []
        if isinstance(trace,dict):trace=trace.get('trace',trace.get('steps',[]))
        report={'scope':'Actual browser-triggered Qwen result recovered from persisted chat after the harness rejected a valid conjunction normalization. No new model/tool calls or replay.',
            'session_id':str(request.session_id),'query':request.content,'content':answer.content,
            'trace':trace,'metrics':answer.metrics,'created_at':str(answer.created_at)}
        path=Path('reports/synthesis-flow-live/internal-validation.json')
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({'terminal':[t for t in trace if t.get('phase')=='response'],
            'content':answer.content,'synthesis':[t for t in trace if t.get('phase') in {'synthesis','synthesis_coverage','synthesis_repair'}]},ensure_ascii=True))
    await engine.dispose()

if __name__=='__main__':asyncio.run(main())
