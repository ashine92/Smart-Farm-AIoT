"""Redacted judge I/O and structured outputs; never hidden reasoning."""
import contextvars
import json
import os
from pathlib import Path
from app.core.public_data import redact

scope = contextvars.ContextVar('judge_audit_scope', default=None)

def append(kind, data):
    current = scope.get()
    if not current:
        return
    folder = Path(current['folder']); folder.mkdir(parents=True, exist_ok=True)
    record = redact({**{k:v for k,v in current.items() if k != 'folder'}, **data})
    fd = os.open(folder / (kind + '.jsonl'), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(fd, 'a', encoding='utf-8') as stream:
        stream.write(json.dumps(record, ensure_ascii=False, default=str) + '\n')
        stream.flush(); os.fsync(stream.fileno())

def structured(content):
    try:
        data = json.loads(content)
    except (TypeError, ValueError):
        return {'parse_status': 'invalid_json'}
    allowed = {'topics', 'classifications', 'refused_to_answer', 'user_goal', 'end_state',
               'verdict', 'attributed', 'statements', 'noncommittal', 'questions'}
    def without_reasoning(value):
        if isinstance(value,dict):
            return {k:without_reasoning(v) for k,v in value.items() if k.casefold() not in
                    {'chain_of_thought','analysis','reasoning','reasoning_content','reason','rationale'}}
        if isinstance(value,list):return [without_reasoning(v) for v in value]
        return value
    return redact(without_reasoning({k:v for k,v in data.items() if k in allowed})) if isinstance(data,dict) else {'parse_status':'non_object'}
