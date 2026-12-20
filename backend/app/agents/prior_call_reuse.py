"""Reuse a read-only tool result from an earlier turn of the same conversation.

A follow-up question ("Vậy cây có thiếu nước không?") often makes the model propose
exactly the call the previous turn already executed. Re-running it adds latency and a
second identical observation without new information. This module offers the earlier
result instead, under narrow conditions:

* only completed executions recorded in the conversation's own assistant trace_data;
* matched by the same canonical call fingerprint (tool name + normalized args, which
  include the farm scope), so another farm, window or station is never reused;
* read-only tools only: nothing with side effects or confirmation, and no document or
  web search (their result depends on the free-text query and feeds synthesis);
* the recorded output must be complete: any compaction marker means re-execute;
* the current turn must not ask for fresh data ("kiểm tra lại", "mới nhất", "bây giờ" ...);
* only the most recent assistant turns are considered.

Tool output is still treated as untrusted data and goes through the same observe()
path as an executed result. Nothing here grants permission or changes scope.
"""
from __future__ import annotations

from typing import Any

from app.agents.action_contract import words

MAX_PRIOR_ASSISTANT_TURNS = 3
EXCLUDED_TOOLS = frozenset({'knowledge.search', 'web.search'})
_FRESH_CUES = (
    'kiem tra lai', 'doc lai', 'chay lai', 'tinh lai', 'goi lai', 'lay lai', 'cap nhat', 'moi nhat',
    'lan nua', 'refresh', 'again', 'latest',
)
# Present-time words ask for a fresh reading only when the clause asks for data. In "bón phân ngay
# bây giờ được không?" they date the action being evaluated; freshness is then the TTL's job (A2.2,
# approved 2026-12-19). Corrections ("tôi gõ nhầm ...") always invalidate earlier results.
_PRESENT_TIME_CUES = ('hien gio', 'bay gio', 'luc nay', 'ngay luc nay', 'vua moi', 'right now')
_ERROR_STATUSES = {'error', 'failed', 'fail', 'timeout', 'blocked', 'pending', 'pending_confirmation', 'waiting_user',
                   'clarification_required', 'missing_fields', 'no_results', 'below_threshold', 'retrieval_error',
                   'not_found', 'skipped'}
_COMPACTION_MARK = '[nội dung rút gọn]'


def wants_fresh_data(text: str) -> bool:
    from app.agents.tool_necessity import classify_part_intent, corrects_information
    q = words(text or '')
    if any(c in q for c in _FRESH_CUES) or corrects_information(text):
        return True
    return any(c in q for c in _PRESENT_TIME_CUES) and classify_part_intent(text) in {'other', 'data'}


def is_complete_output(value: Any, depth: int = 0) -> bool:
    """False when compact() left any trace of omitted rows, depth cut or a truncated string."""
    if depth > 12:
        return False
    if isinstance(value, dict):
        if value.get('omitted') is True or 'omitted_count' in value:
            return False
        return all(is_complete_output(v, depth + 1) for v in value.values())
    if isinstance(value, list):
        return all(is_complete_output(v, depth + 1) for v in value)
    if isinstance(value, str):
        return _COMPACTION_MARK not in value
    return True


def _get(message: Any, key: str, default: Any = None) -> Any:
    if isinstance(message, dict):
        return message.get(key, default)
    return getattr(message, key, default)


def collect_prior_results(history: list | None, *, is_reusable_tool) -> dict[str, dict[str, Any]]:
    """Map call fingerprint -> latest verified prior execution of a reusable read-only tool."""
    assistants = []
    for message in history or []:
        role = _get(message, 'role', '')
        role = str(getattr(role, 'value', role) or '').strip().lower()
        trace = _get(message, 'trace_data')
        if role == 'assistant' and isinstance(trace, list) and trace:
            assistants.append(trace)
    found: dict[str, dict[str, Any]] = {}
    for trace in assistants[-MAX_PRIOR_ASSISTANT_TURNS:]:
        fingerprints = {e.get('tool_call_id'): e.get('fingerprint') for e in trace
                        if isinstance(e, dict) and e.get('phase') == 'validation' and e.get('status') == 'accepted'
                        and e.get('tool_call_id') and e.get('fingerprint')}
        for event in trace:
            if not isinstance(event, dict) or event.get('phase') != 'execution' or event.get('status') != 'returned':
                continue
            name, key = event.get('tool'), fingerprints.get(event.get('tool_call_id'))
            output = event.get('output_data')
            if not name or not key or name in EXCLUDED_TOOLS or not is_reusable_tool(name):
                continue
            if output in (None, '', [], {}) or not is_complete_output(output):
                continue
            if isinstance(output, dict) and (output.get('isError') or output.get('error')
                                             or str(output.get('status') or '').strip().lower() in _ERROR_STATUSES):
                continue
            provenance = event.get('provenance') if isinstance(event.get('provenance'), dict) else {}
            if str(provenance.get('status') or '').strip().lower() in _ERROR_STATUSES:
                continue
            found[key] = {'tool': name, 'arguments': event.get('arguments') or {}, 'output': output,
                          'provenance': provenance, 'origin_request_id': event.get('request_id'),
                          'origin_tool_call_id': event.get('tool_call_id'),
                          'retrieved_at': event.get('retrieved_at'),
                          'reuse_key': reuse_key(name, event.get('arguments') or {}),
                          # 2026-12-20 (DS13): sampled rows + digest of a long series; never replayed as the full result.
                          'sampled': bool(event.get('output_sampled')), 'digest': event.get('sensor_digest')}
    return found


# Absolute window bounds are derived from the relative window (days/hours) at call time, so two
# calls for the same window an hour apart differ only in them. They are not part of the goal.
_VOLATILE_ARGS = frozenset({'start_ts', 'end_ts'})


def reuse_key(tool: str, arguments: dict[str, Any]) -> str:
    import json
    stable = {k: v for k, v in sorted((arguments or {}).items()) if k not in _VOLATILE_ARGS}
    return tool + ':' + json.dumps(stable, sort_keys=True, ensure_ascii=False, default=str)
