"""Read-only Qwen/HTTP/ThingsBoard verification. No control/approval endpoint is used."""
import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import httpx
from sqlalchemy import select

from scripts.benchmark_qwen_chat_latency import find_subject
from app.core.database import get_session_context, engine
from app.core.security import create_access_token
from app.models.device import Device
from app.models.farm import Farm
from app.services.pump_sources import discover_channels
from app.services.telemetry_service import get_hardware_history, thingsboard_device_id
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.core.permissions import ROLE_PERMISSIONS

QUERY = 'Xem lịch sử bật tắt của bơm trong 7 ngày qua.'


async def main(runs=2, only_history=False, report_path='reports/pump_history_real_readonly.json'):
    engine.echo = False
    uid, role, _, subject_source = await find_subject()
    if role != 'ADMIN':
        raise RuntimeError('Existing diagnostic ADMIN required; no scope escalation')
    async with get_session_context() as db:
        farm = (await db.execute(select(Farm).where(Farm.name == 'Nông trại Dứa HCM'))).scalars().one()
        devices = (await db.execute(select(Device).where(Device.farm_id == farm.id))).scalars().all()
        ctx = ToolExecutionContext(user_id=uid, user_role=role, permissions=ROLE_PERMISSIONS[role],
                                   allowed_farm_ids={farm.id}, active_farm_id=farm.id)
        tok = current_tool_context.set(ctx)
        try:
            inventory = []
            for d in devices:
                inventory.append({'device_id': str(d.id), 'name': d.name, 'device_type': d.device_type,
                                  'tb_id': thingsboard_device_id(d), 'channels': await discover_channels(d)})
            end = datetime.now(timezone.utc)
            dashboard = await get_hardware_history(db, end-timedelta(days=7), end, 100, farm.id)
            dashboard_evidence = {'devices': dashboard.get('devices'), 'latest_pump': (dashboard.get('latest') or {}).get('pump'),
                                  'source': dashboard.get('source')}
        finally:
            current_tool_context.reset(tok)
    report = {'query': QUERY, 'subject_resolution': subject_source, 'subject_role': role,
              'scope': 'Real HTTP/SSE + Qwen + registry + ThingsBoard read, selection resume',
              'inventory': inventory, 'dashboard': dashboard_evidence, 'runs': [],
              'safety': {'control_endpoint_called': False, 'approval_endpoint_called': False, 'hardware_actuated': False}}
    target = Path(report_path)
    headers = {'Authorization': 'Bearer '+create_access_token({'sub': str(uid), 'role': role})}
    async with httpx.AsyncClient(base_url='http://nginx/api/v1', headers=headers, timeout=360) as client:
        deadline = time.monotonic()+90
        while True:
            try:
                ready = await client.get('/llm/status', timeout=2)
                if ready.status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            if time.monotonic() > deadline:
                raise RuntimeError('Backend not ready')
            await asyncio.sleep(1)
        report['llm_status'] = (await client.get('/llm/status')).json()
        for index in range(runs):
            created = await client.post('/chat/sessions', json={'title': '[pump history read-only verification]'})
            created.raise_for_status()
            sid = created.json()['data']['id']
            request_id, events, trace, interactions, answer = str(uuid4()), 0, [], [], []
            started = time.monotonic()
            try:
                payload = {'session_id': sid, 'request_id': request_id, 'farm_id': str(farm.id), 'content': QUERY}
                if only_history:
                    payload['selected_tools'] = ['pump.get_history']
                # Run 1 demonstrates missing-context selection; run 2 uses the
                # real device UUID explicitly in the current user request.
                if index:
                    device = next(d for d in inventory if d['name'] == 'DATA' and d['channels'])
                    payload['content'] += ' device_id='+device['device_id']
                async with client.stream('POST', '/chat/stream', json=payload) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith('data:'): continue
                        encoded = line[5:].strip()
                        if encoded == '[DONE]': continue
                        events += 1
                        event = json.loads(encoded)
                        if event.get('interaction'): interactions.append(event['interaction'])
                        text = event.get('content', '')
                        if text.startswith('[AGENT_TRACE]'):
                            trace = json.loads(text[len('[AGENT_TRACE]'):-len('[/AGENT_TRACE]')])
                        elif text and not text.startswith('[AGENT_'): answer.append(text)
                run = {'index': index+1, 'request_id': request_id, 'sse_events': events,
                       'selected_tools': payload.get('selected_tools'),
                       'initial_trace': trace, 'initial_answer': ''.join(answer),
                       'selection': [{k: v for k, v in item.items() if k != 'action_id'} for item in interactions]}
                selection = next((item for item in reversed(interactions) if item.get('kind') == 'selection'), None)
                if selection:
                    if selection['field'] != 'device_id':
                        raise RuntimeError('Unexpected selection field; no automatic approval')
                    chosen = next(c for c in selection['choices'] if c['id'] == next(d['device_id'] for d in inventory if d['name'] == 'DATA'))
                    selected = await client.post('/chat/actions/select', json={'action_id': selection['action_id'],
                                                                              'session_id': sid, 'choice_id': chosen['id']})
                    selected.raise_for_status()
                    result = selected.json()
                    run['resume'] = {k: v for k, v in result.items() if k in {'status', 'message', 'trace', 'metrics'}}
                    trace = result.get('trace', trace)
                run.update(total_ms=round((time.monotonic()-started)*1000, 3),
                           executed_tools=[t.get('tool') for t in trace if t.get('phase') == 'execution'],
                           qwen_calls=sum(t.get('phase') == 'model_request' for t in trace),
                           registry_started=sum(t.get('phase') == 'registry' and t.get('status') == 'started' for t in trace),
                           handler_started=sum(t.get('phase') == 'handler' and t.get('status') == 'started' for t in trace),
                           telemetry_results=[t for t in trace if t.get('phase') == 'telemetry'])
                executions = [t for t in trace if t.get('phase') == 'execution']
                responses = [t for t in trace if t.get('phase') == 'response']
                run['passed'] = (run['executed_tools'] == ['pump.get_history']
                    and all(t.get('status') == 'returned' for t in executions)
                    and bool(responses) and responses[-1].get('stop_reason') == 'ANSWER'
                    and all(t.get('arguments', {}).get('end_ts', 0)-t.get('arguments', {}).get('start_ts', 0) == 7*86400000 for t in executions)
                    and not any(item.get('kind') == 'approval' for item in interactions))
                report['runs'].append(run)
            finally:
                deleted = await client.delete('/chat/sessions/'+sid)
                report['diagnostic_sessions_cleaned'] = deleted.status_code in {200, 204}
                target.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    print(json.dumps({'report': str(target), 'runs': [{k: v for k, v in r.items() if k in {'index', 'passed', 'total_ms', 'executed_tools', 'qwen_calls'}} for r in report['runs']]}, ensure_ascii=False))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', type=int, default=2)
    parser.add_argument('--only-history', action='store_true')
    parser.add_argument('--report', default='reports/pump_history_real_readonly.json')
    options = parser.parse_args()
    asyncio.run(main(options.runs, options.only_history, options.report))
