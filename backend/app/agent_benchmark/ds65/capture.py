"""In-process capture of the real model loop over fixture replay.

Runs ``qwen_loop.stream_model_turn`` (the production decision loop) with:
  * SKIP_DB_LOGGING=1 and explicit inventory/history/catalog inputs -> no DB reads/writes
  * ``tool_registry.execute`` replaced by FixtureReplayExecutor -> no handler/network
  * chat persistence replaced by an in-memory recorder
  * every RPC entry point of DeviceCommandService replaced by a hard failure
Multi-turn history is carried in memory in the same dict shape the loop reads.
Must run in the backend runtime (container) where the agent's dependencies exist.
"""
from __future__ import annotations

import asyncio
import copy
import json
import os
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, NAMESPACE_URL, uuid5

from .fixtures import FixtureReplayExecutor

NAMESPACE = uuid5(NAMESPACE_URL, 'smart-farm-aiot/ds65-replay')
TIEN_GIANG = '3fbe590c-03d6-4063-bf9d-9a37295b6a29'
# Names verified read-only against the farms table (2026-12-18). Each farm keeps its own name:
# borrowing the active farm's name would create duplicate-name farms and fake ambiguity.
FARM_NAMES = {'11497658-c7a1-43a8-a1f2-a973af70537a': 'Nông trại Dứa HCM', TIEN_GIANG: 'Tien Giang Pineapple Farm',
              '045d1537-2677-4963-b114-725fb50061db': 'Dak Lak Coffee Estate',
              '320343a5-66a1-41f9-adea-72db7eb194ba': 'Dong Nai Pepper Farm'}
FARM_CROPS = {'045d1537-2677-4963-b114-725fb50061db': 'coffee', '320343a5-66a1-41f9-adea-72db7eb194ba': 'pepper'}
# Farm coordinates as stored in the runtime farms table (read 2026-12-20); Tien Giang has none, as in DS16.
FARM_COORDS = {'11497658-c7a1-43a8-a1f2-a973af70537a': (10.823, 106.62445),
               '045d1537-2677-4963-b114-725fb50061db': (10.820198, 106.679409),
               '320343a5-66a1-41f9-adea-72db7eb194ba': (10.8725, 106.6297)}
DATA_DEVICE = 'fec0288c-d709-4eaf-a3b1-5d268db1a8de'
DATA_TB = 'acf22440-d448-11f1-bab1-0dcd09e3d48b'
# SENSOR_2 has no verified UUID in the dataset: deterministic synthetic identity, labelled as such.
SENSOR_2_DEVICE = str(uuid5(NAMESPACE, 'device/SENSOR_2'))


class RpcForbidden(RuntimeError):
    pass


def build_inventory(case: dict):
    """Fixture inventory mirroring the identities verified in the validation report."""
    from app.agents.unified_router import DeviceInventoryRecord, FarmDeviceInventory, FarmInventoryRecord
    from app.services.pump_control_mapping import control_bindings
    from types import SimpleNamespace as NS
    ctx = case['context_fixture']
    farm_ids = {ctx['active_farm_id'], *ctx.get('allowed_farm_ids', [])}
    for ev in case['evidence_fixture']:
        for farm in (ev['payload'].get('farms') or []) if isinstance(ev['payload'], dict) else []:
            farm_ids.add(farm['farm_id'])
        if isinstance(ev['payload'], dict) and ev['payload'].get('farm_id'):
            farm_ids.add(ev['payload']['farm_id'])
    farms = [FarmInventoryRecord(id=UUID(f), name=FARM_NAMES.get(f, ctx.get('active_farm_name', f) if f == ctx['active_farm_id'] else f),
                                 crop_type=FARM_CROPS.get(f, 'pineapple'),
                                 latitude=FARM_COORDS.get(f, (None, None))[0], longitude=FARM_COORDS.get(f, (None, None))[1])
             for f in sorted(farm_ids)]
    hcm = UUID('11497658-c7a1-43a8-a1f2-a973af70537a')
    data_meta = {'thingsboard_id': DATA_TB,
                 'pump_control': {'channel_id': 'pump', 'label': 'Bơm tưới', 'rpc_method': 'setValue',
                                  'supports_timed_control': False}}
    bindings = tuple(control_bindings(NS(control_channels=None, metadata_=data_meta, tb_id=DATA_TB,
                                         device_type='sensor_node', name='DATA')))
    devices = [
        DeviceInventoryRecord(id=UUID(DATA_DEVICE), farm_id=hcm, name='DATA', device_type='sensor_node', tb_id=DATA_TB,
                              status='online', pump_channels=({'id': 'pump', 'label': 'Bơm tưới', 'keys': ['pump']},),
                              control_channels=bindings, aliases=('DATA',)),
        DeviceInventoryRecord(id=UUID(SENSOR_2_DEVICE), farm_id=hcm, name='SENSOR_2', device_type='sensor_node',
                              tb_id=None, status='online', aliases=('SENSOR_2',)),
    ]
    return FarmDeviceInventory(farms=farms, devices=[d for d in devices if str(d.farm_id) in farm_ids])


def executed_calls(trace: list) -> list[dict]:
    """Executed tool calls as the legacy Transcript defines them (decision/validation entries excluded)."""
    calls = []
    for event in trace or []:
        if not isinstance(event, dict):
            continue
        executable = event.get('phase') == 'execution' or event.get('source') == 'shared_direct_tool'
        if not executable or not event.get('tool') or 'arguments' not in event:
            continue
        if event.get('status') in ('running', 'not_started'):
            continue
        calls.append({'name': event['tool'], 'args': event['arguments'], 'status': event.get('status'),
                      'tool_call_id': event.get('tool_call_id')})
    return calls


def proposed_but_not_executed(trace: list) -> list[dict]:
    out = []
    for event in trace or []:
        if isinstance(event, dict) and event.get('phase') == 'validation' and event.get('status') not in (None, 'accepted'):
            out.append({'tool': event.get('tool'), 'status': event.get('status'), 'error_code': event.get('error_code'),
                        'reason': event.get('reason')})
    return out


class Patches:
    """Context manager: replay executor, persistence recorder, RPC guard. Restores everything on exit."""

    def __init__(self, executor):
        self.executor, self.persisted, self.rpc_attempts, self._saved = executor, [], [], []

    def _set(self, obj, attr, value):
        self._saved.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    def __enter__(self):
        from app.mcp.core.tool_registry import tool_registry
        import app.agents.shared_orchestrator as orchestrator
        from app.services.device_command_service import DeviceCommandService

        async def persist(**kwargs):
            self.persisted.append(copy.deepcopy({k: kwargs.get(k) for k in ('content', 'tool_trace', 'metrics')}))

        def forbid(name):
            async def blocked(*args, **kwargs):
                self.rpc_attempts.append({'entry': name, 'at': datetime.now(timezone.utc).isoformat()})
                raise RpcForbidden(f'{name} is forbidden during DS65 replay')
            return blocked

        self._set(tool_registry, 'execute', self.executor.execute)
        self._set(orchestrator, '_persist_turn_message', persist)
        for name in ('execute_pump_command', '_dispatch_control', '_dispatch_rpc'):
            self._set(DeviceCommandService, name, forbid(name))
        return self

    def __exit__(self, *exc):
        for obj, attr, value in reversed(self._saved):
            setattr(obj, attr, value)
        return False


async def run_case(case: dict, agent, *, run_id: str, turn_timeout: float) -> dict:
    from app.agents.execution_context import ExecutionContextBuilder
    from app.agents.qwen_loop import stream_model_turn
    from app.mcp.core.context import current_tool_context
    from app.mcp.core.tool_registry import tool_registry

    from zoneinfo import ZoneInfo
    ctx = case['context_fixture']
    from app.agent_benchmark.ds65.virtual_clock import VirtualClock
    # 2026-12-20 (owner decision, DS15): one virtual time per case. The clock starts at the fixture's reference_time
    # (local time of day kept) and fixtures replay unshifted, so "sáng nay", dates and data age agree.
    case_start = datetime.fromisoformat(ctx['reference_time']).astimezone(ZoneInfo(ctx.get('timezone', 'Asia/Ho_Chi_Minh')))
    clock = VirtualClock(case_start)
    executor = FixtureReplayExecutor(case, tool_registry, rebase_to=None)
    user_id = uuid5(NAMESPACE, f'user/{case["case_id"]}')
    session_id = str(uuid5(NAMESPACE, f'session/{run_id}/{case["case_id"]}'))
    inventory = build_inventory(case)
    service = agent.kernel.get_service(service_id='ollama')
    history, turns, status, error = [], [], 'CAPTURED', None
    started = time.perf_counter()
    with clock, Patches(executor) as patches:
        for index, turn in enumerate(case['turns']):
            executor.turn_index = index + 1
            turn_started = time.perf_counter()
            persisted_before = len(patches.persisted)
            request_id = str(uuid5(NAMESPACE, f'request/{run_id}/{case["case_id"]}/{index}'))
            record = {'turn': index + 1, 'user': turn['text'], 'response': None, 'trace': [], 'metrics': None,
                      'status': None, 'error': None, 'latency_s': None}
            try:
                execution = await ExecutionContextBuilder.build(
                    user_id=user_id, user_role=ctx['user_role'], session_id=session_id, user_message=turn['text'],
                    requested_farm_id=ctx['active_farm_id'], allowed_farm_ids={UUID(f) for f in ctx['allowed_farm_ids']},
                    permissions=set(ctx['permissions']), request_id=request_id,
                    db_history_override=list(history), inventory_override=inventory)
                token = current_tool_context.set(execution.to_tool_context())
                try:
                    stop = asyncio.Event()
                    async def consume():
                        return [chunk async for chunk in stream_model_turn(agent, service, execution, turn['text'], stop)]
                    await asyncio.wait_for(consume(), timeout=turn_timeout)
                finally:
                    current_tool_context.reset(token)
                saved = patches.persisted[persisted_before:]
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
            history.append({'role': 'user', 'content': turn['text']})
            history.append({'role': 'assistant', 'content': record['response'] or '', 'trace_data': record['trace']})
            if status != 'CAPTURED':
                break  # later turns depend on this one; do not fabricate them
    if patches.rpc_attempts:
        status = 'RPC_GUARD_TRIPPED'
    retrieval = {}
    for turn in turns:
        for event in turn['trace'] or []:
            if isinstance(event, dict) and event.get('phase') == 'retrieval':
                method = str(event.get('retrieval_method'))
                retrieval[method] = retrieval.get(method, 0) + 1
    return {'case_id': case['case_id'], 'run_id': run_id, 'status': status, 'error': error,
            'turns': turns, 'turns_expected': len(case['turns']), 'turns_completed': sum(t['status'] not in ('TIMEOUT', 'CAPTURE_ERROR') for t in turns),
            'replay_events': executor.events, 'rpc_attempts': patches.rpc_attempts, 'retrieval_methods': retrieval,
            'latency_s': round(time.perf_counter() - started, 3),
            'run_date': case_start.date().isoformat(), 'time_rebase': executor.rebase.describe(), 'virtual_clock': clock.describe(),
            'synthetic_identities': {'SENSOR_2': SENSOR_2_DEVICE}}


def projected_messages(capture: dict) -> list[dict]:
    """Chronological transcript for MultiTurnSample: Human, then per executed call AI(tool_call)+Tool, then AI(answer)."""
    messages = []
    for turn in capture['turns']:
        messages.append({'role': 'user', 'content': turn['user']})
        for event in turn['trace'] or []:
            calls = executed_calls([event])
            if not calls:
                continue
            call = calls[0]
            messages.append({'role': 'assistant', 'content': '', 'tool_calls': [{'name': call['name'], 'args': call['args']}]})
            output = event.get('output_data', event.get('response'))
            messages.append({'role': 'tool', 'content': json.dumps({'status': event.get('status'), 'output': output},
                                                                   ensure_ascii=False, default=str)})
        if turn['response'] is not None:
            messages.append({'role': 'assistant', 'content': turn['response']})
    return messages
