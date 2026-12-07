"""Audit the current catalog and exercise an explicit set of read-only tools.

Run inside the backend container. Never executes mutations or guesses external inputs.
Uses a short-lived, in-memory token for the selected real admin; never persists it.
"""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from sqlalchemy import select
from app.core.database import get_session_context
from app.core.permissions import ROLE_PERMISSIONS
from app.core.security import create_access_token
from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.tool_registry import tool_registry
from app.mcp.tools import register_all_tools
from app.models.farm import Farm
from app.models.knowledge import KnowledgeDocument
from app.models.user import User
from app.models.enums import EmbeddingStatus


def redact(value):
    """Tool text blocks can contain serialized JSON with nested device credentials."""
    if isinstance(value, dict):
        return {key: '[REDACTED]' if any(term in key.lower() for term in
                ('token', 'password', 'secret', 'authorization', 'api_key', 'apikey')) else redact(item)
                for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return value
        if isinstance(parsed, (dict, list)):
            return json.dumps(redact(parsed), ensure_ascii=False)
    return value


async def run(args):
    async with get_session_context() as db:
        user = (await db.execute(select(User).where(
            User.username == args.username, User.role == 'ADMIN', User.is_active.is_(True),
        ))).scalar_one()
        farm = (await db.execute(select(Farm.id, Farm.name).where(Farm.id == args.farm_id))).one()
        doc_id = await db.scalar(select(KnowledgeDocument.id).where(
            KnowledgeDocument.is_active.is_(True), KnowledgeDocument.approval_status == 'APPROVED',
            KnowledgeDocument.publication_status == 'PUBLISHED',
            KnowledgeDocument.embedding_status == EmbeddingStatus.COMPLETED,
        ).order_by(KnowledgeDocument.id).limit(1))
        uid, role = user.id, user.role

    register_all_tools()
    context = ToolExecutionContext(user_id=uid, user_role=role, permissions=ROLE_PERMISSIONS[role],
                                   active_farm_id=farm.id, allowed_farm_ids={farm.id})
    snapshot = await tool_registry.get_catalog_snapshot(context=context)
    fid = str(farm.id)
    inputs = {
        'database.query_sensors': {'farm_id': fid, 'hours': 24},
        'database.get_devices': {'farm_id': fid},
        'database.get_alarms': {'farm_id': fid},
        'pump.get_history': {'farm_id': fid, 'days': 7},
        'weather.get_current': {'farm_id': fid},
        'weather.get_forecast': {'farm_id': fid, 'days': 3, 'granularity': 'daily'},
        'irrigation.analyze_need': {'farm_id': fid},
        'vietgap.get_form': {'farm_id': fid, 'form_code': 'C3'},
        'vietgap.check_completeness': {'farm_id': fid},
        'knowledge.search': {'query': 'kỹ thuật tưới dứa MD2', 'limit': 3},
        'table.query': {'query': 'bảng kỹ thuật dứa MD2', 'operation': 'count'},
        'toc.query': {'query': 'VietGAP'},
        'farm.list': {}, 'farm.get': {'farm_id': fid},
        'user.list': {'limit': 5}, 'user.get': {'user_id': str(uid)},
        'notification.list': {'limit': 5, 'farm_id': fid},
        'system.search_tools': {'query': 'truy vấn cảm biến thời tiết nông trại', 'top_k': 5},
        'web.search': {'query': 'kỹ thuật tưới dứa MD2 VietGAP'},
    }
    if doc_id:
        inputs['document.get'] = {'document_id': str(doc_id), 'include_chunks': True, 'limit': 2}
    report = {'timestamp': datetime.now(timezone.utc).isoformat(), 'username': args.username,
              'farm': {'id': fid, 'name': farm.name}, 'scope': 'direct tool execution, not LLM tool selection',
              'catalog': snapshot.to_diagnostics(), 'rows': []}
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    if args.only and output.exists():
        previous = json.loads(output.read_text(encoding='utf-8'))
        if previous['username'] != args.username or previous['farm']['id'] != fid:
            raise ValueError('Cannot merge audits for different users or farms')
        report = previous
    token = create_access_token({'sub': str(uid), 'role': role}, expires_delta=timedelta(minutes=15))
    async with httpx.AsyncClient(base_url='http://127.0.0.1:8000/api/v1', timeout=40,
                                headers={'Authorization': f'Bearer {token}'}) as client:
        for name, entry in sorted(snapshot.entries.items()):
            if args.only and name not in args.only:
                continue
            tool = entry.tool
            row = {'name': name, 'source_type': entry.source_type, 'catalog_state': entry.state.value,
                   'required_parameters': tool.inputSchema.required, 'arguments': inputs.get(name),
                   'side_effect': tool.side_effect, 'requires_confirmation': tool.requires_confirmation,
                   'parameter_schema': tool.inputSchema.model_dump()}
            if entry.state.value != 'READY':
                row.update(status='UNAVAILABLE', result=entry.reason or entry.state.value)
            elif tool.side_effect or tool.requires_confirmation or tool.risk_level.value != 'L0' or name in {
                'report.generate', 'vietgap.create_draft', 'notification.mark_read', 'farm_location_update',
                'device.control', 'notification.send', 'vietgap.confirm_record',
            }:
                row.update(status='AWAITING_INPUT_AND_CONFIRMATION', result='Chưa thực thi; cần tham số thực tế và xác nhận.')
            elif name not in inputs:
                row.update(status='INPUT_REQUIRED' if tool.inputSchema.required or name == 'classify_pineapple_disease' else 'NOT_TESTED',
                           result='Chưa có đầu vào kiểm thử thực tế hoặc chưa thẩm định thao tác chỉ đọc của công cụ ngoài.')
            elif entry.source_type != 'INTERNAL':
                row.update(status='NOT_TESTED', result='Công cụ ngoài chưa có kịch bản chỉ đọc được thẩm định.')
            else:
                try:
                    response = await client.post(f'/mcp/tools/{name}/execute', json={'arguments': inputs[name], 'farm_id': fid})
                    if response.status_code != 200:
                        row.update(status='FAILED', result=f'HTTP {response.status_code}: {response.text[:800]}')
                    else:
                        data = response.json()['data']
                        row.update(status=data['status'], duration_ms=data.get('duration_ms'), result=redact(data.get('content', [])))
                        # Handler-level error states must not be called successful tests merely because isError=False.
                        for block in data.get('content', []):
                            if block.get('type') == 'text':
                                try:
                                    payload = json.loads(block['text'])
                                except (ValueError, KeyError):
                                    continue
                                if isinstance(payload, dict) and payload.get('status') in {'error', 'retrieval_error', 'failed'}:
                                    row['status'] = 'FAILED'
                                elif isinstance(payload, dict) and payload.get('status') in {'no_results', 'insufficient_evidence'}:
                                    row['status'] = 'NO_RESULTS'
                except Exception as exc:
                    row.update(status='FAILED', result=f'{type(exc).__name__}: {exc}')
            previous_row = next((item for item in report['rows'] if item['name'] == name), None)
            if previous_row:
                row['previous_attempts'] = previous_row.get('previous_attempts', []) + [
                    {key: previous_row.get(key) for key in ('arguments', 'status', 'result', 'duration_ms')}
                ]
                report['rows'][report['rows'].index(previous_row)] = row
            else:
                report['rows'].append(row)
            report['summary'] = dict(Counter(r['status'] for r in report['rows']))
            output.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
            print(json.dumps({'name': name, 'status': row['status'], 'catalog_state': row['catalog_state']}, ensure_ascii=False), flush=True)
    print(json.dumps({'summary': report['summary'], 'output': str(output)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--username', default='admin')
    parser.add_argument('--farm-id', required=True)
    parser.add_argument('--output', default='reports/admin-tool-audit.json')
    parser.add_argument('--only', nargs='+', help='Rerun selected read-only checks and preserve earlier attempts')
    asyncio.run(run(parser.parse_args()))
