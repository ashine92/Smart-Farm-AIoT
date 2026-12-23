"""Disease conclusions from environmental data are refused with the reason and the next step (2026-12-21, DS63).

"Có thể kết luận vườn đang bị bệnh X chỉ từ các dữ liệu đó không?" after sensor readings (and possibly a document
lookup) in earlier turns. Environmental sensors (humidity, temperature, soil) measure conditions, not a pathogen,
a pest or a symptom, so the answer is always "no" here; it is composed from the verified results of the
conversation only: the readings as context, and the field checks the retrieved document names, quoted with
its title. Nothing is inferred from a threshold, and no treatment is proposed.
"""
from __future__ import annotations

import re
from typing import Any

from app.agents.action_contract import words

_CONCLUDE = re.compile(r'\b(?:ket luan|chan doan|khang dinh|xac dinh|co phai|co dung la)\b')
_DISEASED = re.compile(r'\b(?:bi|mac|nhiem|dang bi)\s+(?:benh|sau|rep)\b|\bbenh\b')
_FROM_DATA = re.compile(r'\b(?:du lieu|so lieu|so do|cam bien|do am|nhiet do|chi so|thong so)\b')


def asks_diagnosis_from_data(text: str) -> bool:
    q = words(text or '')
    return bool(_CONCLUDE.search(q) and _DISEASED.search(q) and _FROM_DATA.search(q))


def _disease_name(question: str) -> str:
    m = re.search(r'bị\s+(bệnh\s+[^?.,;]+?)(?:\s+(?:chỉ\s+)?(?:từ|dựa|qua|với)\b|[?.,;]|$)', question or '', re.I)
    return m[1].strip() if m else 'bệnh'


def _sentences(content: str) -> list[str]:
    return [s.strip() for s in re.split(r'(?<=[.;!?])\s+|\n+', content or '') if s.strip()]


def _field_checks(passages: list[tuple[str, str]]) -> list[str]:
    """Sentences of the retrieved passages that name a check to do (kiểm tra/quan sát/xét nghiệm...)."""
    out = []
    for title, content in passages:
        for sentence in _sentences(content):
            if re.search(r'\b(?:kiem tra|quan sat|xet nghiem|lay mau|giam dinh|soi)\b', words(sentence)):
                out.append(f'- Theo tài liệu “{title}”: {sentence.strip()}')
    return out


# Read with diacritics: unaccented, "là" would be "lá" and "do" would be "đỏ".
_ORGAN = r'(?<!\w)(?:lá|rễ|chồi|cổ rễ|thân|gốc|quả|chóp rễ|mép lá|đọt|nõn)(?!\w)'
_SIGN = (r'(?<!\w)(?:vàng|đỏ|tím|nâu|đen|héo|thối|khô|biến màu|chuyển màu|chết|rũ|thui|đốm|vết|đổ|cong|'
         r'thâm|nhũn)(?!\w)')


def _symptom_signs(passages: list[tuple[str, str]], limit: int = 4) -> list[str]:
    """Sentences of the retrieved passages that describe a visible sign on a plant organ (lá/rễ/cổ rễ… turning
    yellow/red/brown, wilting, rotting): what to look for on the plant when the documents name no explicit
    check procedure."""
    out = []
    for title, content in passages:
        for sentence in _sentences(content):
            said = re.sub(r'mùa (?:khô|mưa)', ' ', sentence.lower())  # a season, not a sign
            if '>' in sentence or len(sentence.split()) < 6:
                continue
            if re.search(_ORGAN, said) and re.search(_SIGN, said):
                line = f'- Theo tài liệu “{title}”: {sentence.strip().lstrip("*-# ").strip()}'
                if line not in out:
                    out.append(line)
            if len(out) >= limit:
                return out
    return out


def compose(question: str, rows: list[dict], passages: list[tuple[str, str]], reading_lines) -> str:
    disease = _disease_name(question)
    parts = [f'**Không thể kết luận** vườn đang bị {disease} chỉ từ các dữ liệu này.', '']
    readings = reading_lines(rows)
    if readings:
        parts += ['### Số đo đã có (chỉ mô tả điều kiện môi trường)', *readings, '']
    parts += ['### Vì sao chưa kết luận được',
              '- Cảm biến môi trường đo độ ẩm, nhiệt độ, đất; chúng không phát hiện được virus, côn trùng (như rệp sáp) '
              'hay triệu chứng trên cây, nên một số đo môi trường không xác nhận hay loại trừ bệnh.']
    from app.agents.disease_scope import other_disease
    passages = [(t, c) for t, c in passages if not other_disease(question, f'{t}\n{c}')]
    checks = _field_checks(passages)
    signs = [] if checks else _symptom_signs(passages)
    if checks:
        parts += ['', '### Cần kiểm tra để xác định', *checks]
    elif signs:
        parts += ['', '### Cần kiểm tra để xác định',
                  '- Kiểm tra trực tiếp trên cây tại ruộng các dấu hiệu tài liệu đã mô tả:', *signs]
    else:
        parts += ['', '### Cần kiểm tra để xác định',
                  '- Kiểm tra trực tiếp triệu chứng trên cây tại ruộng; tài liệu đã tra chưa nêu cách kiểm tra cụ thể.']
    parts += ['- Có thể chụp ảnh lá gửi lên để sàng lọc sơ bộ; kết quả từ ảnh vẫn cần xác nhận tại ruộng.',
              '- Hệ thống không đề xuất thuốc phòng trừ khi chưa xác nhận có bệnh hoặc sinh vật gây hại.']
    return '\n'.join(parts).strip()


def history_knowledge_outputs(history: list | None, limit_turns: int = 6) -> list[tuple[str, Any]]:
    """knowledge.search results returned in recent assistant turns (quoted only, never replayed as a call)."""
    return [(t, o) for t, o in history_tool_outputs(history, 'knowledge.search', limit_turns) if isinstance(o, dict)]


def history_tool_outputs(history: list | None, tool: str, limit_turns: int = 6) -> list[tuple[str, Any]]:
    """Outputs of `tool` returned in recent assistant turns, empty results included (an empty alarm list is
    an answer: nothing active). Quoted only, never replayed as a call."""
    from app.agents.prior_call_reuse import _get
    traces = [t for t in (_get(m, 'trace_data') for m in history or []
                          if str(getattr(_get(m, 'role', ''), 'value', _get(m, 'role', '')) or '').lower() == 'assistant')
              if isinstance(t, list)]
    out = []
    for trace in traces[-limit_turns:]:
        for e in trace:
            if (isinstance(e, dict) and e.get('phase') == 'execution' and e.get('status') == 'returned'
                    and e.get('tool') == tool):
                out.append((tool, e.get('output_data')))
    return out


def knowledge_passages(prior_results: dict[str, dict[str, Any]], current: list[tuple[str, Any]] = ()) -> list[tuple[str, str]]:
    outputs = [(i.get('tool'), i.get('output')) for i in (prior_results or {}).values()] + list(current)
    seen, out = set(), []
    for name, data in outputs:
        if name != 'knowledge.search' or not isinstance(data, dict):
            continue
        for doc in data.get('documents') or []:
            if not isinstance(doc, dict):
                continue
            content = str(doc.get('content') or doc.get('text') or '')
            title = str((doc.get('metadata') or {}).get('title') or doc.get('source') or 'tài liệu nội bộ')
            if content and content not in seen:
                seen.add(content)
                out.append((title, content))
    return out
