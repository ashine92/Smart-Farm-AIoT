"""Read only a reported turn; export source/validation diagnostics, no LLM/RPC."""
import asyncio,json,sys
from pathlib import Path
from sqlalchemy import select,cast,Text
from app.core.database import get_session_context,engine
from app.models.chat_history import ChatMessage

async def main(prefix):
    engine.echo=False
    async with get_session_context() as db:
        rows=(await db.execute(select(ChatMessage).where(ChatMessage.role=='assistant',
            cast(ChatMessage.trace_data,Text).ilike('%'+prefix+'%')).order_by(ChatMessage.created_at.desc()).limit(2))).scalars().all()
        report=[]
        for row in rows:
            trace=row.trace_data or []
            if isinstance(trace,dict):trace=trace.get('trace',trace.get('steps',[]))
            report.append({'created_at':str(row.created_at),'content':row.content,'trace':[
                {k:v for k,v in t.items() if k in {'phase','status','tool','arguments','output_data','evidence_id','source_indices_by_part',
                    'rejected_statements','missing_parts','reason_code','error_code','error_type','stop_reason','purpose','prompt_tokens','generated_chars'}}
                for t in trace if isinstance(t,dict) and t.get('phase') in {'execution','synthesis','synthesis_coverage','synthesis_repair','response','service_error','source_recovery','decision'}]})
    path=Path('reports/reported-synthesis-case.json');path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
    await engine.dispose()

if __name__=='__main__':asyncio.run(main(sys.argv[1]))
