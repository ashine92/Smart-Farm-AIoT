"""Query the running API worker's search index through existing authenticated API.

Calls discovery only. No model completion, RPC, provider switch or role change.
"""
import asyncio,json,time
from datetime import timedelta
from pathlib import Path
import httpx
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.core.permissions import ROLE_PERMISSIONS
from app.core.security import create_access_token
from app.models.user import User

async def main():
    engine.echo=False
    async with get_session_context() as db:
        user=(await db.execute(select(User).where(User.role=='ADMIN',User.is_active.is_(True)).limit(1))).scalars().one()
        if 'mcp.manage' not in ROLE_PERMISSIONS.get(user.role,set()):raise RuntimeError('EXISTING_SUBJECT_NOT_AUTHORIZED')
        token=create_access_token({'sub':str(user.id),'role':str(user.role)},expires_delta=timedelta(minutes=5))
        farm_id=str(user.farm_id) if user.farm_id else None
    started=time.perf_counter()
    async with httpx.AsyncClient(timeout=20) as client:
        response=await client.post('http://127.0.0.1:8000/api/v1/mcp/tools/system.search_tools/execute',
            headers={'Authorization':'Bearer '+token},json={'arguments':{'query':'Liệt kê các thiết bị đang OFFLINE trong trang trại hiện tại.','top_k':3},'farm_id':farm_id})
        report={'scope':'Running FastAPI worker; authenticated existing ADMIN; discovery only',
            'http_status':response.status_code,'elapsed_ms':round((time.perf_counter()-started)*1000,3),
            'business_tools_executed':False}
        if response.status_code==200:
            payload=response.json()['data'];data=json.loads(payload['content'][0]['text'])
            report.update(is_error=payload['is_error'],metadata=data.get('search_metadata'),
                tools=[t['name'] for t in data.get('tools',[])],status=data.get('status'),message=data.get('message'))
    await engine.dispose()
    Path('reports/tool_embedding_running_api.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))

if __name__=='__main__':asyncio.run(main())
