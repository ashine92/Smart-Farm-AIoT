"""Answer an interpretive follow-up from evidence the conversation already holds.

Approved 2026-12-18 (DS65 phase 3, decision (a)): "Vẫn phải yêu cầu câu trả lời bám vào bằng
chứng, nhưng cho phép bằng chứng đó đến từ lượt trước."

A follow-up such as "Tại sao hệ thống lại khuyên hoãn tưới dù Dr cao hơn RAW?" asks about results
the previous turn already returned. Before this module the loop could only publish prose that
cites a source retrieved in the current turn, so it searched documents for every such question.
Here the same validated synthesis (citation, number and support checks of knowledge_synthesis)
runs over verified tool results of recent turns instead. Grounding is unchanged:

* sources are completed read-only executions recorded in this conversation's own assistant
  trace_data (prior_call_reuse.collect_prior_results), never assistant prose;
* only results within the active farm scope are used;
* every published statement must cite one of those sources and pass validate_summary;
* any part left unanswered, any rejected statement or any generation error discards the draft
  and the turn continues through the normal acquisition loop (which may search documents);
* the path is skipped when the request asks for new data, an operation, a document, or when an
  image is attached.
"""
from __future__ import annotations

import re
import time
from typing import Any

from app.agents.action_contract import words

# Requests that name a document/knowledge source need retrieval, not a re-read of tool results.
_DOCUMENT_CUES = (
    'tai lieu', 'quy trinh', 'huong dan', 'vietgap', 'tieu chuan', 'quy chuan', 'theo nguon', 'trich dan',
    'nghien cuu', 'khuyen cao cua', 'tra cuu', 'tim kiem', 'search', 'document', 'web',
)
# The user reports a new fact about the farm ("tôi vừa tưới tay 20 phút"): results computed
# before that fact are no longer sufficient for a decision, so the normal loop must re-acquire.
_NEW_FACT_RE = re.compile(r'\b(?:toi|minh|chung toi|ben toi)\s+(?:vua|da|moi|vua moi)\s+\w+')
# Asking for the detail of one record is a new read, not an interpretation of a listing.
_DETAIL_RE = re.compile(r'\b(?:xem|cho xem|mo|hien thi)\s+(?:\w+\s+){0,2}chi tiet\b')
PRIOR_SOURCE_NOTE = 'Trả lời từ kết quả công cụ đã truy vấn ở lượt trước (không truy vấn lại).'
# 2026-12-20 (DS05 review): words that judge a value against a norm ("khoảng tốt", "phù hợp", "ngưỡng").
# Prior-turn tool results are measurements, not norms: without a document source such a judgement has
# no evidence, so the clause is removed from the answer.
_NORM_RE = re.compile(r'\b(?:tot|phu hop|toi uu|ly tuong|nguong|khuyen cao|an toan|binh thuong|chuan)\b')
_KNOWLEDGE_TOOLS = frozenset({'knowledge.search', 'web.search', 'document.get', 'document.find', 'table.query',
                              'toc.query', 'vietgap.check_compliance'})


def stale_readings(prior_results: dict[str, dict[str, Any]]) -> list[tuple[str, str]]:
    """(station, recorded_at) of sensor rows the tool marked outside the requested window."""
    found = []
    for item in prior_results.values():
        output = item.get('output')
        rows = output if isinstance(output, list) else (output.get('readings') or output.get('items') or []) \
            if isinstance(output, dict) else []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, dict):
                continue
            if row.get('data_freshness') == 'STALE_OUT_OF_WINDOW' or row.get('in_requested_window') is False:
                pair = (str(row.get('station_name') or row.get('device_id') or ''), str(row.get('recorded_at') or ''))
                if pair not in found:
                    found.append(pair)
    return found


def _local_time(value: str) -> str:
    from datetime import datetime, timedelta, timezone
    try:
        moment = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        return value or 'không rõ thời điểm'
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone(timedelta(hours=7))).strftime('%d/%m/%Y %H:%M')


def stale_note(prior_results: dict[str, dict[str, Any]]) -> str:
    """Mandatory caveat when the reused measurements are old; '' when every row is in its window."""
    stale = stale_readings(prior_results)
    if not stale:
        return ''
    where = '; '.join(f'trạm {name} ghi lúc {_local_time(at)}' if name else f'ghi lúc {_local_time(at)}'
                      for name, at in stale)
    return (f'**Lưu ý dữ liệu cũ:** số đo dùng ở đây nằm ngoài khung thời gian truy vấn ({where}); '
            'không phản ánh chắc chắn tình trạng hiện tại. Cần số đo mới hoặc kiểm tra thực địa để kết luận.')


def stale_candidate_note(candidates) -> str:
    """Same caveat for a synthesis that cites stale sensor candidates (prior or current turn)."""
    stale = []
    for c in candidates or []:
        label = strip_label(getattr(c, 'freshness_label_vi', '') or '')
        if (getattr(c, 'freshness_status', None) == 'STALE_OUT_OF_WINDOW'
                or bool((getattr(c, 'parameters_summary', None) or {}).get('is_stale')) or 'da cu' in label):
            station = str(getattr(c, 'station_name', '') or '')
            moment = str(getattr(c, 'recorded_at', '') or getattr(c, 'observed_at', '') or '')
            item = (f'trạm {station}' if station else str(getattr(c, 'title', '') or ''), _local_time(moment))
            if item not in stale:
                stale.append(item)
    if not stale:
        return ''
    where = '; '.join(f'{title} ghi lúc {at}' if title else f'ghi lúc {at}' for title, at in stale)
    return (f'**Lưu ý dữ liệu cũ:** số đo dùng ở đây nằm ngoài khung thời gian truy vấn ({where}); '
            'không phản ánh chắc chắn tình trạng hiện tại. Cần số đo mới hoặc kiểm tra thực địa để kết luận.')


def strip_label(text: str) -> str:
    return words(text)


def dedupe_bullets(text: str) -> str:
    """Drop a bullet that repeats an earlier bullet word for word (citation marks ignored)."""
    seen, out = set(), []
    for line in (text or '').splitlines():
        key = re.sub(r'\s*\[\d+\]', '', line).strip()
        if key.startswith(('- ', '* ')):
            if key in seen:
                continue
            seen.add(key)
        out.append(line)
    return '\n'.join(out)


def drop_unsourced_norms(text: str) -> str:
    """Remove clauses that judge a value against a norm (no document source in prior results)."""
    out = []
    for line in (text or '').splitlines():
        marks = ''.join(re.findall(r'\s*\[\d+\]', line[line.rfind(' ['):] if ' [' in line else ''))
        body = line[:len(line) - len(marks)] if marks and line.endswith(marks.strip()) else line
        kept = []
        for sentence in re.split(r'(?<=[.!?])\s+', body):
            clauses = [c for c in re.split(r',\s+', sentence)]
            good = [c for c in clauses if not _NORM_RE.search(words(c))]
            if len(good) == len(clauses):
                kept.append(sentence)
            elif good and not _NORM_RE.search(words(good[0])):
                kept.append(', '.join(good).rstrip(' ,.') + '.')
        new = ' '.join(kept).rstrip()
        if body.strip() and not new.strip(' -*'):
            continue
        out.append((new + marks) if new else line if not body.strip() else new)
    return '\n'.join(out).strip()


def eligible_request(turn) -> str | None:
    """None when the request qualifies; otherwise the reason it does not."""
    from app.agents.action_contract import current_action_contract
    from app.agents.completion_contract import required_outcome
    from app.agents.prior_call_reuse import wants_fresh_data
    if getattr(turn, 'image_data', None):
        return 'IMAGE_ATTACHED'
    text = turn.state.original or ''
    if wants_fresh_data(text):
        return 'FRESH_DATA_REQUESTED'
    if names_other_device(turn, text, getattr(turn, '_prior_results', None) or {}):
        return 'OTHER_DEVICE_REQUESTED'
    if names_other_farm(turn, text):
        # Evidence of one farm is never an answer about another; the normal loop owns
        # target resolution and the scope check (FORBIDDEN_SCOPE) for the named farm.
        return 'OTHER_FARM_REQUESTED'
    from app.agents.stale_assessment import all_stale, asks_current_assessment, sensor_rows
    if asks_current_assessment(text) and all_stale(sensor_rows(getattr(turn, '_prior_results', None) or {})):
        # 2026-12-20 (DS06): judging now/later from stale readings needs the knowledge lookup and the
        # combined stale-assessment answer (stale_assessment), not a re-reading of the old numbers.
        return 'STALE_ASSESSMENT_NEEDS_KNOWLEDGE'
    q = words(text)
    if any(cue in q for cue in _DOCUMENT_CUES):
        return 'DOCUMENT_REQUESTED'
    if _NEW_FACT_RE.search(q):
        return 'NEW_USER_FACT'
    if _DETAIL_RE.search(q):
        return 'DATA_REQUESTED'
    parts = list((turn.requested_parts or {}).values()) or [text]
    if turn.action_contract.acts or any(current_action_contract([p]).acts for p in parts):
        return 'OPERATION_REQUESTED'
    if any(required_outcome(p) for p in parts):
        return 'DATA_REQUESTED'
    return None


def names_other_farm(turn, text: str) -> bool:
    """True when the request names (by id or name) a farm other than the active one."""
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    active = str(getattr(ctx, 'active_farm_id', None) or '') if ctx is not None else ''
    ids = {u.lower() for u in re.findall(r'\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b', text or '')}
    inventory = getattr(getattr(getattr(turn, 'execution_context', None), 'farm_context', None), 'inventory', None)
    if inventory is not None:
        from app.agents.unified_router import EntityVerifier
        ids |= {str(f.id).lower() for f in EntityVerifier.match_mentioned_farms(text or '', inventory)}
        # Any id in the text that is a device, not a farm, is not a farm reference.
        farm_ids = {str(f.id).lower() for f in getattr(inventory, 'farms', [])}
        device_ids = {str(d.id).lower() for d in getattr(inventory, 'devices', [])} | {
            str(getattr(d, 'tb_id', '') or '').lower() for d in getattr(inventory, 'devices', [])}
        ids = {i for i in ids if i in farm_ids or i not in device_ids}
    return any(i != active.lower() for i in ids)


def names_other_device(turn, text: str, prior_results: dict[str, dict[str, Any]]) -> bool:
    """C1.2 (2026-12-19): True when the request names a registered device that none of the earlier
    device-scoped results was about. Earlier evidence then describes another target and is not used."""
    inventory = getattr(getattr(getattr(turn, 'execution_context', None), 'farm_context', None), 'inventory', None)
    devices = list(getattr(inventory, 'devices', []) or []) if inventory is not None else []
    if not devices or not prior_results:
        return False
    named = set()
    for device in devices:
        for label in {str(getattr(device, 'name', '') or ''), str(getattr(device, 'id', '') or '')}:
            if len(label) >= 3 and re.search(r'(?<![\w])' + re.escape(label) + r'(?![\w])', text or '', re.I):
                named.add(str(getattr(device, 'id', '')).lower())
                named.add(str(getattr(device, 'name', '')).lower())
    if not named:
        return False
    scoped = [str((item.get('arguments') or {}).get('device_id') or '').lower()
              for item in prior_results.values() if (item.get('arguments') or {}).get('device_id')]
    return bool(scoped) and not (set(scoped) & named)


def _in_scope(arguments: dict[str, Any], active_farm_id: str | None) -> bool:
    farm = (arguments or {}).get('farm_id')
    return farm in (None, '') or (active_farm_id is not None and str(farm) == str(active_farm_id))


def prior_candidates(turn, prior_results: dict[str, dict[str, Any]], active_farm_id: str | None):
    from app.citations.manager import CentralizedCitationManager as Citations
    steps = [dict(tool=item['tool'], status='success', output_data=item['output'],
                  args=item.get('arguments') or {}, arguments=item.get('arguments') or {})
             for item in prior_results.values() if _in_scope(item.get('arguments') or {}, active_farm_id)]
    candidates = Citations.collect_evidence_from_trace(steps)
    for index, candidate in enumerate(candidates, 1):
        candidate.candidate_index = index
        candidate.evidence_id = f'EV{index}'
    return candidates


def _clear(turn) -> None:
    for name in ('knowledge_summary', 'knowledge_summary_citations', 'knowledge_missing_parts',
                 'knowledge_internal_lines', 'knowledge_internal_candidates', 'knowledge_synthesis_outcome'):
        if hasattr(turn, name):
            delattr(turn, name)


async def try_answer(turn, prior_results: dict[str, dict[str, Any]], active_farm_id: str | None) -> bool:
    """Publish a validated answer from prior-turn evidence, or leave the turn untouched."""
    from app.agents.knowledge_synthesis import _validated_generation
    reason = eligible_request(turn)
    if reason is None and not prior_results:
        reason = 'NO_PRIOR_EVIDENCE'
    candidates = [] if reason else prior_candidates(turn, prior_results, active_farm_id)
    if candidates:
        from app.agents.tool_necessity import classify_part_intent, system_policy_candidates
        if any(classify_part_intent(t) in {'system_mechanism', 'operation'} for t in (turn.requested_parts or {}).values()):
            candidates.extend(system_policy_candidates(len(candidates) + 1))
    if reason is None and not candidates:
        reason = 'NO_PRIOR_EVIDENCE_IN_SCOPE'
    if reason:
        turn.trace('prior_evidence_answer', status='skipped', reason_code=reason, tool_access=False)
        return False
    parts = dict(turn.requested_parts) or {'r1': turn.state.original}
    started = time.monotonic()
    turn.trace('prior_evidence_answer', status='started', tool_access=False,
               evidence_ids=[c.evidence_id for c in candidates],
               source_tools=sorted({item['tool'] for item in prior_results.values()}))
    from app.agents.knowledge_synthesis import USER_STATED_TEXT
    stated = USER_STATED_TEXT.set(turn.state.original or '')  # the user's own numbers may be restated (2026-12-20)
    try:
        text, citations, lines, missing, details = await _validated_generation(turn, candidates, parts, started)
    except Exception as exc:  # budget, context size or model failure: fall back to the normal loop
        if type(exc).__name__ == 'CancelledError':
            raise
        turn.trace('prior_evidence_answer', status='rejected', tool_access=False,
                   reason_code=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
        _clear(turn)
        return False
    finally:
        USER_STATED_TEXT.reset(stated)
        elapsed = time.monotonic() - started
        turn.charge_elapsed(elapsed)
    error = details.get('generation_error')
    if error or missing or not lines or details.get('rejected_statements'):
        turn.trace('prior_evidence_answer', status='rejected', tool_access=False,
                   reason_code=error or ('PARTS_UNANSWERED' if missing else 'NO_VALIDATED_STATEMENT'),
                   missing_parts=list(missing or {}),
                   rejected_detail=[{k: str(v)[:240] for k, v in (r.items() if isinstance(r, dict) else [('text', r)])}
                                    for r in (details.get('rejected_statements') or [])[:4]])
        _clear(turn)
        return False
    if not any(item.get('tool') in _KNOWLEDGE_TOOLS for item in prior_results.values()):
        text = drop_unsourced_norms(text)
        if not text.strip(' -*\n'):
            turn.trace('prior_evidence_answer', status='rejected', tool_access=False, reason_code='ONLY_UNSOURCED_NORMS')
            _clear(turn)
            return False
    note = stale_note(prior_results)
    turn.knowledge_summary = text
    turn.knowledge_summary_citations = citations
    turn.knowledge_internal_lines = lines
    turn.knowledge_internal_candidates = candidates
    turn.knowledge_missing_parts = {}
    turn.knowledge_synthesis_outcome = {'kind': 'validated', 'missing_parts': {}, 'reason_code': None,
                                        'answered_parts': list(parts), 'source': 'prior_turn_evidence'}
    turn.prior_evidence_answer = f'{PRIOR_SOURCE_NOTE}\n\n{text}' + (f'\n\n{note}' if note else '')
    turn.citations = citations
    turn.state.reason = 'ANSWER'
    turn.state.missing = ''
    turn.trace('prior_evidence_answer', status='completed', tool_access=False,
               source_indices_by_part=details.get('source_indices_by_part'),
               duration_ms=round((time.monotonic() - started) * 1000, 3))
    return True
