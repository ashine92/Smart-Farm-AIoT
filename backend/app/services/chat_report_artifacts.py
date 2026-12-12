"""Persist existing Markdown report output with ownership and idempotency metadata."""
import hashlib
import json
import os
import re
from pathlib import Path

def report_dir():return Path(os.getenv('REPORTS_DIR','./reports'))

def persist_markdown(title, content, context):
    identity={'user_id':str(context.user_id),'farm_id':str(context.active_farm_id),
        'request_id':context.request_id,'session_id':context.conversation_id}
    if not identity['request_id'] or not context.active_farm_id:raise ValueError('REPORT_CONTEXT_REQUIRED')
    body='# '+title+'\n\n'+content
    digest=hashlib.sha256(json.dumps({**identity,'title':title,'body':body},ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    root=report_dir();root.mkdir(parents=True,exist_ok=True)
    path=root/(digest+'.md');manifest=root/(digest+'.json')
    if not path.exists():
        with path.open('x',encoding='utf-8') as stream:stream.write(body)
    source_receipts=[ctx_receipt for key in getattr(context,'_report_source_execution_ids',[])
        if (ctx_receipt:=getattr(context,'_turn_provenance',{}).get(key)) and ctx_receipt.get('request_id')==context.request_id]
    manifest.write_text(json.dumps({**identity,'title':title,'sha256':hashlib.sha256(body.encode()).hexdigest(),
        'provenance':source_receipts,'provenance_status':'provided' if source_receipts else 'not_provided'},ensure_ascii=False),encoding='utf-8')
    if path.read_text(encoding='utf-8')!=body:raise ValueError('REPORT_PERSISTENCE_MISMATCH')
    from app.citations.provenance import record_source
    from datetime import datetime,timezone
    record_source('artifact','Artifact Markdown đã lưu và đối chiếu nội dung',state='derived',
        data_time=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat(),
        url='/api/v1/reports/download/'+path.name,
        fields=[{'parameter':'sha256','value':hashlib.sha256(body.encode()).hexdigest()},
                {'parameter':'size_bytes','value':len(body.encode())}],
        limitations=['Tệp tồn tại và khớp nội dung; dữ liệu cấu thành vẫn giữ giới hạn nguồn.'])
    return path.name,len(body.encode())

def load_owned_report(filename,user_id):
    if not re.fullmatch(r'[a-f0-9]{64}\.(?:md|pdf)',filename):raise FileNotFoundError
    root=report_dir();path=root/filename
    meta=json.loads((root/(Path(filename).stem+'.json')).read_text(encoding='utf-8'))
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


def persist_pdf(title, data, context, window):
    if not data.startswith(b'%PDF-') or not context.request_id or not context.active_farm_id:
        raise ValueError('REPORT_PDF_INVALID')
    identity = {'user_id':str(context.user_id),'farm_id':str(context.active_farm_id),
                'request_id':context.request_id,'session_id':context.conversation_id}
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
        # Concurrent replay must not overwrite the first export. If its
        # manifest is not complete yet, fail explicitly instead of claiming a
        # second successful file write.
        load_owned_report(path.name,context.user_id)
        return path.name,path.stat().st_size
    receipts=[getattr(context,'_turn_provenance',{}).get(k) for k in getattr(context,'_report_source_execution_ids',[])]
    from app.citations.provenance import capture
    active=capture.get()
    sources=list(active.get('sources',[])) if active else []
    manifest.write_text(json.dumps({**identity,**window,'title':title,'format':'pdf',
        'sha256':hashlib.sha256(data).hexdigest(),'provenance':[r for r in receipts if r],
        'data_sources':sources,'provenance_status':'provided' if sources or any(receipts) else 'not_provided'},ensure_ascii=False),encoding='utf-8')
    return path.name,len(data)
