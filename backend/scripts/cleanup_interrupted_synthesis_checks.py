"""Remove only this investigation's interrupted diagnostic chat sessions.

Fixed title/time window excludes ordinary chats and final verification runs.
Uses the authenticated owner API; never touches farm/device/knowledge records.
"""
import asyncio
from datetime import datetime, timezone
import httpx
from sqlalchemy import select
from benchmark_qwen_chat_latency import find_subject
from app.core.database import get_session_context
from app.core.security import create_access_token
from app.models.chat_history import ChatSession


async def main():
    uid, role, _, _ = await find_subject()
    async with get_session_context() as db:
        rows = (await db.execute(select(ChatSession.id).where(
            ChatSession.user_id == uid,
            ChatSession.title.in_(['[Qwen latency benchmark] 02', '[Qwen latency benchmark] 03']),
            ChatSession.created_at >= datetime(2026, 12, 10, 12, 37, tzinfo=timezone.utc),
            ChatSession.created_at < datetime(2026, 12, 10, 12, 58, tzinfo=timezone.utc),
        ))).scalars().all()
    headers = {'Authorization': 'Bearer ' + create_access_token({'sub': str(uid), 'role': role})}
    async with httpx.AsyncClient(base_url='http://127.0.0.1:8000', timeout=15) as client:
        for sid in rows:
            response = await client.delete(f'/api/v1/chat/sessions/{sid}', headers=headers)
            assert response.status_code == 204, response.status_code
    print({'diagnostic_sessions_removed': len(rows)})


if __name__ == '__main__':
    asyncio.run(main())
