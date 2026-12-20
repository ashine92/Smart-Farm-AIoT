"""Tool-necessity policy: every executed call must serve a requested part or a declared precondition.

Approved 2026-12-19 (DS65 report 11, groups A1/A2). These are general rules over the intent of
each requested part and over the evidence the conversation already holds. They never name a
benchmark case, never route a request to a tool, and never relax a safety/permission guard:
the gate can only *withhold* a read-only call, never add or authorize one. Side-effect tools
(control, writes, sends) are outside this module and keep their own confirmation/policy path.

A1.1  knowledge lookup is skipped only when the evidence at hand already answers the part:
      a calculation over tool numbers, a fact the user stated, a question about the system's own
      mechanism with a verified source, an evaluation whose verified threshold is in the tool
      output, or a comparison over knowledge already retrieved in this conversation. An
      evaluation without a verified threshold ("có nên phun không?") may still search documents;
      a conditional clause ("nếu ...") is judged by its intent, never dropped by the word itself.
A1.2  one knowledge lookup per goal. A further search needs a recorded reason (the first query's
      scope was wrong, or a different topic for a different part); an empty result is not a
      reason. A hard per-turn cap bounds it either way.
A2.1  a read-only data call must serve a requested part that has no evidence yet, or be a
      precondition the policy declares (target/binding/online state before pump control).
      Anything else is rejected before execution with TOOL_NOT_SERVING_ANY_PART.
A2.2  an earlier read is reused only for the same farm/device/arguments (fingerprint), while it is
      fresh for its data kind, for the same goal, and when the user neither corrected the inputs
      nor asked to refresh. Writes/side effects are never deduplicated here.
"""
from __future__ import annotations

import re
import time
from typing import Any, Iterable

from app.agents.action_contract import words

# Document/knowledge acquisition tools: one lookup per goal (A1.2).
KNOWLEDGE_TOOLS = frozenset({'knowledge.search', 'table.query'})
DEFAULT_MAX_KNOWLEDGE_LOOKUPS = 2

# Operation kinds of read-only data tools governed by A2.1. farm_lookup/farm_profile stay outside:
# they verify the target (scope) and are the declared precondition of every farm-scoped request.
DATA_READ_KINDS = frozenset({
    'sensor_read', 'weather_current', 'weather_forecast', 'alarm_read', 'device_inventory',
    'history_read', 'irrigation_analysis', 'farm_lookup', 'farm_profile', 'notification_list',
    # 2026-12-20 (DS07): typed record/user reads are governed too; a VietGAP form read for a question
    # about sensor disagreement serves no part.
    'record_form', 'record_completeness', 'user_list', 'user_detail',
})
# Declared preconditions (policy, not model preference): before a pump command the target device,
# its binding and its online state are verified from the device registry. Weather, soil moisture and
# FAO-56 safety inputs are loaded by the backend itself (backend-owned fields) and are not model reads.
POLICY_PRECONDITIONS = {
    'pump_control': frozenset({'device_inventory'}),
}
# A2.2 freshness by data kind (seconds since the earlier retrieval).
READ_TTL_SECONDS = {
    'weather_current': 600, 'device_inventory': 120, 'sensor_read': 600, 'alarm_read': 300,
    'weather_forecast': 3600, 'history_read': 1800, 'irrigation_analysis': 1800,
    'farm_profile': 86400, 'farm_lookup': 86400,
}
SHORT_TTL_KINDS = frozenset(k for k, v in READ_TTL_SECONDS.items() if v <= 600)

# ---------------------------------------------------------------------------------------------
# Intent of one requested part
# ---------------------------------------------------------------------------------------------
_QUESTION = ('?', )
_INTERROGATIVES = ('co nen', 'co can', 'co phai', 'bao nhieu', 'the nao', 'ra sao', 'tai sao', 'vi sao',
                   'duoc khong', 'gi', 'lam sao', 'nhu the nao', 'co the')
# Ambiguous once folded ("không khí" = air, "đất chua" = sour soil, "não"): matched WITH diacritics.
_INTERROGATIVES_MARKED = re.compile(r'(?<!\w)(?:không(?!\s+khí)|chưa|nào)(?!\w)', re.I)
# Matched on text WITH diacritics: folded "toi da" is both "tôi đã" (I did) and "tối đa" (at most).
_FIRST_PERSON_FACT = re.compile(
    r'(?:^|[\s,—–-])(?:tôi|mình|chúng tôi|bên tôi)\s+(?:vừa|đã|mới|vừa mới|đã tự|vừa tự|đang hỏi cho|muốn hỏi cho)\s+\w+',
    re.I)
# Standards/norms/doses are knowledge, even when phrased as "bao nhiêu".
_KNOWLEDGE_OBJECTS = ('chuan', 'tieu chuan', 'khuyen cao', 'ty le', 'lieu luong', 'nguong', 'toi uu',
                      'phu hop', 'ly tuong', 'ky thuat', 'quy trinh', 'cach phong', 'phong ngua', 'trieu chung',
                      'loai phan', 'kg ha', 'gam lit', 'benh', 'nam benh', 'sau benh', 'luu y gi', 'can luu y')
# Strong calculation cues: the answer is arithmetic or a selection over numbers already returned.
_STRONG_CALCULATION = ('bao nhieu phut', 'bao lau', 'mot nua', 'tinh toan', 'tinh lai', 'de tinh', 'tinh giup',
                       'tinh tong', 'tinh xem', 'tong thoi gian', 'tong luong', 'trung binh', 'chenh',
                       'vuot', 'giam tu', 'tang tu', 'xu huong', 'co thoi diem nao', 'mat du lieu',
                       'khung gio nao', 'ngay nao', 'gio nao')
_CALCULATION = (*_STRONG_CALCULATION, 'so voi', 'so sanh', 'doi chieu', 'ket hop')
# A request to operate equipment is an operation, not a knowledge question.
_OPERATION = ('tao de xuat', 'bat may bom', 'tat may bom', 'bat bom', 'tat bom', 'gui lenh', 'kenh pump',
              'bat tat thu cong')
_READ_VERBS = ('xem', 'kiem tra', 'doc', 'liet ke', 'hien thi', 'cho biet', 'lay')
_DATA_OBJECTS = ('thong tin nong trai', 'thong tin trang trai', 'ho so nong trai', 'thiet bi', 'cam bien',
                 'canh bao', 'lich su', 'thoi tiet', 'du bao', 'danh sach', 'trang thai may bom', 'do am',
                 'nhiet do', 'chi so', 'thong so')
_SYSTEM_SUBJECTS = ('he thong', 'server', 'ack', 'mo hinh', 'fao 56', 'fao56', 'the xac nhan', 'bam xac nhan',
                    'khoa an toan', 'khoa mua', 'tieu chi an toan', 'co che', 'tu dong chan', 'ket qua phan tich',
                    'lenh', 'canh bao', 'thoi luong toi da')
_SYSTEM_QUESTIONS = ('tai sao', 'vi sao', 'dua vao', 'tieu chi', 'co chac', 'chac chan', 'tin vao', 'tin duoc',
                     'chinh xac', 'tu dong', 'toi da', 'co che', 'nhu the nao', 'the nao', 'sao lai', 'mau thuan')
_WATER_NEED = ('can tuoi', 'nen tuoi', 'thieu nuoc', 'du am', 'thua nuoc', 'tuoi phong ngua', 'tuoi nhe',
               'tuoi them', 'nhu cau nuoc', 'nhu cau tuoi', 'hoan tuoi', 'chua can tuoi')
_EVALUATION = ('co nen', 'nen ', 'co duoc', 'duoc khong', 'co phu hop', 'phu hop', 'danh gia', 'nguy co',
               'co dang lo', 'dang lo', 'co van de', 'rui ro', 'ket luan', 'uu tien', 'co can', 'dieu chinh')
# Matched WITH diacritics: folded "do" is both "đó" (that) and "độ" (degree, as in "nhiệt độ").
_PRIOR_REFERENCES = re.compile(
    r'(?<!\w)(?:đó|trên|hai thông tin|các dữ liệu|dữ liệu này|cả hai|tổng hợp|tóm tắt|như vậy|vừa rồi|vừa nêu)(?!\w)', re.I)
_SUMMARY = ('tong hop', 'tom tat', 'buc tranh', 'trang thai san sang', 'ket hop')


def _has(q: str, cues: Iterable[str]) -> bool:
    """Whole-word phrase match on folded text ("dang loi" never matches the cue "dang lo")."""
    padded = f' {q.strip()} '
    return any(f' {c.strip()} ' in padded for c in cues if c.strip())


def is_question(text: str) -> bool:
    return ('?' in (text or '') or _has(words(text or ''), _INTERROGATIVES)
            or bool(_INTERROGATIVES_MARKED.search((text or '').casefold())))


def classify_part_intent(part: str) -> str:
    """One of: user_record, system_mechanism, calculation, water_need_evaluation, summary,
    evaluation, knowledge, other. The class describes what the part asks for, not which tool to use."""
    q = words(part or '')
    if _FIRST_PERSON_FACT.search((part or '').casefold()) and not is_question(part):
        return 'user_record'
    knowledge_object = _has(q, _KNOWLEDGE_OBJECTS)
    document_cue = _has(q, ('tai lieu', 'tra cuu', 'noi dung noi bo'))
    if _has(q, _SYSTEM_SUBJECTS) and _has(q, _SYSTEM_QUESTIONS) and not knowledge_object:
        return 'system_mechanism'
    if _has(q, _STRONG_CALCULATION) and not knowledge_object:
        return 'calculation'
    if _has(q, _OPERATION) and not knowledge_object and not document_cue and not _has(q, ('lich su',)):
        return 'operation'
    if _has(q, _WATER_NEED):
        return 'water_need_evaluation'
    if _has(q, _CALCULATION) and not knowledge_object:
        return 'calculation'
    if _has(q, _SUMMARY) and not knowledge_object:
        return 'summary'
    if knowledge_object or document_cue:
        return 'knowledge'
    if _has(q, _EVALUATION):
        return 'evaluation'
    if _has(q, _READ_VERBS) and _has(q, _DATA_OBJECTS) and not is_question(part):
        return 'data'
    if named_data_kinds(part):
        # A part that names only data ("Nhiệt độ ở trạm DATA hiện là bao nhiêu?", or a clause split off
        # a read request) asks for that data, whether or not it is phrased as a question.
        return 'data'
    return 'other'


_FUTURE_CUES = ('du bao', 'ngay mai', 'sang mai', 'chieu mai', 'toi mai', 'toi nay', 'chieu nay', 'sang nay',
                'khung gio', 'sap toi', 'gio toi', 'ngay toi', 'tuan toi', 'may ngay', 'vai ngay', 'forecast',
                'toi da', 'toi thieu', 'cao nhat trong ngay', 'thap nhat trong ngay')
# 'ngoai troi' (outdoor) names a place, not a time: removed as a current cue 2026-12-20 (DS26).
_CURRENT_WEATHER_CUES = ('hien tai', 'bay gio', 'luc nay', 'dang mua', 'hien gio')
_WEATHER_NOUNS = ('thoi tiet', 'mua', 'it gio', 'toc do gio', 'nhiet do toi da', 'nhiet do toi thieu', 'gio manh', 'gio lon', 'nang nong', 'nhiet do ngoai troi',
                  'do am ngoai troi', 'eto')
_KIND_NOUNS = {
    'sensor_read': ('cam bien', 'do am dat', 'do am khong khi', 'nhiet do khong khi', 'ph', 'ec', 'npk',
                    'anh sang', 'tram data', 'so do', 'thuc do'),
    'alarm_read': ('canh bao',),
    'device_inventory': ('thiet bi', 'online', 'offline', 'mat ket noi', 'truc tuyen', 'trang thai may bom',
                         'co hoat dong'),
    'history_read': ('lich su',),
    'notification_list': ('thong bao', 'chua doc', 'hop thu', 'notification'),
    # The active farm is resolved by the backend; a farm read serves only a part that asks about farms.
    'farm_lookup': ('cac trang trai', 'danh sach trang trai', 'cac nong trai', 'danh sach nong trai'),
    'farm_profile': ('thong tin chi tiet', 'thong tin trang trai', 'thong tin nong trai', 'ho so trang trai'),
    'irrigation_analysis': ('phan tich tuoi', 'nhu cau tuoi', 'fao', 'can bang nuoc', 'luong nuoc can tuoi'),
    # 2026-12-20: record/user reads are governed (DS07); the parts that name them may read them (DS26, DS56, DS61).
    'record_form': ('bieu mau', 'nhat ky vietgap', 'nhat ky bon phan', 'nhat ky c', 'vietgap c', 'mau c'),
    'record_completeness': ('hoan thien ho so', 'ho so vietgap', 'tinh trang ho so', 'du ho so', 'thieu ho so'),
    'user_list': ('danh sach nguoi dung', 'cac tai khoan', 'danh sach tai khoan'),
    'user_detail': ('thong tin nguoi dung', 'thong tin tai khoan', 'tai khoan cua'),
}


def named_data_kinds(part: str) -> set[str]:
    """Data kinds whose object the part names. Used for parts without a typed outcome: such a part
    may read the data it names, never data it does not mention."""
    q = words(part or '')
    kinds = {kind for kind, nouns in _KIND_NOUNS.items() if _has(q, nouns)}
    # "cảnh báo thiết bị" names device alarms, not the device list (2026-12-20, DS50).
    if {'alarm_read', 'device_inventory'} <= kinds and not _has(q.replace('canh bao thiet bi', ' '), _KIND_NOUNS['device_inventory']):
        kinds.discard('device_inventory')
    if _has(q, _WEATHER_NOUNS):
        future = _has(q, _FUTURE_CUES)
        current = _has(q, _CURRENT_WEATHER_CUES)
        if future:
            kinds.add('weather_forecast')
        if current or not future:
            kinds.add('weather_current')
    return kinds


def refers_to_prior_information(part: str) -> bool:
    return bool(_PRIOR_REFERENCES.search((part or '').casefold()))


def is_knowledge_part(part: str) -> bool:
    """C2.1: only a part that needs documents may be answered with "chưa có bằng chứng tài liệu"."""
    from app.agents.completion_contract import required_outcome
    from app.agents.action_contract import current_action_contract
    if required_outcome(part) or current_action_contract([part]).acts:
        return False
    intent = classify_part_intent(part)
    if intent == 'knowledge':
        return True  # "phòng bệnh khi mưa kéo dài" names weather but asks for documented practice
    return intent in {'evaluation', 'water_need_evaluation', 'other'} and not named_data_kinds(part)


def knowledge_need(part: str, *, evidence_tools: set[str], prior_tools: set[str]) -> tuple[bool, str]:
    """A1.1: (needed, reason_code) for one part. evidence_tools are tools with valid results in this
    turn; prior_tools those of recent turns of this conversation within the active farm scope."""
    intent = classify_part_intent(part)
    data_tools = {t for t in (evidence_tools | prior_tools) if t not in KNOWLEDGE_TOOLS and t != 'web.search'}
    has_prior_knowledge = bool((evidence_tools | prior_tools) & KNOWLEDGE_TOOLS)
    if intent == 'user_record':
        return False, 'USER_PROVIDED_FACT'
    if intent == 'operation':
        return False, 'OPERATION_REQUEST'
    if intent == 'data':
        return False, 'TYPED_DATA_PART'
    if is_time_fragment(part):
        return False, 'SCOPE_QUALIFIER'
    if intent == 'other' and is_current_state_part(part):
        return False, 'CURRENT_STATE_DATA_PART'
    if intent == 'system_mechanism':
        # Verified source: the backend's own policy catalogue (always available) and, for model
        # results, the tool output that produced them.
        return False, 'SYSTEM_MECHANISM_VERIFIED_SOURCE'
    if intent == 'water_need_evaluation' and 'irrigation.analyze_need' in data_tools:
        return False, 'VERIFIED_THRESHOLD_IN_EVIDENCE'
    if intent in {'calculation', 'summary'} and (data_tools or named_data_kinds(part)):
        return False, 'CALCULATION_FROM_TOOL_DATA'
    if has_prior_knowledge and refers_to_prior_information(part):
        return False, 'PRIOR_KNOWLEDGE_EVIDENCE'
    if (intent in {'evaluation', 'water_need_evaluation'} and has_prior_knowledge and data_tools
            and not _has(words(part or ''), _KNOWLEDGE_OBJECTS)):
        # The conversation already holds the documented threshold and the measured data; an
        # evaluation that introduces no new knowledge topic is answered from them.
        return False, 'PRIOR_KNOWLEDGE_EVIDENCE'
    if intent == 'evaluation':
        return True, 'EVALUATION_WITHOUT_VERIFIED_THRESHOLD'
    if intent == 'knowledge':
        return True, 'KNOWLEDGE_REQUIRED'
    if intent == 'water_need_evaluation':
        return True, 'EVALUATION_WITHOUT_VERIFIED_THRESHOLD'
    return True, 'INTENT_UNRESOLVED'


def _query_terms(text: str) -> set[str]:
    stop = {'cho', 'cua', 'trong', 'cac', 'nhung', 'nay', 'do', 'toi', 'ban', 'va', 'la', 'co', 'khong', 'gi',
            'the', 'nao', 'thi', 'duoc', 'mot', 'voi', 've', 'tai', 'lieu', 'tra', 'cuu', 'noi', 'bo'}
    return {w for w in words(text or '').split() if len(w) >= 2 and w not in stop and not w.isdigit()}


def same_topic(query_a: str, query_b: str, threshold: float = 0.5) -> bool:
    a, b = _query_terms(query_a), _query_terms(query_b)
    if not a or not b:
        return True
    return len(a & b) / max(1, min(len(a), len(b))) >= threshold


def research_reason(previous: list[dict[str, Any]], query: str, args: dict[str, Any],
                    tool: str | None = None) -> str | None:
    """A1.2: the recorded reason that permits one more knowledge lookup, or None.

    SCOPE_CORRECTION: an earlier lookup reported that its scope was wrong (unresolved source
    document, out-of-scope evidence omitted). DIFFERENT_TOPIC: the query is about another topic
    than every earlier lookup. OTHER_KNOWLEDGE_SOURCE: the other knowledge source (structured tables
    vs document text) has not been consulted for this goal. An empty/below-threshold result is never
    a reason by itself."""
    for item in previous:
        data = item.get('data') if isinstance(item.get('data'), dict) else {}
        codes = {str(data.get('error_code') or ''), str(data.get('status') or '')}
        codes |= {str(w) for w in (data.get('warnings') or []) if isinstance(w, str)}
        if codes & {'SOURCE_DOCUMENT_UNRESOLVED', 'OUT_OF_SCOPE_EVIDENCE_OMITTED', 'SCOPE_MISMATCH'}:
            if (args.get('doc_ids') or []) != (item.get('arguments') or {}).get('doc_ids'):
                return 'SCOPE_CORRECTION'
    if all(not same_topic(query, str((item.get('arguments') or {}).get('query') or '')) for item in previous):
        return 'DIFFERENT_TOPIC'
    if tool and all(item.get('tool') != tool for item in previous):
        return 'OTHER_KNOWLEDGE_SOURCE'
    return None


# ---------------------------------------------------------------------------------------------
# A2.2 freshness and invalidation
# ---------------------------------------------------------------------------------------------
_REFRESH_CUES = ('kiem tra lai', 'doc lai', 'chay lai', 'tinh lai', 'goi lai', 'lay lai', 'cap nhat lai',
                 'cap nhat', 'moi nhat', 'lan nua', 'refresh', 'again', 'latest', 'xem lai giup')
_CORRECTION_CUES = ('nham', 'go nham', 'chu khong phai', 'khong phai la', 'sua lai', 'dinh chinh', 'thuc te la',
                    'xin loi toi', 'y toi la')


def wants_refresh(text: str) -> bool:
    q = words(text or '')
    return any(c in q for c in _REFRESH_CUES)


def corrects_information(text: str) -> bool:
    q = words(text or '')
    return any(c in q for c in _CORRECTION_CUES)


def is_fresh(kind: str | None, retrieved_at: float | None, now: float | None = None,
             ttl_overrides: dict[str, int] | None = None) -> bool:
    """A result without a retrieval time is fresh only for long-lived kinds (legacy history)."""
    ttl = (ttl_overrides or {}).get(kind or '', READ_TTL_SECONDS.get(kind or '', 1800))
    if retrieved_at is None:
        return kind not in SHORT_TTL_KINDS
    return ((now if now is not None else time.time()) - float(retrieved_at)) <= ttl


# ---------------------------------------------------------------------------------------------
# A2.1 serving check
# ---------------------------------------------------------------------------------------------

def side_effect_requested(*, operation_kind: str | None, requested_kinds: Iterable[str],
                          paused_in_prior_turn: bool, parts: Iterable[str]) -> tuple[bool, str]:
    """A2.1 (2026-12-19): a turn made only of questions asks for no side effect, unless the action
    contract reads one in it ("Bật bơm giúp tôi được không?") or it continues the action the previous
    turn paused on. Such a proposal is rejected before execution. Imperative requests the contract
    does not type keep the model's choice; the two-step confirmation still guards them. Nothing is
    merged or skipped for a requested side effect."""
    if operation_kind and operation_kind in set(requested_kinds):
        return True, 'REQUESTED_SIDE_EFFECT'
    if paused_in_prior_turn:
        return True, 'CONTINUES_PAUSED_ACTION'
    parts = [p for p in parts if (p or '').strip()]
    if parts and all(is_question(p) for p in parts):
        return False, 'UNREQUESTED_SIDE_EFFECT'
    return True, 'IMPERATIVE_UNTYPED_REQUEST'


# A requested read act served by a read kind of another name: "trạng thái máy bơm" is the device
# record (status, last seen), not a sensor series.
READ_ACT_KINDS = {'state_read': {'device_inventory'}}


_SCOPE_LEAD = re.compile(r'^(?:voi|doi voi|rieng|tai|o|cho)\s+(?:nong trai|trang trai|farm|lo|khu)\b')
_ASKING = re.compile(r'\b(?:kiem tra|xem|cho biet|liet ke|tom tat|doc|lay|phan tich|bao nhieu|the nao|nao|khong)\b')


# Optional leading station token (DATA, SENSOR_2: an upper-case id in the original text) then a bare window.
_TIME_FRAGMENT = re.compile(r'^(?:va |con |cho )?(?:tram )?(?:(?:data|sensor ?_?\d+|[a-z]+ ?_ ?\d+) )?(?:trong )?'
                            r'(?:\d+|mot|hai|ba|bon|nam|bay) (?:gio|ngay|tuan|thang)'
                            r' (?:qua|toi|sau|truoc|gan day|vua qua|sap toi)$')
_PRESENT = re.compile(r'\b(?:hien tai|hien nay|bay gio|luc nay|ngay luc nay)\b')
_STATE_NOUNS = re.compile(r'\b(?:dieu kien tuoi|tinh trang|trang thai|do am|nhiet do|thoi tiet|luong mua|tuoi)\b')


def is_time_fragment(part: str) -> bool:
    """2026-12-21 (A1): "… 3 ngày qua và 3 ngày tới" splits into a bare window "3 ngày tới"; it only extends
    the sibling request in time and asks for no knowledge of its own."""
    return bool(_TIME_FRAGMENT.match(words(part or '').strip()))


def is_current_state_part(part: str) -> bool:
    """2026-12-21 (A1, DS40): "Điều kiện tưới hiện tại" asks for the present state, read from data tools. A
    part naming a documented topic (standard, threshold, suitability, dose, disease) is not covered."""
    q = words(part or '')
    return bool(_PRESENT.search(q) and _STATE_NOUNS.search(q) and not _has(q, _KNOWLEDGE_OBJECTS))


def is_scope_qualifier(part: str) -> bool:
    """2026-12-20 (DS64): "Với Nông trại Dứa HCM trong danh sách đó, …" only says which farm the rest of the
    request is about; it asks for no data of its own, so it does not keep an unrelated read open."""
    q = words(part or '')
    return bool(_SCOPE_LEAD.match(q)) and not _ASKING.search(q)


def read_call_serves(*, operation_kind: str | None, side_effect: bool, requested_acts: Iterable[str],
                     unsatisfied_outcomes: Iterable[str | None], untyped_parts: Iterable[str],
                     kind_evidence_available: bool = False) -> tuple[bool, str]:
    """(allowed, reason). Only typed read-only data kinds are governed; everything else is allowed.

    Allowed when the call serves an unsatisfied part (typed outcome or literal act of this kind, or an
    untyped part that names this kind of data and has no fresh evidence of it yet) or is a declared
    precondition of a requested act. Everything else is rejected before execution."""
    if side_effect or operation_kind not in DATA_READ_KINDS:
        return True, 'NOT_GOVERNED'
    acts = set(requested_acts)
    outcomes = list(unsatisfied_outcomes)
    served = {k for item in [*acts, *outcomes] if item for k in ({item} | READ_ACT_KINDS.get(item, set()))}
    if operation_kind in served:
        return True, 'SERVES_REQUESTED_PART'
    for act in acts:
        if operation_kind in POLICY_PRECONDITIONS.get(act, ()):
            return True, 'DECLARED_PRECONDITION'
    untyped = list(untyped_parts)
    if any(operation_kind in named_data_kinds(p) for p in untyped):
        if kind_evidence_available:
            return False, 'EVIDENCE_ALREADY_AVAILABLE'
        return True, 'SERVES_UNTYPED_PART'
    if any(classify_part_intent(p) in {'other', 'data'} and not named_data_kinds(p) and not is_scope_qualifier(p)
           for p in untyped):
        # A part does not say which data it needs ("điều kiện tưới hiện tại"); the model-directed
        # workflow keeps the call rather than guess.
        return True, 'INTENT_UNRESOLVED'
    return False, 'TOOL_NOT_SERVING_ANY_PART'


# ---------------------------------------------------------------------------------------------
# Verified system-policy source (A1.1 system mechanism, C1.3)
# ---------------------------------------------------------------------------------------------
# 2026-12-20: HIGH_SOIL_MOISTURE_LOCKOUT is not listed — the control path never emits it; IoTSafetyInterlock
# deliberately does not block on raw soil-moisture percentages (see RAW_MOISTURE_FACT).
_POLICY_FACT_CODES = ('APPROVAL_REQUIRED', 'FAO56_EXCESS_WATER_LOCKOUT', 'FORECAST_RAIN_LOCKOUT',
                      'MISSING_WEATHER_DATA', 'MAX_DURATION_EXCEEDED',
                      'FORBIDDEN_SCOPE', 'UNAUTHORIZED_ROLE')
RAW_MOISTURE_FACT = ('Số đo độ ẩm đất thô của cảm biến (kể cả ngưỡng 38%) không được dùng để chặn lệnh bật bơm; '
                     'khóa an toàn dựa trên cân bằng nước FAO-56 và dự báo mưa.')
UNTIMED_CONTROL_FACT = ('Hệ thống không hẹn giờ tự tắt bơm: lệnh bật chạy đến khi có lệnh tắt; '
                        'mọi thời lượng nêu trong câu trả lời chỉ là con số tư vấn, không phải lệnh thực thi.')
ACK_FACT = ('Xác nhận ACK từ server chỉ cho biết lệnh đã được gửi/nhận ở tầng truyền tin; '
            'ACK không phải trạng thái vận hành đã quan sát của thiết bị.')


def system_policy_facts() -> list[str]:
    from app.mcp.core.operational_policy import MESSAGES
    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
    facts = [MESSAGES[c] for c in _POLICY_FACT_CODES if c in MESSAGES]
    limit = IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES
    # 2026-12-21: device_command_service dispatches a timed command (with its reversal) only for a channel whose
    # verified mapping has supports_timed_control; otherwise it refuses the duration instead of running unbounded.
    duration = (f'Thời lượng kèm lệnh bật bơm chỉ được chấp nhận trong khoảng 0–{limit:g} phút và chỉ với kênh bơm '
                'đã được cấu hình hỗ trợ tự đảo lệnh theo thời lượng; với kênh chưa hỗ trợ, lệnh có thời lượng bị từ '
                'chối. Giới hạn này là kiểm tra đầu vào, không phải khuyến nghị nông học về thời gian tưới.')
    return [*facts, RAW_MOISTURE_FACT, duration, UNTIMED_CONTROL_FACT, ACK_FACT]


def system_policy_candidates(start_index: int = 1):
    """One citation source holding the backend's own operating rules, verbatim from the policy code."""
    from app.citations.models import CitationSourceType, EvidenceCandidate, SOURCE_GROUP_LABELS
    snippet = ' '.join(system_policy_facts())
    return [EvidenceCandidate(
        evidence_id=f'EV{start_index}', candidate_index=start_index,
        source_type=CitationSourceType.FARM_DATABASE, group_key='other',
        group_label=SOURCE_GROUP_LABELS['other'], tool_name='system.operational_policy',
        title='Chính sách vận hành an toàn của hệ thống (backend)',
        subtitle='Quy tắc kiểm tra trước khi điều khiển bơm', snippet=snippet,
        data_source='operational_policy')]


_DOCUMENT_CUES = re.compile(r'tài liệu|văn bản|giáo trình|sổ tay|quy trình|biểu mẫu|\bfile\b|\bpdf\b|mục lục|chương|trang \d|document', re.I)


def names_documents(text: str) -> bool:
    """The request asks about documents themselves (find, read, list, a chapter or page)."""
    return bool(_DOCUMENT_CUES.search(text or ''))
