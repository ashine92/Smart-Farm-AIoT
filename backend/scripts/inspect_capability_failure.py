"""Read-only diagnostic: export matching failed decision traces, no tokens/history dump."""
import asyncio
import json
from pathlib import Path
from sqlalchemy import select
from app.core.database import engine, get_session_context
from app.models.chat_history import ChatMessage
from app.models.device import Device
from app.models.farm import Farm
from app.services.pump_control_mapping import control_bindings


async def main():
    engine.echo = False
    report = []
    inventory = []
    async with get_session_context() as db:
        rows = (await db.execute(select(ChatMessage).where(ChatMessage.role == 'assistant')
                .order_by(ChatMessage.created_at.desc()).limit(300))).scalars().all()
        for row in rows:
            trace = row.trace_data
            if not isinstance(trace, list) or not any('INVALID_HISTORY_WINDOW' in str(t.get('reason', '')) for t in trace):
                continue
            user = (await db.execute(select(ChatMessage.content).where(ChatMessage.session_id == row.session_id,
                    ChatMessage.role == 'user', ChatMessage.created_at <= row.created_at)
                    .order_by(ChatMessage.created_at.desc()).limit(1))).scalar_one_or_none()
            if not user or 'bật bơm' not in user.lower():
                continue
            allowed = {'phase','event_id','request_id','tool_call_id','step','tool','action','reason','status',
                       'candidates','arguments','proposed_arguments','argument_repair_for','duration_ms','latency_ms','stop_reason'}
            report.append({'query':user[:250], 'trace':[{k:v for k,v in t.items() if k in allowed} for t in trace],
                           'metrics':{k:v for k,v in (row.metrics or {}).items() if k in {'llm_calls','tool_count','stop_reason','total_duration_seconds'}}})
            if len(report) >= 3:
                break
        devices = (await db.execute(select(Device).join(Farm, Device.farm_id == Farm.id)
                   .where(Farm.name == 'Nông trại Dứa HCM'))).scalars().all()
        for d in devices:
            metadata = d.metadata_ or {}
            inventory.append({'id':str(d.id),'farm_id':str(d.farm_id),'name':d.name,
                'device_type':str(getattr(d.device_type,'value',d.device_type)),
                'aliases':metadata.get('aliases',[]), 'control_bindings':control_bindings(d)})
    Path('reports/capability_failure_before.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(report, ensure_ascii=False))
    Path('reports/capability_inventory_readonly.json').write_text(json.dumps(inventory,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'inventory_readonly':inventory},ensure_ascii=False))
    await engine.dispose()


if __name__ == '__main__':
    asyncio.run(main())
