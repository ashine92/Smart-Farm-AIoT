"""Partial answer instead of a hollow one (2026-12-21, owner decision 2).

When generation fails or the validator rejects every statement for a part, the turn used to publish only
"- Chưa có bằng chứng để xác minh: <câu hỏi>". Now the answer keeps:
  * the verified facts the turn relied on, rendered by the deterministic tool renderers (this turn's results,
    or the recent-turn results a follow-up was answered from) when the answer does not already show them;
  * for each unresolved part, why it is unresolved: no approved document (knowledge base served no_results),
    a failed lookup (tool error — never presented as "no document"), or no statement passed the evidence check.
Nothing is generated here and no validator is relaxed: only verified tool output and fixed wording are added.
"""
from __future__ import annotations

import re

HOLLOW_LINE = re.compile(r'^- Chưa có bằng chứng để xác minh: (?P<q>.+?)\.?\s*$', re.M)
_UNAVAILABLE_PREFIX = 'Đã truy xuất nội dung tài liệu, nhưng bước tổng hợp chưa hoàn tất'
NO_DOC = 'chưa có tài liệu đã duyệt trong kho tri thức về nội dung này, nên chưa đưa ra khuyến nghị'
LOOKUP_ERROR = 'tra cứu tài liệu không thực hiện được (lỗi công cụ), đây không phải kết luận rằng tài liệu không có'
UNCHECKED = 'chưa có câu trả lời nào vượt qua kiểm tra căn cứ (trích dẫn, số liệu, đơn vị), nên không phát hành phần này'
_DATA_TOOLS = ('weather.get_current', 'weather.get_forecast', 'database.query_sensors', 'database.get_devices',
               'database.get_alarms', 'pump.get_history', 'irrigation.analyze_need', 'farm.get')
_MARK = '### Dữ kiện đã xác minh'


def knowledge_status(results) -> str | None:
    """'no_results' when the knowledge base answered with no document, 'error' when the lookup failed."""
    from app.agents.qwen_loop import parse_tool_result
    status = None
    for name, _args, result in results or ():
        if name != 'knowledge.search':
            continue
        try:
            payload = parse_tool_result(result)[1]
        except Exception:
            payload = None
        # The payload decides: a served empty knowledge base can reach the loop flagged as an error result.
        if isinstance(payload, dict) and not payload.get('error_code') and (
                payload.get('status') == 'no_results'
                or (payload.get('status') != 'error' and not payload.get('documents') and not payload.get('evidence'))):
            status = 'no_results'
        elif getattr(result, 'isError', False) or (isinstance(payload, dict) and
                                                    (payload.get('error_code') or payload.get('status') == 'error')):
            status = status or 'error'
    return status


def _render(name, output):
    from app.agents.operational_results import render_operation
    from app.agents.shared_orchestrator import format_simple_operational_tool_response
    from app.mcp.core.types import MCPToolResult
    try:
        result = MCPToolResult.json_result(output)
        return render_operation(name, result) or format_simple_operational_tool_response(name, output, '', [])
    except Exception:
        return None


def verified_facts(turn, text: str) -> str | None:
    shown = text or ''
    current = [(n, r) for n, _a, r in getattr(turn, 'results', []) or [] if n in _DATA_TOOLS and not r.isError]
    blocks = []
    if current:
        from app.agents.qwen_loop import parse_tool_result
        for name, result in current:
            block = _render(name, parse_tool_result(result)[1])
            if block and block.strip()[:60] not in shown:
                blocks.append(block.strip())
    else:
        for entry in (getattr(turn, '_prior_results', None) or {}).values():
            if entry.get('tool') in _DATA_TOOLS and entry.get('output') is not None:
                block = _render(entry['tool'], entry['output'])
                if block and block.strip()[:60] not in shown:
                    blocks.append(block.strip())
    if not blocks:
        return None
    note = ('Các dữ kiện dưới đây lấy nguyên từ kết quả công cụ đã truy vấn'
            + ('' if current else ' ở lượt trước') + '; chưa phải kết luận cho câu hỏi.')
    return '\n\n'.join([_MARK, note, *blocks[:4]])


def apply_partial_fallback(turn, text):
    if not isinstance(text, str) or (not HOLLOW_LINE.search(text) and _UNAVAILABLE_PREFIX not in text):
        return text
    if _MARK in text or 'Chưa kết luận được:' in text:
        return text
    status = knowledge_status(getattr(turn, 'results', []))
    reason = NO_DOC if status == 'no_results' else LOOKUP_ERROR if status == 'error' else UNCHECKED
    # The synthesis-error notice (UNAVAILABLE) already says it is a synthesis error, not missing documents; it is
    # kept as written and only the verified facts are added.
    body = HOLLOW_LINE.sub(lambda m: f'- Chưa kết luận được: “{m["q"].strip()}” — {reason}.', text)
    if status == 'no_results' and _UNAVAILABLE_PREFIX in body:
        # That notice says documents were retrieved; with an empty knowledge base it would be false.
        start = body.index(_UNAVAILABLE_PREFIX)
        end = body.find('\n', start)
        end = len(body) if end < 0 else end
        body = body[:start] + f'Chưa kết luận được phần cần tài liệu — {NO_DOC}.' + body[end:]
    facts = verified_facts(turn, body)
    try:
        turn.trace('partial_fallback', status='applied', tool_access=False, knowledge_status=status,
                   added_verified_facts=bool(facts))
    except Exception:
        pass
    return '\n\n'.join(x for x in (body.strip(), facts) if x)
