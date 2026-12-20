"""Knowledge passages retrieved in earlier turns of the same conversation (A1.1 / C1.2, 2026-12-19).

A follow-up that compares or concludes over information the conversation already retrieved
("So sánh hai thông tin đó ...") is answered from those passages instead of searching again.
Only completed knowledge.search executions recorded in this conversation's own assistant
trace_data are used, from the most recent assistant turns, with their documents as returned.
They are cited like any other source and pass the same statement validation.
"""
from __future__ import annotations

from typing import Any

MAX_PRIOR_ASSISTANT_TURNS = 3


def _get(message: Any, key: str, default: Any = None) -> Any:
    if isinstance(message, dict):
        return message.get(key, default)
    return getattr(message, key, default)


def collect_prior_knowledge_results(history: list | None) -> list[dict[str, Any]]:
    traces = []
    for message in history or []:
        role = _get(message, 'role', '')
        role = str(getattr(role, 'value', role) or '').strip().lower()
        trace = _get(message, 'trace_data')
        if role == 'assistant' and isinstance(trace, list) and trace:
            traces.append(trace)
    found = []
    for trace in traces[-MAX_PRIOR_ASSISTANT_TURNS:]:
        for event in trace:
            if not isinstance(event, dict) or event.get('phase') != 'execution' or event.get('status') != 'returned':
                continue
            if event.get('tool') != 'knowledge.search':
                continue
            output = event.get('output_data')
            documents = (output.get('documents') or output.get('evidence')) if isinstance(output, dict) else None
            if not isinstance(documents, list) or not documents:
                continue
            found.append({'tool': 'knowledge.search', 'arguments': event.get('arguments') or {}, 'output': output,
                          'origin_request_id': event.get('request_id'), 'origin_tool_call_id': event.get('tool_call_id')})
    return found
