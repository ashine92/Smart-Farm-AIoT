"""Real Qwen + HTTP + ThingsBoard A -> other -> B; no control endpoints."""
import asyncio
import json
from pathlib import Path
import time
from uuid import uuid4
import httpx
from sqlalchemy import select
from app.core.database import get_session_context, engine
from app.core.security import create_access_token
from app.models.device import Device
from app.models.farm import Farm
from scripts.benchmark_qwen_chat_latency import find_subject


def safe(value):
    if isinstance(value,dict): return {k:('[REDACTED]' if k in {'action_id','resume_action_id','access_token'} else safe(v)) for k,v in value.items()}
    return [safe(v) for v in value] if isinstance(value,list) else value


async def main():
    engine.echo=False
    uid,role,_,subject=await find_subject()
    if role!='ADMIN': raise RuntimeError('Existing diagnostic ADMIN required')
    async with get_session_context() as db:
        farm=(await db.execute(select(Farm).where(Farm.name=='Nông trại Dứa HCM'))).scalars().one()
        devices=(await db.execute(select(Device).where(Device.farm_id==farm.id))).scalars().all()
        a=next(d for d in devices if d.name=='DATA'); b=next(d for d in devices if d.name=='SENSOR_2')
    report={'scope':'REAL Qwen + chat HTTP/SSE + ThingsBoard READ ONLY', 'subject':subject,'runs':[],
            'hardware_actuated':False,'approval_called':False}
    path=Path('reports/pump_target_real_readonly.json')
    headers={'Authorization':'Bearer '+create_access_token({'sub':str(uid),'role':role})}
    async with httpx.AsyncClient(base_url='http://nginx/api/v1',headers=headers,timeout=360) as client:
        for _ in range(90):
            try:
                r=await client.get('/llm/status',timeout=2)
                if r.status_code==200: break
            except httpx.HTTPError: pass
            await asyncio.sleep(1)
        r.raise_for_status();report['llm']=r.json()
        if report['llm']['provider']!='ollama': raise RuntimeError('Qwen provider required, no provider switch')
        created=await client.post('/chat/sessions',json={'title':'[read-only A to other B verification]'})
        created.raise_for_status();sid=created.json()['data']['id']
        try:
            for index,chosen in enumerate([a,b]):
                query='Xem lịch sử bật tắt của bơm '+('ở trạm khác ' if index else '')+'trong 30 ngày qua.'
                rid=str(uuid4()); trace=[]; interaction=None; text=[]; events=0; start=time.monotonic()
                payload={'session_id':sid,'farm_id':str(farm.id),'request_id':rid,'content':query,'selected_tools':['pump.get_history']}
                if index: payload['selected_device_id']=str(a.id)  # Reproduce the old browser hint deliberately.
                async with client.stream('POST','/chat/stream',json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith('data:'): continue
                        raw=line[5:].strip()
                        if raw=='[DONE]': continue
                        event=json.loads(raw);events+=1
                        if event.get('interaction'): interaction=event['interaction']
                        content=event.get('content','')
                        if content.startswith('[AGENT_TRACE]'): trace=json.loads(content[13:-14])
                        elif content and not content.startswith('[AGENT_'): text.append(content)
                run={'query':query,'request_id':rid,'sse_events':events,'initial_trace':trace,'initial_answer':''.join(text),
                     'selection':interaction,'stale_hint':payload.get('selected_device_id')}
                report['runs'].append(run)
                assert interaction and interaction['kind']=='selection'
                assert not any(t.get('phase')=='execution' for t in trace), 'No execution before selection'
                choices=[c['id'] for c in interaction['choices']]
                assert str(chosen.id) in choices
                if index:
                    assert str(a.id) not in choices, 'Other station must exclude A'
                    assert any(t.get('phase')=='policy' and t.get('reason')=='TARGET_CHANGE_SELECTION' for t in trace)
                resumed=await client.post('/chat/actions/select',json={'session_id':sid,'action_id':interaction['action_id'],
                                                                       'choice_id':str(chosen.id),'selected_farm_id':str(farm.id)})
                resumed.raise_for_status(); data=resumed.json();run['resume']=data
                calls=[t for t in data.get('trace',[]) if t.get('phase')=='execution']
                assert len(calls)==1 and calls[0]['tool']=='pump.get_history'
                args=calls[0]['arguments'];run['actual_arguments']=args
                if index:
                    checked=next(t for t in data['trace'] if t.get('status')=='accepted_after_selection')
                    assert checked['target_resolution']['context_source']=='action_selection'
                    assert checked['target_resolution']['reference']['device_id']==str(a.id)
                assert args['device_id']==str(chosen.id) and args['end_ts']-args['start_ts']==30*86400000
                if index: assert args['start_ts']!=report['runs'][0]['actual_arguments']['start_ts']
                run['total_ms']=round((time.monotonic()-start)*1000,3)
                run['passed']=data.get('metrics',{}).get('stop_reason')=='ANSWER' and data.get('status')=='EXECUTED'
                path.write_text(json.dumps(safe(report),ensure_ascii=False,indent=2),encoding='utf-8')
        finally:
            deleted=await client.delete('/chat/sessions/'+sid)
            report['diagnostic_session_cleaned']=deleted.status_code in {200,204}
            path.write_text(json.dumps(safe(report),ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{'passed':r.get('passed'),'ms':r.get('total_ms'),'device_id':r.get('actual_arguments',{}).get('device_id')} for r in report['runs']]))


if __name__=='__main__': asyncio.run(main())
