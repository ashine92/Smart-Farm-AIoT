"""Verify the final raw-key/baseline contract against ThingsBoard, without a model or RPC."""
import asyncio
import json
from pathlib import Path
import time
from uuid import uuid4

from sqlalchemy import select
from app.core.database import get_session_context, engine
from app.core.permissions import ROLE_PERMISSIONS
from app.core.turn_trace import trace_sink
from app.models.device import Device
from app.models.farm import Farm
from app.mcp.core.context import ToolExecutionContext, current_tool_context, current_tool_call_id
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.services.pump_sources import freeze_history_window
from scripts.benchmark_qwen_chat_latency import find_subject


async def main():
    engine.echo = False
    user_id, role, _, source = await find_subject()
    if role != 'ADMIN': raise RuntimeError('Existing diagnostic ADMIN required')
    async with get_session_context() as db:
        farm = (await db.execute(select(Farm).where(Farm.name == 'Nông trại Dứa HCM'))).scalars().one()
        device = (await db.execute(select(Device).where(Device.farm_id == farm.id, Device.name == 'DATA'))).scalars().one()
    request = str(uuid4())
    ctx = ToolExecutionContext(user_id=user_id, user_role=role, permissions=ROLE_PERMISSIONS[role],
                               allowed_farm_ids={farm.id}, active_farm_id=farm.id, request_id=request)
    events = []
    def capture(phase, **fields):
        events.append({'event_id': f'{request}:ev:{len(events)+1}', 'request_id': request, 'phase': phase, **fields})
    context_token = current_tool_context.set(ctx)
    call_token = current_tool_call_id.set('tc_'+request[:8]+'_1')
    trace_token = trace_sink.set(capture)
    started = time.monotonic()
    try:
        register_all_tools()
        args = freeze_history_window({'days': 7, 'farm_id': str(farm.id), 'device_id': str(device.id), 'channel_id': 'pump'})
        result = await tool_registry.execute('pump.get_history', args)
        from app.agents.knowledge_fallback import parse_tool_result
        _, data = parse_tool_result(result)
        report = {'scope': 'Final real registry/handler/ThingsBoard contract, no Qwen in this additional check',
                  'request_id': request, 'subject_resolution': source, 'arguments': args,
                  'is_error': result.isError, 'result': data, 'trace': events,
                  'total_ms': round((time.monotonic()-started)*1000, 3),
                  'control_called': False, 'approval_called': False}
        Path('reports/pump_history_final_registry_readonly.json').write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'is_error': result.isError, 'status': data.get('status'),
                          'queries': (data.get('provenance') or {}).get('query_count'),
                          'samples': data.get('sample_count'), 'keys': data.get('telemetry_keys'),
                          'total_ms': report['total_ms']}))
        if result.isError: raise RuntimeError('Real read failed; inspect sanitized report')
    finally:
        trace_sink.reset(trace_token)
        current_tool_call_id.reset(call_token)
        current_tool_context.reset(context_token)


if __name__ == '__main__': asyncio.run(main())
