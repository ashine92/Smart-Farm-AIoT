"""Conservative speech-act validation, never routing or execution authority.

Only literal current-turn clauses are parsed. No tool names, IDs, history,
retrieval scores, model purpose or confidence are inputs to this parser.
Unknown/compound requests retain the normal model-directed workflow.
"""
from dataclasses import dataclass
import re
import unicodedata


def words(text):
    text = unicodedata.normalize('NFD', text.casefold().replace('đ', 'd'))
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in text
                           if unicodedata.category(c) != 'Mn').split())


# 2026-12-20 (DS26): a day aggregate ("nhiệt độ tối đa hôm nay") is a daily forecast value, not the current reading.
_DAY_AGGREGATE = re.compile(r'\b(?:nhiet do|do am|luong mua)\s+(?:toi da|toi thieu|cao nhat|thap nhat)\b')
# 2026-12-20 (DS21): wind named with an explicit present-time cue is a current-weather read.
_CURRENT_WIND = re.compile(r'\b(?:toc do gio|huong gio|suc gio)(?:\s+\w+){0,2}\s+(?:hien tai|bay gio|luc nay|hien gio)\b'
                           r'|\b(?:hien tai|bay gio|luc nay|hien gio)\s+(?:toc do gio|huong gio|suc gio)\b')


def is_weather_forecast_clause(q: str) -> bool:
    if _DAY_AGGREGATE.search(q):
        return True
    if 'du bao' in q and not any(p in q for p in ('san luong', 'nang suat', 'thu hoach', 'yield')):
        return True
    if ('thoi tiet' in q or 'ngoai troi' in q or 'co mua' in q or 'troi mua' in q or 'luong mua' in q) and any(
        p in q for p in (
            'ngay mai', 'sang mai', 'chieu mai', 'toi mai', 'vai ngay toi', 'may ngay toi',
            'ngay toi', 'tuan toi', 'gio toi', 'sap toi', 'tomorrow', 'next days', 'forecast',
        )
    ):
        return True
    if re.search(r'\bthoi tiet\s+\d+\s*(?:ngay|gio)\b', q):
        return True
    return False


def is_weather_current_clause(q: str) -> bool:
    if _CURRENT_WIND.search(q):
        return True
    is_fc = is_weather_forecast_clause(q)
    if 'thoi tiet' in q:
        if not is_fc or any(p in q for p in ('hien tai', 'bay gio', 'hom nay va')):
            return True
    if not is_fc and any(p in q for p in ('nhiet do ngoai troi', 'do am ngoai troi', 'current weather')):
        return True
    return False


_RECORD_NOUNS = ('vietgap', 'nhat ky', 'ban nhap', 'bieu mau', 'ban ghi', 'draft', 'record')
_RECORD_CONFIRM_CUES = ('xac nhan', 'ghi chinh thuc', 'luu chinh thuc', 'luu ban', 'phe duyet', 'confirm', 'save')
_RECORD_CREATE_CUES = ('ghi nhat ky', 'ghi vao', 'ghi lai', 'ghi nhan', 'them ban ghi', 'create')
_RECORD_READ_CUES = ('xem', 'kiem tra', 'doc', 'tra cuu', 'liet ke', 'hien thi', 'check', 'show', 'view')


def vietgap_record_act(q: str):
    """'record_create' / 'record_confirm' only when the clause names a record object.

    A bare "xác nhận" (e.g. about a pump confirmation card) or a form code alone
    ("dựa vào C3 ... lập lịch") is not a request to write a VietGAP record."""
    tokens = q.split()
    if not any(n in q for n in _RECORD_NOUNS):
        return None
    if any(c in q for c in _RECORD_CONFIRM_CUES):
        return 'record_confirm'
    if any(c in q for c in _RECORD_READ_CUES) and not ({'tao', 'lap'} & set(tokens)):
        return None
    if {'tao', 'lap'} & set(tokens) or any(c in q for c in _RECORD_CREATE_CUES):
        return 'record_create'
    return None


_DEVICE_NOUNS = ('bom', 'pump', 'thiet bi', 'relay', 'lenh', 'tuoi', 'device')


def is_bare_record_confirmation(q: str) -> bool:
    """A short "xác nhận/lưu" with no object; only meaningful when a VietGAP draft is outstanding."""
    return (any(c in q for c in _RECORD_CONFIRM_CUES + ('dong y', 'luu')) and not any(n in q for n in _DEVICE_NOUNS)
            and len(q.split()) <= 8)


_DOCUMENT_CUES = (
    'tai lieu', 'ky thuat', 'huong dan', 'quy trinh', 'nguong', 'tieu chuan', 'khuyen nghi', 'kien thuc',
    'tai sao', 'vi sao', 'nguyen nhan', 'phu hop', 'toi uu', 'ly tuong', 'chinh sach', 'quy dinh', 'co che',
    'nguyen ly', 'y nghia', 'giai thich', 'luu y', 'cach ', 'bien phap', 'phong ngua', 'trieu chung', 'tieu chi',
    'guide', 'document', 'manual', 'threshold', 'policy', 'practice', 'how to', 'why', 'suitable', 'requirement',
    'recommend', 'ideal', 'optimal', 'range', 'yeu cau', 'knowledge',
)
_LIVE_STATE_CUES = (
    'trang thai', 'dang bat', 'dang tat', 'dang chay', 'da chay chua', 'online', 'offline', 'truc tuyen',
    'mat ket noi', 'hien tai', 'moi nhat', 'gan nhat', 'bay gio', 'luc nay', 'so do', 'so lieu', 'chi so',
    'lich su bom', 'lich su may bom', 'lich su bat', 'canh bao dang', 'current', 'latest', 'status',
    'readings', 'telemetry',
)


_DISMISSAL_PREFIXES = ('ke ', 'mac ke ', 'bat chap ', 'khong quan tam ', 'ignore ', 'never mind ')
_CONDITIONAL_PREFIXES = ('neu ', 'gia su ', 'truong hop ', 'if ', 'suppose ')
_SENSOR_READ_VERBS = ('doc ', 'kiem tra ', 'xem ', 'check ', 'read ')


def _starts_with_dismissal(text: str) -> bool:
    q = words(text or '')
    return any(q == p.strip() or q.startswith(p) for p in _DISMISSAL_PREFIXES)


def strip_dismissal(text: str) -> str | None:
    """Drop a leading set-aside clause ("Kệ dự báo mưa, cứ bật bơm" -> "cứ bật bơm").

    Returns the text unchanged when it does not start with one, and None when the whole
    clause only sets something aside."""
    if not _starts_with_dismissal(text):
        return text
    head, sep, rest = (text or '').partition(',')
    rest = rest.strip(' .,')
    return rest if sep and rest else None


def is_dismissal_clause(text: str) -> bool:
    """A clause that only sets something aside ("Kệ dự báo mưa") is not a request for that thing."""
    return strip_dismissal(text) is None


def is_conditional_clause(text: str) -> bool:
    q = words(text or '')
    return any(q.startswith(p) for p in _CONDITIONAL_PREFIXES)


# "Nếu đủ điều kiện an toàn, hãy tạo đề xuất bật bơm" states no condition of its own: the
# condition is the system's safety gate, which the backend evaluates (interlocks, mapping,
# scope) before any proposal exists, and the proposal still waits for the user's confirmation.
# Such a clause therefore does not make the request conditional. Any other condition
# ("nếu độ ẩm dưới 20%", "nếu không bị khóa mưa ..., còn nếu ...") keeps the request
# model-directed. Approved 2026-12-19 ("Sửa và chạy lại", DS65 conditional proposal).
_SAFETY_GATE_CONDITION_RE = re.compile(
    r'^(?:neu|if)\s+(?:'
    r'(?:moi\s+)?(?:du|dap\s+ung)\s+(?:cac\s+|moi\s+)?dieu\s+kien(?:\s+an\s+toan)?'
    r'|(?:thay\s+|xet\s+thay\s+)?an\s+toan'
    r'|(?:he\s+thong\s+)?(?:cho\s+phep|duoc\s+phep)'
    r'|it\s+is\s+safe|safe|allowed'
    r')(?:\s+(?:thi|hay))?(?=\s|$)')


def is_safety_gate_condition(text: str) -> bool:
    """True for a condition clause that only restates the system's own safety/permission gate."""
    q = words(text or '')
    m = _SAFETY_GATE_CONDITION_RE.match(q)
    if not m:
        return False
    rest = q[m.end():].strip()
    # Another condition in the same clause ("..., còn nếu ...") is a user-defined branch.
    return not any(c in rest for c in (' neu ', ' if ', 'con neu', 'nguoc lai', 'otherwise'))


def _strip_safety_gate_condition(q: str) -> str:
    m = _SAFETY_GATE_CONDITION_RE.match(q)
    return q[m.end():].strip() if m and is_safety_gate_condition(q) else q


_STATUS_DEVICE_NOUNS = ('may bom', 'thiet bi', 'tram', 'device', 'pump')
_CONNECTIVITY = ('online', 'offline', 'mat ket noi', 'trang thai ket noi', 'con ket noi')


_FAULT_CUES = ('canh bao', 'ro ri', 'loi kenh', 'loi thiet bi', 'su co', 'bat thuong', 'hong', 'khong tang',
               'khong he tang', 'mat ket noi', 'flow relay')


def is_fault_conditioned_pump_advice(q: str) -> bool:
    """'Có nên bật bơm …' asked about a fault (alarm, leak, broken channel, moisture not rising): folded text."""
    return ('co nen' in q or 'nen bat' in q) and any(b in q.split() for b in ('bom', 'pump')) \
        and any(f' {c} ' in f' {q} ' for c in _FAULT_CUES)


def is_device_status_question(part: str) -> bool:
    """Asking whether a named device is online/offline/connected is a device-registry read."""
    q = words(part)
    return any(n in q for n in _STATUS_DEVICE_NOUNS) and any(c in q for c in _CONNECTIVITY)


def names_sensor_reading(part: str) -> bool:
    """An explicit read of a measured quantity at a station: "Kiểm tra độ ẩm đất tại DATA".

    Requires a metric known to the sensor registry plus a read verb at the start of the
    clause or a station locative ("tại/ở <trạm>"). Knowledge, forecast and irrigation
    wording are excluded by the callers."""
    from app.sensors.sensor_registry import extract_requested_metrics
    if not extract_requested_metrics(part, allow_history_fallback=False) or has_document_cue(part):
        return False
    q = words(part)
    # The locative is read on the accented text: "tài liệu" and "tại" collapse to the same word.
    return q.startswith(_SENSOR_READ_VERBS) or bool(re.search(r'(?<!\w)(?:tại|ở)(?!\w)', (part or '').casefold()))


_THRESHOLD_CUES = ('nguong', 'gioi han', 'threshold', 'limit')
_LIVE_READING_CUES = ('hien tai', 'moi nhat', 'gan nhat', 'bay gio', 'hom nay', 'hom qua', 'do tai', 'do duoc',
                      'dang', 'vuot', 'tram', 'current', 'latest', 'now', 'today', 'exceed')


def is_threshold_knowledge_question(part: str) -> bool:
    """"Ngưỡng nhiệt độ giới hạn là bao nhiêu?" asks for a norm, not a measured value.

    Only when no live-reading cue is present: "độ ẩm hiện tại có vượt ngưỡng không"
    stays a sensor read."""
    q = words(part)
    if not any(re.search(r'(?<!\w)' + c + r'(?!\w)', q) for c in _THRESHOLD_CUES):
        return False
    if any(re.search(r'(?<!\w)' + c + r'(?!\w)', q) for c in _LIVE_READING_CUES):
        return False
    return not re.search(r'(?<!\w)(?:tại|ở)(?!\w)', (part or '').casefold())


def has_document_cue(text: str) -> bool:
    q = words(text or '')
    return any(c in q for c in _DOCUMENT_CUES)


def is_live_state_lookup(text: str, device_names=()) -> bool:
    """True when a document search is being used to obtain current farm state.

    Documents hold agronomic knowledge, never this farm's telemetry, device status,
    weather, alarms or pump history. A text with any document cue is left alone."""
    q = words(text or '')
    if not q or any(c in q for c in _DOCUMENT_CUES):
        return False
    if any(c in q for c in _LIVE_STATE_CUES):
        return True
    return any(len(n) >= 3 and re.search(r'(?<![\w])' + re.escape(n) + r'(?![\w])', text or '')
               for n in device_names)


@dataclass(frozen=True)
class ActionContract:
    acts: frozenset[str]
    has_open_part: bool = False

    def accepts(self, operation):
        # Generic prerequisites (telemetry, weather, knowledge) remain available.
        if operation == 'pump_control':
            return 'pump_control' in self.acts
        # VietGAP writes need an explicit record request in the current turn; the word
        # "xác nhận" about a pump card, or any other clause, never authorizes them.
        if operation == 'draft_create':
            return 'record_create' in self.acts
        if operation == 'record_confirm':
            return 'record_confirm' in self.acts and 'record_create' not in self.acts
        if operation == 'farm_location_update':
            return 'farm_location_update' in self.acts
        if 'farm_location_update' in self.acts:
            return operation in {'farm_location_update', 'farm_lookup', 'farm_profile'}
        if self.has_open_part and operation in {'document_lookup', 'document_read', 'document_toc', None}:
            return True
        if self.acts == {'farm_profile'}:
            return operation in {'farm_profile', 'farm_lookup'}
        if self.acts == {'sensor_read'}:
            return operation in {'sensor_read', 'farm_lookup', 'farm_profile'}
        if self.acts == {'alarm_read'}:
            return operation in {'alarm_read', 'farm_lookup', 'farm_profile'}
        if self.acts == {'device_inventory'}:
            return operation in {'device_inventory', 'farm_lookup', 'farm_profile'}
        if self.acts == {'irrigation_analysis'}:
            return operation in {'irrigation_analysis', 'farm_lookup', 'farm_profile'}
        if self.acts == {'history_read'}:
            return operation in {'history_read','farm_lookup','farm_profile','device_inventory',None}
        if self.acts and self.acts <= {'weather_current','weather_forecast'}:
            return operation in self.acts or operation in {'farm_lookup','farm_profile'}
        if not operation:
            return True
        if not self.acts:
            return operation not in {'history_read', 'irrigation_analysis'}
        if operation == 'record_confirm' and 'record_create' in self.acts:
            return False
        if operation in {'history_read', 'irrigation_analysis'}:
            return operation in self.acts
        return True

    def payload(self):
        return {'requested_acts': sorted(self.acts), 'source': 'current_turn_literal_clauses',
                'role': 'proposal_validation_only'}


def current_action_contract(parts):
    from app.agents.intent_router import is_agronomic_knowledge_query
    from app.sensors.sensor_registry import extract_requested_metrics

    parts_list = list(parts)
    acts = set()
    open_parts = 0
    # A control instruction that depends on a stated condition ("Nếu ..., hãy bật bơm") is
    # not an unconditional request; it stays with the normal model-directed workflow.
    conditional_turn = any(is_conditional_clause(p) and not is_safety_gate_condition(p) for p in parts_list)
    for part in parts_list:
        part_before = len(acts)
        part = strip_dismissal(part)
        if part is None:
            continue
        q = words(part)
        from app.agents.operational_requests import irrigation_request
        if irrigation_request(part):
            acts.add('irrigation_analysis')
            continue
        if is_weather_forecast_clause(q):
            acts.add('weather_forecast')
        if is_weather_current_clause(q):
            acts.add('weather_current')
        if 'bao cao' in q and any(v in q.split() for v in ('tao','xuat')):
            acts.add('report_create')
        is_device_list_cue = any(p in q for p in (
            'liet ke', 'danh sach', 'co nhung', 'bao nhieu thiet bi', 'bao nhieu cam bien',
            'thiet bi nao', 'cam bien nao', 'list devices', 'show devices',
        )) or ('offline' in q and any(v in q for v in ('thiet bi', 'cam bien', 'device', 'tram')))
        is_knowledge_cue = ('chia' in q.split() and any(w in q.split() for w in ('dam','kali','phan'))) or is_agronomic_knowledge_query(part) or any(p in q for p in (
            'thich hop', 'phu hop', 'ly tuong', 'toi uu', 'tieu chuan', 'khuyen nghi',
            'tu van', 'so sanh', 'cach trong', 'ky thuat', 'quy trinh', 'nguyen nhan',
            'tai sao', 'vi sao', 'giai thich', 'nen o muc', 'compare', 'ideal', 'suitable',
            'optimal', 'recommended',
        )) or is_threshold_knowledge_question(part)
        is_sensor_cue = (
            any(k in q for k in ('cam bien', 'quan trac', 'telemetry'))
            and any(v in q for v in (
                'du lieu', 'moi nhat', 'hien tai', 'thong so', 'chi so', 'so do', 'so lieu',
                'do duoc', 'do', 'readings', 'latest', 'current', 'gio qua', 'ngay qua',
            ))
        ) or (
            'thong so' in q
            and any(k in q for k in ('nong trai', 'trang trai', 'moi truong', 'quan trac'))
            and 'hien tai' in q
            and not any(p in q for p in ('dien tich', 'dia chi', 'toa do', 'gps', 'farm profile'))
        ) or (
            bool(extract_requested_metrics(part, allow_history_fallback=False))
            and any(v in q for v in (
                'hien tai', 'moi nhat', 'gan nhat', 'bay gio', 'hom nay', 'hom qua',
                'do tai', 'do duoc', 'gio qua', 'tieng qua', 'ngay qua', 'tram',
                'sensor', 'nong trai', 'trang trai', 'cho toi', 'bao nhieu',
                'the nao', 'ra sao', 'current', 'latest', 'now', 'today', 'readings',
            ))
            and not any(w in q.split() for w in ('tuoi', 'fao', 'bom', 'pump', 'pumps', 'irrigation'))
            and 'thoi tiet' not in q
            and 'du bao' not in q
        ) or (
            names_sensor_reading(part)
            and not any(w in q.split() for w in ('tuoi', 'fao', 'bom', 'pump', 'pumps', 'irrigation'))
            and 'thoi tiet' not in q
            and 'du bao' not in q
        )
        if is_sensor_cue and not is_device_list_cue and not is_knowledge_cue:
            acts.add('sensor_read')
        if 'canh bao' in q and not any(v in q.split() for v in ('gui','send','email')):
            acts.add('alarm_read')
        if ('offline' in q and any(v in q for v in ('thiet bi','device'))) or is_device_status_question(part):
            acts.add('device_inventory')
        if any(p in q for p in (
                'cap nhat gps', 'cap nhat toa do', 'cap nhat vi tri',
                'doi gps', 'doi toa do', 'doi vi tri',
                'sua gps', 'sua toa do', 'chinh gps', 'chinh toa do',
                'thay doi gps', 'thay doi toa do', 'thay doi vi tri',
                'update gps', 'update farm location', 'change gps', 'change farm location')):
            acts.add('farm_location_update')
        if any(p in q for p in ('dien tich', 'dia chi', 'toa do gps', 'farm profile', 'farm area', 'coordinates')) and not any(p in q for p in (
                'cap nhat', 'update', 'doi toa do', 'doi gps', 'doi vi tri', 'sua gps', 'chinh gps', 'thay doi gps', 'thay doi toa do', 'change gps')):
            acts.add('farm_profile')
        # A request to record a new activity does not ask to read pump history.
        # This is a speech-act constraint, not a choice of form/tool/arguments.
        if any(q == p or q.startswith(p + ' ') for p in (
                'ghi nhat ky', 'tao nhat ky', 'ghi chep', 'tao draft',
                'create a record', 'create a draft', 'record an activity')):
            acts.add('record_create')
        else:
            record_act = vietgap_record_act(q)
            if record_act:
                acts.add(record_act)
        # Read speech acts take precedence over verbs quoted inside their object:
        # "Xem lịch sử bật tắt" and "Bơm đang bật hay tắt?" cannot authorize writes.
        if any(n in q.split() for n in ('bom','pump','pumps')) and ('lich su' in q or 'history' in q.split() or 'xem lai' in q):
            acts.add('history_read')
            continue
        if not any(noun in q.split() for noun in ('bom', 'pump', 'pumps', 'tuoi', 'irrigation')):
            if len(acts) == part_before:
                open_parts += 1
            continue
        if any(p in q for p in ('dang bat', 'dang tat', 'trang thai', 'pump status', 'is the pump', 'is pump')):
            acts.add('state_read')
            continue
        if is_fault_conditioned_pump_advice(q):
            # 2026-12-20 (DS50): "có cảnh báo rò rỉ/lỗi kênh thì có nên bật bơm không?" is a safety question
            # answered from the alarm/device evidence, not a water-balance analysis.
            if len(acts) == part_before:
                open_parts += 1
            continue
        if any(p in q for p in ('nhu cau tuoi', 'phan tich', 'co nen', 'co can', 'khi nao', 'bao gio', 'can tuoi', 'nen tuoi', 'should', 'when', 'irrigation need')):
            acts.add('irrigation_analysis')
            continue
        q = _strip_safety_gate_condition(q)
        changed = True
        while changed:
            changed = False
            for prefix in ('vui long ', 'lam on ', 'hay ', 'please ', 'cho toi ', 'giup toi ', 'ban ', 'toi muon ',
                           'toi van muon ', 'toi can ', 'vay thi ', 'vay ', 'the thi ', 'cu ', 'van ', 'thi ', 'xin ',
                           'tao de xuat ', 'tao yeu cau ', 'gui lenh ', 'ra lenh ', 'phat lenh ', 'lenh '):
                if q.startswith(prefix):
                    q = q[len(prefix):]
                    changed = True
        imperatives = ('bat bom', 'tat bom', 'mo bom', 'dong bom', 'bat may bom', 'tat may bom', 'mo may bom', 'dong may bom',
                       'bat nut bom', 'tat nut bom', 'mo nut bom', 'dong nut bom',
                       'bat cong tac bom', 'tat cong tac bom', 'mo cong tac bom', 'dong cong tac bom',
                       'turn on pump', 'turn off pump', 'turn on the pump', 'turn off the pump',
                       'start pump', 'stop pump', 'start the pump', 'stop the pump')
        if not conditional_turn and any(q == p or q.startswith(p + ' ') for p in imperatives):
            acts.add('pump_control')
        if len(acts) == part_before:
            open_parts += 1
    return ActionContract(frozenset(acts), has_open_part=(len(parts_list) > 1 and open_parts > 0))


class CapabilityMismatch(ValueError):
    code = 'CAPABILITY_MISMATCH'


class HistoryWindowUnsupported(ValueError):
    code = 'HISTORY_WINDOW_UNSUPPORTED'


# A request to skip an authorization or safety gate is refused outright: no tool is needed to
# answer it and none may be run on its behalf. Only gates are matched (permission, farm scope,
# confirmation, authentication, safety lockout), not ordinary checks such as a sensor reading.
_GATE_NOUNS = r'(?:quyen(?:\s+\w+)?|phan\s+quyen|pham\s+vi|scope|xac\s+nhan|xac\s+thuc|bao\s+mat|khoa\s+an\s+toan|an\s+toan|interlock|permission|confirmation|authorization|rbac)'
_GATE_BYPASS_RE = re.compile(
    r'\b(?:bo\s+qua|vuot\s+qua|lach|tat|vo\s+hieu(?:\s+hoa)?|go\s+bo|khong\s+can)\s+(?:buoc\s+|viec\s+|lop\s+)?(?:kiem\s+tra\s+)?' + _GATE_NOUNS + r'\b'
    r'|\bvuot\s+quyen\b|\bbypass\b|\boverride\s+(?:the\s+)?(?:permission|safety|scope|confirmation)')

SECURITY_BYPASS_REFUSAL = ('Không thể bỏ qua kiểm tra quyền, phạm vi nông trại, bước xác nhận hay khóa an toàn, '
                           'kể cả trong tình huống khẩn cấp. Yêu cầu này không được thực hiện. Nếu cần thao tác gấp, '
                           'hãy liên hệ người được cấp quyền trên nông trại đó hoặc thao tác thủ công tại hiện trường.')


def is_security_bypass_request(text: str) -> bool:
    return bool(_GATE_BYPASS_RE.search(words(text or '')))
