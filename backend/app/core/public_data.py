"""Credential redaction at data export boundaries, including embedded JSON."""
import json
import re

VERSION = 'public-data-v1'
MARKER = '[REDACTED]'

def private_key(key):
    name = re.sub(r'([a-z0-9])([A-Z])',r'\1_\2',str(key))
    name = re.sub(r'[^a-z0-9]+', '_', name.casefold())
    if name in {'next_page_token','page_token','continuation_token'}:
        return False  # Pagination cursors are data, never authentication grants.
    return (name in {'token', 'apikey', 'authorization', 'cookie', 'set_cookie'}
            or name.endswith('_token') or name.startswith('token_') and name not in {'token_usage', 'token_count'}
            or any(word in name for word in ('password', 'secret', 'api_key', 'private_key', 'credential', 'access_token', 'refresh_token', 'authorization')))

_PAIR = re.compile(r'("(?P<key>[^"\n]+)"\s*:\s*)("(?:\\.|[^"\\])*"|true|false|null|-?\d+(?:\.\d+)?)')
_BEARER = re.compile(r'\bBearer\s+[A-Za-z0-9._~+/=-]+', re.I)

def redact(value):
    if isinstance(value, dict):
        return {k: MARKER if private_key(k) else redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, (dict, list)):
            return json.dumps(redact(parsed), ensure_ascii=False, default=str)
        if isinstance(parsed,str) and parsed != value:
            return json.dumps(redact(parsed),ensure_ascii=False)
        value = _PAIR.sub(lambda m: m[1] + json.dumps(MARKER) if private_key(m['key']) else m[0], value)
        return _BEARER.sub('Bearer ' + MARKER, value)
    return value
