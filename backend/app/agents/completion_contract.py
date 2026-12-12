"""Output obligations, never a router. Prerequisites remain model-selected.

A successful lookup is not an artifact, a draft, an email or document content.
Unknown requests keep the existing evidence checks.
"""
from app.agents.action_contract import words

def required_outcome(part):
    q=words(part)
    if 'nhap' in q and any(v in q.split() for v in ('tao','lap')): return 'draft_create'
    if 'bao cao' in q and any(v in q.split() for v in ('tao','xuat')): return 'report_create'
    from app.agents.action_contract import current_action_contract
    if current_action_contract([part]).acts == {'farm_profile'}: return 'farm_profile'
    from app.sensors.sensor_registry import extract_requested_metrics
    if extract_requested_metrics(part,allow_history_fallback=False) and any(p in q for p in ('moi nhat','tai trang trai','cho toi','latest readings')):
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
    if 'cam bien' in q and ('du lieu' in q or 'moi nhat' in q): return 'sensor_read'
    if 'canh bao' in q and 'email' not in q and 'thong bao' not in q: return 'alarm_read'
    return None

def satisfies(part, operation, data):
    expected=required_outcome(part)
    if not expected:return True
    if expected=='content_summary':return operation=='document_read' and isinstance(data,dict) and data.get('read_scope')=='ordered_chunks' and bool(data.get('chunks'))
    if expected!=operation:return False
    if not isinstance(data,dict):return expected in {'sensor_read','alarm_read'} and isinstance(data,list)
    if data.get('status') in {'clarification_required','not_found','skipped','MISSING_FIELDS'}:return False
    if expected=='document_read':return data.get('read_scope')=='ordered_chunks' and 'chunks' in data
    if expected=='report_create':return data.get('status')=='success' and bool(data.get('download_url'))
    if expected=='draft_create':return data.get('status')=='DRAFT_READY'
    if expected=='email_send':return data.get('type')=='email' and data.get('status') in {'sent','accepted'}
    return True
