"""Real HTTP chat/Qwen and read-only production inventory. NEVER approve actions."""
import asyncio
import json
from pathlib import Path
from time import monotonic
from uuid import uuid4
import httpx
from sqlalchemy import select
from app.core.database import engine, get_session_context
from app.core.security import create_access_token
from app.models.farm import Farm
from scripts.benchmark_qwen_chat_latency import find_subject
from scripts.verify_pump_target_readonly import safe


async def main():
    engine.echo=False
    uid,role,_,subject=await find_subject()
    assert role=='ADMIN'
    async with get_session_context() as db:
        farm=(await db.execute(select(Farm).where(Farm.name=='Nông trại Dứa HCM'))).scalars().one()
    headers={'Authorization':'Bearer '+create_access_token({'sub':str(uid),'role':role})}
    report={'scope':'REAL HTTP/SSE chat, Qwen and production inventory; no approval/confirmation submitted',
            'request_id':str(uuid4()),'subject':subject,'query':'Bật bơm test trong 1 phút.','trace':[],
            'confirmation_requests':0}
    async with httpx.AsyncClient(base_url='http://nginx/api/v1',headers=headers,timeout=330) as client:
        created=await client.post('/chat/sessions',json={'title':'[mapping read-only verification]'})
        created.raise_for_status();sid=created.json()['data']['id'];started=monotonic()
        try:
            body={'session_id':sid,'request_id':report['request_id'],'farm_id':str(farm.id),'content':report['query'],
                  'selected_tools':['device.control','pump.get_history','irrigation.analyze_need']}
            text=[];events=0
            async with client.stream('POST','/chat/stream',json=body) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith('data:'):continue
                    raw=line[5:].strip()
                    if raw=='[DONE]':continue
                    event=json.loads(raw);events+=1;content=event.get('content','')
                    if content.startswith('[AGENT_TRACE]'):report['trace']=json.loads(content[13:-14])
                    elif content and not content.startswith('[AGENT_'):text.append(content)
                    if event.get('interaction'):report['unexpected_interaction']=event['interaction']
            report.update(answer=''.join(text),sse_events=events,total_ms=round((monotonic()-started)*1000,3))
            blocked=[t for t in report['trace'] if t.get('status')=='blocked']
            report['passed']=bool(blocked and blocked[-1].get('error_code')=='CONTROL_MAPPING_MISSING'
                and not any(t.get('phase')=='execution' for t in report['trace']))
        finally:
            deleted=await client.delete('/chat/sessions/'+sid)
            report['diagnostic_session_cleaned']=deleted.status_code in {200,204}
            Path('reports/mapping_real_chat_block.json').write_text(json.dumps(safe(report),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in {'trace','subject'}},ensure_ascii=False))


if __name__=='__main__':asyncio.run(main())
