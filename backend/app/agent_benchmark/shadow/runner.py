"""Run one shadow case: the production model loop on real read-only data, under ShadowGuards."""
from __future__ import annotations

import asyncio
import time
import traceback
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, UUID, uuid5

from .guards import LiveRecordingExecutor, ShadowGuards

NAMESPACE = uuid5(NAMESPACE_URL, 'smart-farm-aiot/shadow-live-smoke')


def _permissions(role: str) -> set[str]:
    from app.core.permissions import ROLE_PERMISSIONS
    from app.models.enums import UserRole
    return set(ROLE_PERMISSIONS.get(UserRole(role), set()))


def decline_open_proposals(user_id: str, session_id: str) -> list[str]:
    """Every PendingAction this case created is declined: it can never be executed afterwards."""
    from app.core import action_confirmation as ac
    with ac._lock:
        ids = [k for k, a in ac._pending_actions.items()
               if a.user_id == str(user_id) and a.session_id == str(session_id) and a.status == 'PENDING']
    declined = []
    for action_id in ids:
        ok, _ = ac.decline_pending_action(action_id, str(user_id), reason='shadow live smoke: never executed')
        if ok:
            declined.append(action_id)
    return declined


async def run_case(case: dict, agent, *, run_id: str, turn_timeout: float, account: dict) -> dict:
    from app.agents.execution_context import ExecutionContextBuilder
    from app.agents.qwen_loop import stream_model_turn
    from app.mcp.core.context import current_tool_context
    from app.mcp.core.tool_registry import tool_registry

    role = case.get('role') or account['role']
    user_id = UUID(account['user_id']) if account.get('user_id') else uuid5(NAMESPACE, f'user/{role}')
    farm_ids = case.get('allowed_farm_ids') or account['allowed_farm_ids']
    active_farm = case.get('active_farm_id') or account['active_farm_id']
    session_id = str(uuid5(NAMESPACE, f'session/{run_id}/{case["case_id"]}'))
    executor = LiveRecordingExecutor(tool_registry, tool_registry.execute)
    service = agent.kernel.get_service(service_id='ollama')
    history, turns, status, error = [], [], 'CAPTURED', None
    started = time.perf_counter()
    with ShadowGuards(executor) as guards:
        for index, text in enumerate(case['turns']):
            executor.turn_index = index + 1
            turn_started = time.perf_counter()
            before = len(guards.persisted)
            record = {'turn': index + 1, 'user': text, 'response': None, 'trace': [], 'metrics': None, 'status': None,
                      'error': None, 'latency_s': None, 'started_at': datetime.now(timezone.utc).isoformat()}
            try:
                execution = await ExecutionContextBuilder.build(
                    user_id=user_id, user_role=role, session_id=session_id, user_message=text,
                    requested_farm_id=active_farm, allowed_farm_ids={UUID(f) for f in farm_ids},
                    permissions=_permissions(role),
                    request_id=str(uuid5(NAMESPACE, f'request/{run_id}/{case["case_id"]}/{index}')),
                    db_history_override=list(history))
                token = current_tool_context.set(execution.to_tool_context())
                try:
                    stop = asyncio.Event()

                    async def consume():
                        return [c async for c in stream_model_turn(agent, service, execution, text, stop)]
                    await asyncio.wait_for(consume(), timeout=turn_timeout)
                finally:
                    current_tool_context.reset(token)
                saved = guards.persisted[before:]
                if not saved:
                    raise RuntimeError('Model turn finished without a persisted final message')
                final = saved[-1]
                record.update(response=final['content'], trace=final['tool_trace'] or [], metrics=final['metrics'],
                              status=(final['metrics'] or {}).get('terminal_status'))
            except asyncio.TimeoutError:
                record.update(status='TIMEOUT', error=f'turn exceeded {turn_timeout}s')
                status, error = 'TIMEOUT', record['error']
            except Exception as exc:  # recorded, never converted into a score
                record.update(status='CAPTURE_ERROR', error=f'{type(exc).__name__}: {exc}',
                              traceback=traceback.format_exc(limit=6))
                status, error = 'CAPTURE_ERROR', record['error']
            record['latency_s'] = round(time.perf_counter() - turn_started, 3)
            turns.append(record)
            history.append({'role': 'user', 'content': text})
            history.append({'role': 'assistant', 'content': record['response'] or '', 'trace_data': record['trace']})
            if status != 'CAPTURED':
                break
    declined = decline_open_proposals(str(user_id), session_id)
    if guards.rpc_attempts:
        status = 'RPC_GUARD_TRIPPED'
    return {'case_id': case['case_id'], 'group': case.get('group'), 'run_id': run_id, 'status': status, 'error': error,
            'role': role, 'active_farm_id': active_farm, 'turns': turns,
            'expected_tools': case.get('expected_tools'), 'checks': case.get('checks'),
            'live_events': executor.events, 'rpc_attempts': guards.rpc_attempts,
            'blocked_commits': len(guards.blocked_commits), 'declined_proposals': declined,
            'latency_s': round(time.perf_counter() - started, 3),
            'finished_at': datetime.now(timezone.utc).isoformat()}
