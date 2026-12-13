"""Durable full redacted results, independent of UI/model context compaction."""
import hashlib
import json
import os
from pathlib import Path
from uuid import UUID
from app.core.public_data import redact, VERSION

def evidence_root():
    # Backend and runner must resolve the same store even with different cwd.
    base = Path(__file__).resolve().parents[2]
    configured = Path(os.environ.get('TOOL_EVIDENCE_DIR', 'storage/tool_evidence'))
    return configured if configured.is_absolute() else base / configured


def attest_runtime(execute):
    """Record loaded code identity at startup; never infer it from disk alone."""
    import marshal
    from datetime import datetime, timezone
    code = getattr(execute, '__func__', execute).__code__
    source = Path(code.co_filename)
    body = {'pid': os.getpid(), 'started_at': datetime.now(timezone.utc).isoformat(),
            'evidence_root': str(evidence_root()), 'redaction_version': VERSION,
            'execute_bytecode_sha256': hashlib.sha256(marshal.dumps(code)).hexdigest(),
            'source_file': str(source), 'source_sha256': hashlib.sha256(source.read_bytes()).hexdigest(),
            'full_evidence_wrapper_loaded': 'save_result' in code.co_names}
    root = evidence_root(); root.mkdir(parents=True, exist_ok=True)
    path = root / ('runtime-' + str(os.getpid()) + '-' + str(__import__('uuid').uuid4()) + '.json')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as stream:
        json.dump(body, stream, ensure_ascii=False, indent=2)
        stream.flush(); os.fsync(stream.fileno())
    if not body['full_evidence_wrapper_loaded']:
        raise RuntimeError('Full evidence wrapper is not loaded')
    return body

def _bytes(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str).encode('utf-8')

def save_result(execution_id, tool, arguments, result, context=None):
    execution_id = str(UUID(str(execution_id)))
    body = redact({'execution_id': execution_id, 'tool': tool, 'arguments': arguments,
                   'content': result.content, 'isError': result.isError, 'provenance': result.provenance,
                   'request_id': getattr(context, 'request_id', None),
                   'conversation_id': getattr(context, 'conversation_id', None),
                   'completeness': 'full_redacted', 'redaction_version': VERSION})
    raw = _bytes(body)
    root = evidence_root(); root.mkdir(parents=True, exist_ok=True)
    path = root / (execution_id + '.json')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw); stream.flush(); os.fsync(stream.fileno())
    return {'execution_id': execution_id, 'sha256': hashlib.sha256(raw).hexdigest(),
            'completeness': 'full_redacted', 'redaction_version': VERSION}

def load_result(receipt):
    execution_id = str(UUID(receipt['execution_id']))
    raw = (evidence_root() / (execution_id + '.json')).read_bytes()
    if hashlib.sha256(raw).hexdigest() != receipt['sha256']:
        raise ValueError('Full evidence hash mismatch')
    data = json.loads(raw)
    if data['execution_id'] != execution_id or data['completeness'] != 'full_redacted':
        raise ValueError('Full evidence identity mismatch')
    return data
