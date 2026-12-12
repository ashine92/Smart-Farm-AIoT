"""Read-only matching of existing ledger reservations to persisted terminal usage."""
import asyncio,json
from pathlib import Path
from uuid import UUID
from sqlalchemy import select
from app.core.config import settings
from app.core.evaluation_budget import BudgetLedger
from app.core.database import get_session_context,engine
from app.models.chat_history import ChatMessage

async def main():
    rows=BudgetLedger(settings.ragas_ledger_path).snapshot()['requests'];report=[]
    async with get_session_context() as db:
        for reservation in rows:
            if reservation['status']!='reserved':continue
            messages=(await db.execute(select(ChatMessage).where(ChatMessage.session_id==UUID(reservation['case_key']))
                .order_by(ChatMessage.created_at))).scalars().all() if reservation.get('case_key') else []
            safe=[]
            for message in messages:
                metrics=message.metrics or {};trace=message.trace_data or []
                if isinstance(trace,dict):trace=trace.get('trace',trace.get('steps',[]))
                safe.append({'role':message.role,'created_at':str(message.created_at),
                    'provider':metrics.get('provider'),'token_usage':metrics.get('token_usage'),
                    'terminal_status':metrics.get('terminal_status'),'stop_reason':metrics.get('stop_reason'),
                    'events':[{k:t[k] for k in ('phase','status','stop_reason','error_code','status_code','provider_metrics') if k in t}
                              for t in trace if isinstance(t,dict) and t.get('phase') in {'model','response','error'}]})
            report.append({'reservation':reservation,'messages':safe})
    root=Path('reports/azure-shared-live');root.mkdir(exist_ok=True)
    (root/'reservation-audit.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True));await engine.dispose()

if __name__=='__main__':asyncio.run(main())
