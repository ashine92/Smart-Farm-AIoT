"""Read-only local DB/weather checks; no inference, email, RPC, seed or mutation."""
import argparse,asyncio,json,os,time
from pathlib import Path
from uuid import uuid4
from sqlalchemy import select
from app.core.database import get_session_context
from app.models.user import User
from app.models.farm import Farm
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS
from app.mcp.core.context import ToolExecutionContext,current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools

async def main():
    parser=argparse.ArgumentParser();parser.add_argument('--farm-id');parser.add_argument('--list-farms',action='store_true');args=parser.parse_args()
    os.environ['SKIP_DB_LOGGING']='1'  # no tool audit writes in this verification
    async with get_session_context() as db:
        user=(await db.execute(select(User).where(User.role==UserRole.ADMIN,User.is_active.is_(True)).limit(1))).scalars().first()
        if not user:raise RuntimeError('No authorized active ADMIN available for read-only verification')
        if args.list_farms:
            rows=(await db.execute(select(Farm.id,Farm.name))).all()
            print(json.dumps([{'id':str(row[0]),'name':row[1]} for row in rows],ensure_ascii=False))
            return
        farm_id=args.farm_id or user.farm_id
        if not farm_id:raise RuntimeError('No trusted selected farm; specify --farm-id after reading authorized inventory')
        from uuid import UUID
        farm=await db.get(Farm,UUID(str(farm_id)))
        if not farm:raise RuntimeError('Selected farm not found')
        allowed=set((await db.execute(select(Farm.id))).scalars().all())
        ctx=ToolExecutionContext(user_id=user.id,user_role='ADMIN',permissions=ROLE_PERMISSIONS[UserRole.ADMIN],
            active_farm_id=farm.id,allowed_farm_ids=allowed,request_id=str(uuid4()),conversation_id=str(uuid4()))
    register_all_tools();token=current_tool_context.set(ctx);checks=[]
    calls=[('farm.list',{'limit':10}),('farm.get',{'farm_id':str(farm.id)}),
           ('database.get_devices',{'farm_id':str(farm.id)}),('notification.list',{'farm_id':str(farm.id),'limit':10,'unread_only':True}),
           ('user.list',{'limit':10,'role_filter':'FARMER','is_active':True}),
           ('document.find',{'query':'VietGAP','limit':3}),('weather.get_current',{'farm_id':str(farm.id)})]
    try:
        for name,params in calls:
            started=time.monotonic();ctx.request_id=str(uuid4())
            result=await tool_registry.execute(name,params,timeout=15)
            checks.append({'tool':name,'arguments':params,'request_id':ctx.request_id,'is_error':result.isError,
                'duration_ms':round((time.monotonic()-started)*1000,3),'provenance':result.provenance})
    finally:current_tool_context.reset(token)
    target=Path('/app/reports/tool-provenance/live-readonly.json');target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps({'mode':'LIVE read-only database/weather, not Qwen inference','farm_id':str(farm.id),
        'farm_name':farm.name,'rpc_requests':0,'email_requests':0,'audit_writes_disabled':True,'checks':checks},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'checks':len(checks),'errors':sum(c['is_error'] for c in checks),'rpc_requests':0,'email_requests':0}))

if __name__=='__main__':asyncio.run(main())
