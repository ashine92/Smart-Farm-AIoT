"""Persist existing Markdown report output with ownership and idempotency metadata."""
import hashlib
import json
import os
import re
from pathlib import Path

def report_dir():return Path(os.getenv('REPORTS_DIR','./reports'))

def _resolve_report_identity(context, farm_id_override=None):
    eff_farm = farm_id_override or getattr(context, 'active_farm_id', None)
    if not eff_farm:
        allowed = getattr(context, 'allowed_farm_ids', None) or set()
        if len(allowed) == 1:
            eff_farm = next(iter(allowed))
    req_id = getattr(context, 'request_id', None)
    user_id = getattr(context, 'user_id', None)
    return {
        'user_id': str(user_id) if user_id else '',
        'farm_id': str(eff_farm) if eff_farm else '',
        'request_id': str(req_id) if req_id else '',
        'session_id': getattr(context, 'conversation_id', None),
    }


def persist_markdown(title, content, context, farm_id_override=None):
    identity = _resolve_report_identity(context, farm_id_override=farm_id_override)
    if not identity['request_id'] or not identity['farm_id'] or not identity['user_id']:
        raise ValueError('REPORT_CONTEXT_REQUIRED')
    body='# '+title+'\n\n'+content
    body_bytes = body.encode('utf-8')
    body_sha = hashlib.sha256(body_bytes).hexdigest()
    digest=hashlib.sha256(json.dumps({**identity,'title':title,'body':body},ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    root=report_dir();root.mkdir(parents=True,exist_ok=True)
    path=root/(digest+'.md');manifest=root/(digest+'.json')
    if not path.exists():
        with path.open('xb') as stream:stream.write(body_bytes)
    source_receipts=[ctx_receipt for key in getattr(context,'_report_source_execution_ids',[])
        if (ctx_receipt:=getattr(context,'_turn_provenance',{}).get(key)) and ctx_receipt.get('request_id')==context.request_id]
    manifest.write_text(json.dumps({**identity,'title':title,'format':'markdown','sha256':body_sha,
        'provenance':source_receipts,'provenance_status':'provided' if source_receipts else 'not_provided'},ensure_ascii=False),encoding='utf-8')
    if path.read_bytes()!=body_bytes:raise ValueError('REPORT_PERSISTENCE_MISMATCH')
    from app.citations.provenance import record_source
    from datetime import datetime,timezone
    record_source('artifact','Artifact Markdown đã lưu và đối chiếu nội dung',state='derived',
        data_time=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
        url='/api/v1/reports/download/'+path.name,
        fields=[{'parameter':'sha256','value':body_sha},
                {'parameter':'size_bytes','value':len(body_bytes)}],
        limitations=['Tệp tồn tại và khớp nội dung; dữ liệu cấu thành vẫn giữ giới hạn nguồn.'])
    return path.name,len(body_bytes)


def load_owned_report(filename,user_id):
    if not re.fullmatch(r'[a-f0-9]{64}\.(?:md|pdf|xlsx)',filename):raise FileNotFoundError
    root=report_dir();path=root/filename
    manifest_path = root/(Path(filename).stem+'.json')
    if not manifest_path.is_file():
        raise FileNotFoundError
    meta=json.loads(manifest_path.read_text(encoding='utf-8'))
    if str(meta['user_id'])!=str(user_id):raise PermissionError
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=meta['sha256']:raise FileNotFoundError
    return path,meta


def previous_calendar_month(now=None):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    now = now or datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
    end = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    start = (end - timedelta(days=1)).replace(day=1)
    return {'from_date':start.isoformat(), 'to_date':(end-timedelta(microseconds=1)).isoformat()}


def persist_pdf(title, data, context, window, farm_id_override=None):
    identity = _resolve_report_identity(context, farm_id_override=farm_id_override)
    if not data.startswith(b'%PDF-') or not identity['request_id'] or not identity['farm_id'] or not identity['user_id']:
        raise ValueError('REPORT_PDF_INVALID')
    key = hashlib.sha256(json.dumps({**identity,'title':title,**window}, sort_keys=True).encode()).hexdigest()
    root=report_dir(); root.mkdir(parents=True,exist_ok=True)
    path=root/(key+'.pdf'); manifest=root/(key+'.json')
    # Replay returns the first completed artifact, not a second export.
    if path.exists() and manifest.exists():
        load_owned_report(path.name, context.user_id)
        return path.name, path.stat().st_size
    try:
        with path.open('xb') as stream:stream.write(data)
    except FileExistsError:
        load_owned_report(path.name,context.user_id)
        return path.name,path.stat().st_size
    receipts=[getattr(context,'_turn_provenance',{}).get(k) for k in getattr(context,'_report_source_execution_ids',[])]
    from app.citations.provenance import capture, record_source
    from datetime import datetime, timezone
    active=capture.get()
    sources=list(active.get('sources',[])) if active else []
    sha = hashlib.sha256(data).hexdigest()
    manifest.write_text(json.dumps({**identity,**window,'title':title,'format':'pdf',
        'sha256':sha,'provenance':[r for r in receipts if r],
        'data_sources':sources,'provenance_status':'provided' if sources or any(receipts) else 'not_provided'},ensure_ascii=False),encoding='utf-8')
    record_source('artifact','Artifact PDF đã lưu và đối chiếu nội dung',state='derived',
        data_time=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
        url='/api/v1/reports/download/'+path.name,
        fields=[{'parameter':'sha256','value':sha},{'parameter':'size_bytes','value':len(data)}],
        limitations=['Tệp PDF tồn tại và khớp băm SHA-256; dữ liệu cấu thành vẫn giữ giới hạn nguồn.'])
    return path.name,len(data)


def persist_excel(title, data, context, window, farm_id_override=None):
    identity = _resolve_report_identity(context, farm_id_override=farm_id_override)
    if not data.startswith(b'PK') or not identity['request_id'] or not identity['farm_id'] or not identity['user_id']:
        raise ValueError('REPORT_EXCEL_INVALID')
    key = hashlib.sha256(json.dumps({**identity,'title':title,'format':'excel',**window}, sort_keys=True).encode()).hexdigest()
    root=report_dir(); root.mkdir(parents=True,exist_ok=True)
    path=root/(key+'.xlsx'); manifest=root/(key+'.json')
    if path.exists() and manifest.exists():
        load_owned_report(path.name, context.user_id)
        return path.name, path.stat().st_size
    try:
        with path.open('xb') as stream:stream.write(data)
    except FileExistsError:
        load_owned_report(path.name,context.user_id)
        return path.name,path.stat().st_size
    receipts=[getattr(context,'_turn_provenance',{}).get(k) for k in getattr(context,'_report_source_execution_ids',[])]
    from app.citations.provenance import capture, record_source
    from datetime import datetime, timezone
    active=capture.get()
    sources=list(active.get('sources',[])) if active else []
    sha = hashlib.sha256(data).hexdigest()
    manifest.write_text(json.dumps({**identity,**window,'title':title,'format':'excel',
        'sha256':sha,'provenance':[r for r in receipts if r],
        'data_sources':sources,'provenance_status':'provided' if sources or any(receipts) else 'not_provided'},ensure_ascii=False),encoding='utf-8')
    record_source('artifact','Artifact Excel đã lưu và đối chiếu nội dung',state='derived',
        data_time=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
        url='/api/v1/reports/download/'+path.name,
        fields=[{'parameter':'sha256','value':sha},{'parameter':'size_bytes','value':len(data)}],
        limitations=['Tệp Excel tồn tại và khớp băm SHA-256; dữ liệu cấu thành vẫn giữ giới hạn nguồn.'])
    return path.name,len(data)
