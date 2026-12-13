"""Live read-only farm profile turn; never selects a provider or sends RPC."""
import asyncio,json,time
from datetime import timedelta
from pathlib import Path
from uuid import UUID
import httpx
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.core.security import create_access_token
from app.models.user import User
from app.models.farm import Farm

async def main():
    engine.echo=False
    async with get_session_context() as db:
        user=(await db.execute(select(User).where(User.role=='ADMIN',User.is_active.is_(True)).limit(1))).scalars().one()
        farm=(await db.execute(select(Farm).where(Farm.id==UUID('11497658-c7a1-43a8-a1f2-a973af70537a')))).scalars().one()
        token=create_access_token({'sub':str(user.id),'role':str(user.role)},expires_delta=timedelta(minutes=5))
        farm_id=str(farm.id)
    query='Cho tôi thông tin trang trại gồm diện tích, địa chỉ và tọa độ GPS.'
    started=time.perf_counter()
    async with httpx.AsyncClient(timeout=60) as client:
        status=await client.get('http://127.0.0.1:8000/api/v1/llm/status',headers={'Authorization':'Bearer '+token})
        provider=status.json().get('provider')
        if provider!='ollama':raise RuntimeError('LOCAL_PROVIDER_REQUIRED_FOR_NO_PAID_MODEL_PROBE')
        response=await client.post('http://127.0.0.1:8000/api/v1/chat/stream',headers={'Authorization':'Bearer '+token},
            json={'content':query,'farm_id':farm_id,'selected_tools':['farm.get','farm.list']})
        response.raise_for_status()
        events=[]
        for line in response.text.splitlines():
            if line.startswith('data: '):
                try:events.append(json.loads(line[6:]))
                except ValueError:pass
        trace=[event['trace_event'] for event in events if event.get('trace_event')]
        report={'scope':'Running API, authenticated existing ADMIN, actual farm read, no RPC or paid model',
            'http_status':response.status_code,'provider':provider,'elapsed_ms':round((time.perf_counter()-started)*1000,3),
            'retrieval':[{'method':e.get('retrieval_method'),'candidates':e.get('candidates')} for e in trace if e['phase']=='retrieval'],
            'selections':[e for e in trace if e.get('check')=='retrieval_top1'],
            'executed_tools':[e.get('tool') for e in trace if e['phase']=='execution'],
            'model_requests':[{'purpose':e.get('purpose')} for e in trace if e['phase']=='model_request'],
            'terminal':next((e for e in reversed(trace) if e['phase']=='response'),None),
            'trace':trace}
    await engine.dispose()
    Path('reports/hybrid_top1_running_api.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='trace'},ensure_ascii=False))
    assert report['selections'] and report['selections'][0]['tool']=='farm.get'
    assert report['retrieval'][0]['method']=='hybrid_rrf'
    assert report['executed_tools']==['farm.get']
    assert not any(call['purpose'] in {'decision','arguments'} for call in report['model_requests'])

if __name__=='__main__':asyncio.run(main())
