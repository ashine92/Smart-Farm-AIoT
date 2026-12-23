"""Output obligations, never a router. Prerequisites remain model-selected.

A successful lookup is not an artifact, a draft, an email or document content.
Unknown requests keep the existing evidence checks.
"""
from app.agents.action_contract import words, is_weather_forecast_clause, is_weather_current_clause


def is_agronomic_advisory_clause(part: str) -> bool:
    q = words(part)
    if any(p in q for p in ('vietgap', 'ghi nhat ky', 'tao nhat ky', 'tao draft', 'bieu mau')):
        return False
    return any(
        p in q for p in (
            'bon phan', 'phan bon', 'lieu luong phan', 'chia phan', 'quy trinh bon',
            'nguong chuan', 'tieu chuan canh tac', 'ky thuat canh tac', 'cach bon',
        )
    )


def required_outcome(part):
    from app.agents.action_contract import strip_dismissal, names_sensor_reading
    part = strip_dismissal(part)
    if part is None: return None
    q=words(part)
    from app.agents.operational_requests import irrigation_request
    if irrigation_request(part): return 'irrigation_analysis'
    if any(n in q.split() for n in ('bom','pump','pumps')) and any(p in q for p in ('lich su','history','xem lai')): return 'history_read'
    if is_weather_forecast_clause(q): return 'weather_forecast'
    if is_weather_current_clause(q): return 'weather_current'
    if 'nhap' in q and any(v in q.split() for v in ('tao','lap')): return 'draft_create'
    if 'bao cao' in q and any(v in q.split() for v in ('tao','xuat')): return 'report_create'
    from app.agents.action_contract import current_action_contract
    if current_action_contract([part]).acts == {'farm_profile'}: return 'farm_profile'
    from app.sensors.sensor_registry import extract_requested_metrics
    is_device_list_cue = any(p in q for p in (
        'liet ke', 'danh sach', 'co nhung', 'bao nhieu thiet bi', 'bao nhieu cam bien',
        'thiet bi nao', 'cam bien nao', 'list devices', 'show devices',
    ))
    is_knowledge_cue = any(p in q for p in (
        'thich hop', 'phu hop', 'ly tuong', 'toi uu', 'tieu chuan', 'khuyen nghi',
        'tu van', 'so sanh', 'cach trong', 'ky thuat', 'quy trinh', 'nen o muc',
    ))
    # Pump-state contract (2026-12-20, DS46): "trạng thái máy bơm" (on/off, online/offline, last seen) is the
    # device record read by database.get_devices, not a telemetry series; the registry's `pump` metric alone
    # does not make a part a sensor read. query_sensors serves only parts naming a measured quantity.
    measured = [m for m in extract_requested_metrics(part, allow_history_fallback=False) if m != 'pump']
    if (
        measured
        and (any(p in q for p in ('moi nhat', 'hien tai', 'tai trang trai', 'tai nong trai', 'cho toi', 'gio qua', 'ngay qua', 'latest readings', 'current'))
             or (names_sensor_reading(part) and not any(w in q.split() for w in ('tuoi', 'fao', 'bom', 'pump', 'pumps', 'irrigation'))))
        and not is_knowledge_cue
        and 'thoi tiet' not in q
        and 'du bao' not in q
    ):
        return 'sensor_read'
    if 'email' in q and 'gui' in q.split(): return 'email_send'
    if 'danh dau' in q and 'da doc' in q: return 'notification_mark_read'
    if 'thong bao' in q and any(v in q for v in ('hien thi','liet ke','chua doc')): return 'notification_list'
    if 'tai khoan' in q:
        if 'liet ke' in q or 'danh sach' in q: return 'user_list'
        if 'thong tin' in q or 'chi tiet' in q: return 'user_detail'
    if 'muc luc' in q: return 'document_toc'
    if 'doc tai lieu' in q: return 'document_read'
    if 'tom tat' in q and ('noi dung' in q or 'tai lieu' in q):return 'content_summary'
    if 'vietgap' in q and 'day du' in q: return 'record_completeness'
    if 'bieu mau' in q and 'vietgap' in q: return 'record_form'
    if (
        not is_device_list_cue
        and not is_knowledge_cue
        and ('cam bien' in q or 'quan trac' in q or 'telemetry' in q or ('thong so' in q and any(k in q for k in ('nong trai', 'trang trai', 'moi truong'))))
        and any(p in q for p in ('du lieu', 'moi nhat', 'hien tai', 'thong so', 'chi so', 'so do', 'so lieu', 'readings', 'latest', 'current'))
    ):
        return 'sensor_read'
    if 'canh bao' in q and 'email' not in q and 'thong bao' not in q: return 'alarm_read'
    from app.agents.action_contract import is_device_status_question
    if is_device_status_question(part): return 'device_inventory'
    return None

def _rain_total_answers(part, data):
    """A rain question is answered by a rain total the source returned for at least the requested horizon,
    even when the hourly series is incomplete (the total is the source's own aggregate, not summed here)."""
    import re as _re
    from app.agents.action_contract import words as _words
    if not _re.search(r'\b(?:mua|rain)\b', _words(part or '')):
        return False
    requested = (data.get('coverage') or {}).get('requested') or data.get('hours_ahead')
    for key, value in data.items():
        m = _re.fullmatch(r'total_rain_(\d+)h_mm', str(key))
        if m and isinstance(value, (int, float)) and (not requested or int(m[1]) >= int(requested)):
            return True
    return False


def satisfies(part, operation, data):
    expected=required_outcome(part)
    if not expected:
        if is_agronomic_advisory_clause(part):
            return operation in {'document_lookup', 'document_read', 'document_toc', None}
        return True
    if expected=='content_summary':return operation=='document_read' and isinstance(data,dict) and data.get('read_scope')=='ordered_chunks' and bool(data.get('chunks'))
    if expected!=operation:return False
    if not isinstance(data,dict):return expected in {'sensor_read','alarm_read','device_inventory'} and isinstance(data,list)
    if data.get('coverage',{}).get('complete') is False and not _rain_total_answers(part,data):return False
    if data.get('status') in {'clarification_required','not_found','skipped','MISSING_FIELDS'}:return False
    if expected=='document_read':return data.get('read_scope')=='ordered_chunks' and 'chunks' in data
    if expected=='report_create':return data.get('status')=='success' and bool(data.get('download_url'))
    if expected=='draft_create':return data.get('status')=='DRAFT_READY'
    if expected=='email_send':return data.get('type')=='email' and data.get('status') in {'sent','accepted'}
    return True
