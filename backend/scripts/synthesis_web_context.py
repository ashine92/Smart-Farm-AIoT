"""Dev verification: same active user as the reported chat; no role/scope changes.

Output is consumed privately by the Web test. Never persist/log its access token.
"""
import asyncio,json,logging,os
from pathlib import Path
from datetime import timedelta
from sqlalchemy import select
from app.core.database import get_session_context,engine
from app.models.chat_history import ChatMessage,ChatSession
from app.models.user import User
from app.core.security import create_access_token
from app.core.permissions import ROLE_PERMISSIONS

async def main():
    async with get_session_context() as db:
        user=(await db.execute(select(User).join(ChatSession,ChatSession.user_id==User.id)
            .join(ChatMessage,ChatMessage.session_id==ChatSession.id)
            .where(ChatMessage.content.ilike('%Nắng nóng bao nhiêu%'),User.is_active.is_(True))
            .order_by(ChatMessage.created_at.desc()).limit(1))).scalars().first()
        if not user:raise RuntimeError('REPORTED_CHAT_USER_NOT_FOUND')
        permissions=ROLE_PERMISSIONS.get(user.role,set())
        if not {'ai.assistant.use','kb.view'} <= set(permissions):raise RuntimeError('REPORTED_USER_NOT_AUTHORIZED')
        token=create_access_token({'sub':str(user.id),'role':str(user.role)},expires_delta=timedelta(minutes=15))
        output={'accessToken':token,'role':str(user.role),'farmId':str(user.farm_id) if user.farm_id else None,
            'web_search_authorized':'ai.web_search.use' in permissions}
        if os.environ.get('VERIFY_AZURE_SCOPE')=='1':
            from app.agents.execution_context import ExecutionContextBuilder
            from app.models.enums import UserRole
            from app.models.farm import Farm
            from uuid import uuid4
            # Same server-side membership resolution as /chat/stream; do not
            # pass an invented farm or a permissive scope into the builder.
            allowed=set()
            if user.role==UserRole.ADMIN:
                allowed=set((await db.execute(select(Farm.id))).scalars().all())
            elif user.role==UserRole.FARM_MANAGER:
                from app.repositories.farm_assignment_repository import FarmAssignmentRepository
                allowed=set(await FarmAssignmentRepository(db).get_assigned_farm_ids(user.id))
            if user.farm_id:allowed.add(user.farm_id)
            context=await ExecutionContextBuilder.build(user_id=user.id,user_role=user.role,
                session_id=str(uuid4()),user_message='Kiểm thử đọc hồ sơ trang trại và thiết bị',allowed_farm_ids=allowed)
            allowed=context.authorization.allowed_farm_ids
            device=next((d for d in context.farm_context.inventory.devices if d.farm_id in allowed),None)
            farm=next((f for f in context.farm_context.inventory.farms if f.id in allowed and (device is None or f.id==device.farm_id)),None)
            if farm is None:raise RuntimeError('NO_AUTHORIZED_FARM_FOR_READ_TEST')
            output['farmId']=str(farm.id)
            output['initial_test_selection']='existing_authorized_farm_with_devices'
            captured=Path('reports/azure-shared-live/azure-read.json')
            if captured.exists():
                from sqlalchemy import Text
                data=json.loads(captured.read_text(encoding='utf-8'))
                request_id=next((t.get('request_id') for t in data.get('trace',[]) if t.get('request_id')),None)
                if request_id:
                    restored=(await db.execute(select(ChatSession.id,ChatSession.title).join(ChatMessage,ChatMessage.session_id==ChatSession.id)
                        .where(ChatSession.user_id==user.id,ChatMessage.role=='assistant',
                               ChatMessage.trace_data.cast(Text).contains(request_id)).limit(1))).first()
                    if restored:
                        output.update(restoreSessionId=str(restored.id),restoreSessionTitle=restored.title)
        snapshot=Path('reports/question-echo/before.json')
        if snapshot.exists():
            trace=json.loads(snapshot.read_text(encoding='utf-8'))[0]['trace']
            payload=next((t.get('output_data') for t in trace if t.get('phase')=='execution' and t.get('tool')=='knowledge.search'),{}) or {}
            output['documentIds']=list(dict.fromkeys(d['id'] for d in payload.get('documents',[]) if d.get('id')))
    await engine.dispose()
    print(json.dumps({k:v for k,v in output.items() if k!='accessToken'} if os.environ.get('VERIFY_CONTEXT_DIAGNOSTIC')=='1' else output))

if __name__=='__main__':
    logging.disable(logging.CRITICAL)
    asyncio.run(main())
