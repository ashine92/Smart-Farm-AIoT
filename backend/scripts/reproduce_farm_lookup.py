"""Local diagnostic: real DB, authenticated scope construction, FarmAgent.chat and Ollama.
Host overrides are process-local; no secrets are written to the report.
"""
import asyncio
import json
import logging
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.config import get_settings
from sqlalchemy.engine import make_url
settings = get_settings()
settings.database_url = make_url(settings.async_database_url).set(host='127.0.0.1').render_as_string(hide_password=False)
settings.ollama_host = 'http://localhost:11434'
# Use the existing lexical fallback; no embedding download is needed for these lookups.
settings.tool_search_embedding_enabled = False
settings.memory_extraction_enabled = False
logging.disable(logging.CRITICAL)

from sqlalchemy import select
from app.core.database import get_session_context, engine
import app.models
from app.models.user import User
from app.models.farm import Farm
from app.models.enums import UserRole
from app.core.permissions import ROLE_PERMISSIONS
from app.agents.farm_agent import FarmAgent
from app.agents.execution_context import ExecutionContextBuilder
from app.citations.manager import unpack_stream_chunk

async def main():
    report = {'model': settings.ollama_model, 'mode': 'real FarmAgent.chat + real PostgreSQL + real Ollama; not HTTP/UI', 'host_overrides': ['PostgreSQL localhost', 'Ollama localhost'], 'tool_search_embedding_enabled': False, 'cases': []}
    async with get_session_context() as db:
        user = (await db.execute(select(User).where(User.role == 'ADMIN', User.is_active == True))).scalars().first()
        selected = (await db.execute(select(User.farm_id).where(User.farm_id.is_not(None), User.is_active == True).limit(1))).scalar()
        allowed = set((await db.execute(select(Farm.id))).scalars().all())
        if not user or not selected:
            raise RuntimeError('Missing diagnostic account or selected farm')
    agent = FarmAgent()
    agent.switch_provider('ollama')
    queries = ['Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.', 'Cho tôi thông tin trang trại <farm_id>, gồm diện tích, địa chỉ và tọa độ GPS.']
    for query in queries:
        sid = str(uuid4())
        ctx = await ExecutionContextBuilder.build(user_id=user.id, user_role='ADMIN', session_id=sid, user_message=query, requested_farm_id=str(selected), allowed_farm_ids=allowed, permissions=set(ROLE_PERMISSIONS[UserRole.ADMIN]))
        chunks = []
        try:
            async with asyncio.timeout(180):
                async for chunk in agent.chat(user_message=query, session_id=sid, user_id=str(user.id), farm_id=str(selected), tool_context=ctx.to_tool_context(), execution_context=ctx):
                    chunks.append(chunk)
            parsed = [unpack_stream_chunk(c) for c in chunks]
            answer = ''.join(p.get('content','') for p in parsed)
            trace = []
            for chunk in chunks:
                if '[AGENT_TRACE]' in chunk:
                    trace.extend(json.loads(chunk.split('[AGENT_TRACE]', 1)[1].split('[/AGENT_TRACE]', 1)[0]))
            clean_answer = next((p['sanitized_content'] for p in parsed if 'sanitized_content' in p), agent._clean_response_for_storage(answer))
            assert len(trace) == 1 and trace[0]['status'] == 'success'
            if len(report['cases']) == 0:
                assert trace[0]['tool'] == 'farm.list' and trace[0]['args']['limit'] == 10
                farms = trace[0]['output_data']
                assert clean_answer.count('ID:') == len({farm['id'] for farm in farms})
                assert all(farm['id'] in clean_answer and farm['name'] in clean_answer for farm in farms)
                assert 'Tổng số' not in clean_answer
            else:
                assert trace[0]['tool'] == 'farm.get' and trace[0]['args']['farm_id'] == str(selected)
                assert trace[0]['output_data']['id'] == str(selected)
                assert 'trang trại đang chọn' in clean_answer
            report['cases'].append({'query':query, 'request_context':{'selected_farm_id':str(selected), 'selection_source':'explicit diagnostic setup using an existing primary-farm assignment'}, 'answer':clean_answer, 'tool_trace':trace, 'status':'passed'})
            print('COMPLETED', len(report['cases']), flush=True)
        except Exception as exc:
            report['cases'].append({'query':query, 'status':type(exc).__name__})
            print('FAILED',type(exc).__name__, flush=True)
    output = Path(__file__).resolve().parents[1] / 'reports' / 'farm_lookup_live_reproduction.json'
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    print('REPORT',output,flush=True)
    await engine.dispose()
    if any(case['status'] != 'passed' for case in report['cases']):
        raise SystemExit(1)

if __name__ == '__main__':
    asyncio.run(main())
