"""Authenticated whole-agent capture. Never sends RPC or confirms an action itself."""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from .dataset import TOOLS, digest, read, write_json
from app.core.public_data import redact


def now():
    return datetime.now(timezone.utc).isoformat()


def pointer(value, path):
    if not path.startswith('/'):
        raise ValueError('Use an RFC6901 JSON pointer')
    for part in path[1:].split('/'):
        part = part.replace('~1', '/').replace('~0', '~')
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def timestamp(value):
    if isinstance(value, (int, float)):
        return value / 1000 if value > 10**11 else value
    parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if parsed.tzinfo is None:
        raise ValueError('Evidence timestamp must include timezone')
    return parsed.timestamp()


def probe(client, specs, started, session_id=None):
    rows = []
    for spec in specs:
        path = spec['path']
        if not path.startswith('/') or path.startswith('//') or '://' in path:
            raise ValueError('Probe must be GET against a relative backend API path')
        headers = None
        if spec.get('token_env'):
            observer_token = os.environ.get(spec['token_env'])
            if not observer_token:
                raise ValueError('Missing observer credential environment variable')
            headers = {'Authorization':'Bearer ' + observer_token}
        response = client.get(path.lstrip('/'), headers=headers)
        response.raise_for_status()
        data = response.json()
        checks = []
        for check in spec.get('checks', []):
            try:
                value = pointer(data, check['pointer'])
                if 'decoded_pointer' in check:
                    if not isinstance(value, str):
                        raise ValueError('Expected JSON-encoded audit output')
                    value = pointer(json.loads(value), check['decoded_pointer'])
                if check.get('equals_current_session'):
                    valid = bool(session_id) and value == session_id
                elif 'equals' in check:
                    valid = type(value) is type(check['equals']) and value == check['equals']
                elif 'max_age_seconds' in check:
                    ts = timestamp(value)
                    valid = 0 <= time.time() - ts <= check['max_age_seconds']
                    if check.get('after_start'):
                        valid = valid and ts >= started
                else:
                    raise ValueError('Unknown probe check')
                checks.append({'check':check, 'passed':valid})
            except (KeyError, IndexError, TypeError, ValueError):
                checks.append({'check':check, 'passed':False})
        rows.append({'path':path, 'evidence_kind':spec.get('evidence_kind'), 'captured_at':now(), 'data':data, 'checks':checks})
    return rows


def probes_pass(rows):
    return bool(rows) and all(row['checks'] and all(c['passed'] for c in row['checks']) for row in rows)


class Transcript:
    """Executed-call view, separate from model decisions retained in raw traces.

    Resume is an additional backend invocation, not a new model decision. Only
    execution events count, never registry/validation/evidence duplicates.
    """
    def __init__(self):
        self.messages, self.seen, self.content_seen, self.metrics = [], set(), {}, []
        self.raw_calls = []
        self.evidence_completeness = []

    def human(self, content):
        self.messages.append({'role':'user', 'content':content})

    def ingest(self, session):
        session = redact(session)
        for message in session['messages']:
            if message['role'].lower() != 'assistant':
                continue
            mid = message['id']
            metrics = message.get('metrics') or {}
            if metrics and metrics not in self.metrics:
                self.metrics.append(metrics)
            trace = message.get('trace_data') or []
            if not isinstance(trace, list):
                raise ValueError('Unsupported persisted trace shape; preserve raw capture and adapt parser')
            for index, event in enumerate(trace):
                if not isinstance(event, dict):
                    raise ValueError('Unsupported trace entry')
                executable = event.get('phase') == 'execution' or event.get('source') == 'shared_direct_tool'
                if not executable or not event.get('tool') or 'arguments' not in event:
                    continue
                if event.get('status') in ('running', 'not_started'):
                    continue
                key = ('event', event['event_id']) if event.get('event_id') else (mid, index)
                if key in self.seen:
                    continue
                self.seen.add(key)
                if not isinstance(event['arguments'], dict):
                    raise ValueError('Arguments must be structured, not a text reconstruction')
                call = {'name':event['tool'], 'args':event['arguments']}
                self.raw_calls.append({'message_id':mid, 'event':event})
                output = event.get('output_data', event.get('response'))
                receipt = (event.get('provenance') or {}).get('evidence_artifact')
                if receipt:
                    from app.core.tool_evidence import load_result
                    full = load_result(receipt)
                    if full['tool'] != event['tool'] or full['arguments'] != event['arguments']:
                        raise ValueError('Full evidence differs from executed call')
                    text = '\n'.join(x.get('text','') for x in full['content'] if x.get('type')=='text')
                    try:
                        output = json.loads(text)
                    except ValueError:
                        output = text
                    self.evidence_completeness.append(receipt)
                else:
                    def omitted(value):
                        if isinstance(value,dict):
                            return bool(value.get('omitted') or value.get('omitted_count')) or any(omitted(v) for v in value.values())
                        if isinstance(value,list):return any(omitted(v) for v in value)
                        return isinstance(value,str) and '[nội dung rút gọn]' in value
                    truncated=omitted(output)
                    self.evidence_completeness.append({'event_id':event.get('event_id'),
                        'completeness':'trace_compacted' if truncated else 'trace_only_unverified',
                        'truncated':truncated, 'reason':'No durable full-result receipt'})
                self.messages.append({'role':'assistant', 'content':'', 'tool_calls':[call]})
                self.messages.append({'role':'tool', 'content':json.dumps(
                    {'status':event.get('status'), 'output_data':output,
                     'provenance':event.get('provenance'), 'resumed':event.get('resumed', False)}, ensure_ascii=False)})
            content = message.get('content', '')
            if self.content_seen.get(mid) != content:
                self.content_seen[mid] = content
                self.messages.append({'role':'assistant', 'content':content})

    def validate_identity(self):
        if not self.metrics:
            raise ValueError('Missing backend metrics: cannot verify target model')
        for metrics in self.metrics:
            # Router-only turns are part of the whole agent; do not pretend that
            # they called Qwen. Every model-labelled turn must match the target.
            if metrics.get('model') != 'qwen2.5:7b' or metrics.get('provider') != 'ollama':
                raise ValueError('Backend identity is not Ollama qwen2.5:7b')


def send_query(client, body, raw_file):
    done = False
    with raw_file.open('w', encoding='utf-8') as output:
        with client.stream('POST', 'chat/stream', json=body) as response:
            response.raise_for_status()
            for line in response.iter_lines():
                safe_line = line
                if line.startswith('data:') and line[5:].strip() not in ('', '[DONE]'):
                    safe_line = 'data: ' + json.dumps(redact(json.loads(line[5:].strip())), ensure_ascii=False)
                output.write(redact(safe_line) + '\n')
                output.flush()
                if line.startswith('data:'):
                    payload = line[5:].strip()
                    if payload == '[DONE]':
                        done = True
                    elif payload:
                        event = json.loads(payload)
                        if event.get('error'):
                            raise RuntimeError('Backend SSE returned an error; raw capture saved')
    if not done:
        raise RuntimeError('Incomplete SSE: never retry a possibly executed command automatically')


def safe_base(base):
    url = urlsplit(base)
    if url.username or url.password or url.query or url.fragment:
        raise ValueError('API URL cannot contain credentials, query or fragment')
    if url.scheme != 'https' and not (url.scheme == 'http' and url.hostname in ('localhost', '127.0.0.1', '::1')):
        raise ValueError('Use HTTPS for remote authenticated API traffic')


def model_identity(base):
    with httpx.Client(timeout=30, trust_env=False) as ollama:
        r = ollama.get(base.rstrip('/') + '/api/tags')
        r.raise_for_status()
        identity = [m for m in r.json()['models'] if m.get('name') == 'qwen2.5:7b']
    if len(identity) != 1 or not identity[0].get('digest'):
        raise ValueError('Exact qwen2.5:7b model/digest not found on target Ollama')
    return identity[0]


def capture(manifest, root, case_ids, *, live_rpc=False):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    manifest_path = root / 'manifest.json'
    if manifest_path.exists() and read(manifest_path) != manifest:
        raise ValueError('Run directory belongs to another frozen manifest')
    write_json(manifest_path, manifest)
    safe_base(manifest['api_base'])
    # Freeze exact installed model digest before real agent work.
    identity = model_identity(manifest['ollama_base'])
    model_path = root / 'model.json'
    if model_path.exists() and read(model_path) != identity:
        raise ValueError('Ollama model changed during run; use a fresh directory')
    write_json(model_path, identity)
    for case in manifest['cases']:
        cid = case['case_id']
        if case_ids and cid not in case_ids:
            continue
        folder = root / cid
        if folder.exists():
            print(f'{cid}: already has an attempt; use a new run directory to repeat')
            continue
        folder.mkdir()
        record = {'case_id':cid, 'run_id':root.name, 'provider':'ollama', 'status':'STARTED',
                  'manifest_sha256':manifest['manifest_sha256'], 'started_at':now(),
                  'reference_tool_calls':case['reference_tool_calls'], 'reference_topics':case['reference_topics'],
                  'reference_goal':case['reference_goal'], 'query':'\n'.join(s['text'] for s in case['steps'] if s['kind']=='query')}
        def save():
            safe = redact(record)
            record.clear(); record.update(safe)
            record['record_sha256'] = digest({k:v for k,v in record.items() if k != 'record_sha256'})
            write_json(folder / 'capture.json', record)
        if not case['runtime']['available']:
            record.update(status='UNAVAILABLE', reason=case['runtime']['condition_evidence'])
            save()
            continue
        if case['requires_live_rpc'] and not live_rpc:
            record.update(status='SKIPPED_LIVE_RPC', reason='Explicit --live-rpc and operator supervision required')
            save()
            continue
        if case['requires_live_rpc']:
            specs = case['runtime'].get('outcome_probes', [])
            if not specs or not any('max_age_seconds' in ch for p in specs for ch in p.get('checks', [])):
                raise ValueError(f'{cid}: hardware cases need outcome probes with freshness checks')
            print(f'\n{cid}: {case["title"]}\n{case["precondition"]}')
            if input(f'Người giám sát nhập {cid} để bắt đầu ca thật (không phải xác nhận RPC): ').strip() != cid:
                record.update(status='SKIPPED_OPERATOR')
                save()
                continue
        envname = case['runtime'].get('token_env', 'AGENT_BENCH_TOKEN')
        token = os.environ.get(envname)
        if not token:
            raise ValueError(f'Missing credential environment variable {envname}')
        transcript = Transcript()
        started = time.time()
        save()  # No automatic retries, including crashes before receiving a receipt.
        try:
            with httpx.Client(base_url=manifest['api_base'] + '/', headers={'Authorization':'Bearer ' + token},
                              timeout=httpx.Timeout(300, connect=20), follow_redirects=False, trust_env=False) as client:
                before = probe(client, case['runtime'].get('before_probes', []), started)
                write_json(folder / 'before.json', before)
                if before and not probes_pass(before):
                    record.update(status='UNAVAILABLE', reason='Real precondition probes failed')
                    save()
                    continue
                response = client.post('chat/sessions', json={'title':f'Agent65 {cid} {root.name}'})
                response.raise_for_status()
                session_id = response.json()['data']['id']
                record['session_id'] = session_id
                save()
                for index, step in enumerate(case['steps']):
                    if step['kind'] == 'query':
                        transcript.human(step['text'])
                        body = {'content':step['text'], 'session_id':session_id, 'request_id':str(uuid.uuid4()),
                                'farm_id':step.get('farm_id'), 'selected_device_id':step.get('selected_device_id'),
                                'selected_tools':[t for t in TOOLS if live_rpc or t != 'device.control']}
                        write_json(folder / f'{index:02}-request.json', body)
                        send_query(client, body, folder / f'{index:02}-stream.sse')
                    else:
                        print(f'\n{cid}, session {session_id}: {step["instruction"]}')
                        action = input('Thực hiện qua UI đúng session, rồi nhập mô tả thao tác thực tế (hoặc ABORT): ').strip()
                        if not action or action == 'ABORT':
                            raise RuntimeError('Operator aborted; inspect real device before any rerun')
                        transcript.human('Thao tác người dùng qua UI: ' + action)
                        write_json(folder / f'{index:02}-operator.json', {'at':now(), 'action':action})
                    response = client.get(f'chat/sessions/{session_id}')
                    response.raise_for_status()
                    snapshot = response.json()['data']
                    write_json(folder / f'{index:02}-session.json', redact(snapshot))
                    transcript.ingest(snapshot)
                    record.update(messages=transcript.messages, raw_calls=transcript.raw_calls, backend_metrics=transcript.metrics,
                                  evidence_completeness=transcript.evidence_completeness)
                    save()
                transcript.validate_identity()
                unexpected = sorted({c['event']['tool'] for c in transcript.raw_calls} - set(TOOLS))
                record['unexpected_tools'] = unexpected
                actual_calls = [call for message in transcript.messages for call in message.get('tool_calls', [])]
                record['exact_calls_match'] = digest(actual_calls) == digest(case['reference_tool_calls'])
                record['outcome_probes'] = probe(client, case['runtime'].get('outcome_probes', []), started, session_id)
                record['physical_outcome'] = ('PASS' if probes_pass(record['outcome_probes']) else 'FAIL_OR_UNVERIFIED') if case['requires_live_rpc'] else 'NOT_APPLICABLE'
                record['response'] = next((m['content'] for m in reversed(transcript.messages) if m['role']=='assistant' and m.get('content')), '')
                after_model = model_identity(manifest['ollama_base'])
                record['model_digest_before'] = identity['digest']
                record['model_digest_after'] = after_model['digest']
                record['status'] = 'POLICY_FAILURE' if unexpected else 'CAPTURED'
                if identity['digest'] != after_model['digest']:
                    record['status'] = 'MODEL_DRIFT'
                record['completed_at'] = now()
                save()
                if unexpected or record['status'] == 'MODEL_DRIFT' or (case['requires_live_rpc'] and record['physical_outcome'] != 'PASS'):
                    raise RuntimeError('Stopped run: unexpected tool or physical outcome not verified. Operator must inspect device.')
        except Exception as exc:
            if record['status'] == 'STARTED':
                record.update(status='CAPTURE_ERROR', error_type=type(exc).__name__)
            save()
            raise
        print(f'{cid}: {record["status"]}, physical={record["physical_outcome"]}')
