"""Runtime provenance attached at the existing registry/citation boundary.

No retrieval, HTTP requests, SQL inspection, authorization or tool selection here.
Only observed execution metadata and explicit structured result contracts are used.
"""
from contextvars import ContextVar
from datetime import datetime, timezone
import hashlib
import json
import math
import re
from urllib.parse import urlsplit, parse_qsl
from uuid import UUID, uuid4

from app.citations.models import ToolProvenance, ProvenanceSource
from app.citations.web_sources import valid_source_url
from app.citations.manager import sanitize_public_text
from app.mcp.core.types import MCPToolResult

capture = ContextVar('tool_provenance_capture', default=None)
SENSITIVE = re.compile(r'password|secret|token|credential|authorization|api.?key|image|base64|email|phone|connection|sql', re.I)
URL_SECRET = re.compile(r'token|secret|password|credential|authorization|api.?key|^key$|^sig$|signature|^sas$|^auth$|^code$|^x-amz-|^x-goog-',re.I)
SCOPE_KEYS = {'farm_id','device_id','station_id','channel_id','document_id','doc_id','batch_id',
              'notification_id','target_user_id',
              'form_code','plot_id','plot_reference',
              'start_ts','end_ts','start_date','end_date','date','days','hours','timezone','latitude','longitude',
              'limit','offset','page','page_size','unread_only','is_active','role','role_filter','granularity','hours_ahead'}


def now():
    return datetime.now(timezone.utc).isoformat()


def text(value, limit=1600):
    if not isinstance(value, (str, int, float, bool)):
        return None
    clean = sanitize_public_text(str(value))
    for match in re.findall(r'https?://[^\s<>"\']+',clean):
        try:
            if any(URL_SECRET.search(k) for k,_ in parse_qsl(urlsplit(match).query)):
                clean=clean.replace(match,'[Đã ẩn liên kết chứa thông tin xác thực]')
        except ValueError:pass
    clean = re.sub(r'''(?i)["']?(?:token|password|secret|api[_-]?key|authorization)["']?\s*[:=]\s*["']?[^\s,"'<>]+''','[Đã ẩn thông tin xác thực]',clean)
    if clean.startswith('data:') or 'base64,' in clean:
        return None
    if re.fullmatch(r'[A-Za-z0-9+/=]{512,}',clean):return '[Đã loại dữ liệu nhị phân]'
    return clean if len(clean) <= limit else clean[:limit] + ' … [đã rút gọn]'


def public_value(value, depth=0):
    if depth > 4:
        return None
    if isinstance(value, dict):
        return {str(k): public_value(v, depth+1) for k,v in list(value.items())[:40] if not SENSITIVE.search(str(k))}
    if isinstance(value, (list, tuple)):
        return [public_value(v, depth+1) for v in value[:24]] + ([{'omitted_items':len(value)-24,'note':'Danh sách đã rút gọn'}] if len(value)>24 else [])
    if isinstance(value,float) and not math.isfinite(value):return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return text(value)


def safe_url(value):
    if not isinstance(value, str):
        return None
    if re.fullmatch(r'/api/v1/knowledge/documents/[a-fA-F0-9-]{36}/(?:pdf|content)', value):
        return value
    if re.fullmatch(r'/api/v1/reports/download/[a-f0-9]{64}\.(?:md|pdf|xlsx)', value):
        return value
    if valid_source_url(value):
        parts = urlsplit(value)
        if URL_SECRET.search(parts.fragment) or any(URL_SECRET.search(key) for key,_ in parse_qsl(parts.query)):
            return None
        return value
    return None


def identity(kind, value):
    return kind + '_' + hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:24]


def scope_of(args, ctx):
    scope = {k:public_value(v) for k,v in args.items() if k in SCOPE_KEYS and v is not None}
    if 'farm_id' not in scope and ctx and ctx.active_farm_id:
        scope['farm_context_id'] = str(ctx.active_farm_id)  # context, not an applied query filter
    return scope


def record_source(source_type, label, *, provider=None, state='queried', verification='recorded_execution',
                  scope=None, data_time=None, fields=None, url=None, limitations=None, retrieved_at=None):
    active = capture.get()
    if active is None:
        return
    source = dict(source_type=source_type,label=text(label) or 'Nguồn chưa có nhãn',provider=text(provider),
                  data_mode='SIMULATED' if getattr(active['ctx'],'sandbox_fixture_id',None) else 'unspecified',
                  state=state,verification=verification,scope=public_value(scope or {}),data_time=text(data_time),
                  retrieved_at=text(retrieved_at) or now(),fields=public_value(fields or []),url=safe_url(url),
                  limitations=[text(v) for v in limitations or [] if text(v)])
    # Distinguish versions, observation times, query windows and fields. Query
    # timestamp is an attribute, never a substitute for observation time.
    source['source_id'] = identity('src',{k:v for k,v in source.items() if k!='retrieved_at' or source['data_time'] is None})
    if not any(s['source_id']==source['source_id'] for s in active['sources']):
        if len(active['sources']) < 160:
            active['sources'].append(source)
        else:
            active['omitted_sources'] += 1
    return source


def weather_receipt(provider, endpoint, parameters, data, *, cache=False, fetched_at=None):
    """Called beside a completed provider/cache read, with its real request."""
    current=data.get('current') or {}
    daily=data.get('daily') or {}
    hourly=data.get('hourly') or {}
    times=daily.get('time') or hourly.get('time') or []
    import httpx
    request_url=str(httpx.URL(endpoint,params=parameters))
    record_source('weather',provider + (' · cache' if cache else ''),provider=provider,state='forecast_model',
        scope={'request':public_value(parameters),'start':times[0] if times else None,'end':times[-1] if times else None,'cache':cache},
        data_time=current.get('time'),retrieved_at=fetched_at or now(),url=request_url,
        fields=[{'parameter':k,'unit':v,'value':(data.get(group.removesuffix('_units')) or {}).get(k)} for group in ('current_units','daily_units','hourly_units') for k,v in (data.get(group) or {}).items()],
        limitations=['Dữ liệu mô hình thời tiết, không phải số đo chắc chắn tại ruộng.'])
    record_reference({'title':'Open-Meteo Forecast API — contract tham số, đơn vị và thời gian',
        'url':'https://open-meteo.com/en/docs','verification':'declared',
        'supports':'Tài liệu API được code tham chiếu cho contract; không phải bằng chứng mưa/độ ẩm tại ruộng hoặc khuyến nghị canh tác.'})


def record_reference(reference):
    active=capture.get()
    if active is None:
        return
    allowed={'document_id','title','author','organization','version','publication_date','approval_status',
             'publication_status','content_hash','chunk_id','physical_page','printed_page','section','snippet',
             'verification','supports','url','source_id'}
    ref={k:public_value(v) for k,v in reference.items() if k in allowed and v is not None}
    ref['url']=safe_url(ref.get('url'))
    ref.setdefault('verification','declared')
    ref['source_id']=identity('ref',{k:v for k,v in ref.items() if k not in {'source_id','snippet'}})
    if not any(r['source_id']==ref['source_id'] for r in active['references']):
        if len(active['references'])<64: active['references'].append(ref)
        else: active['omitted_references']+=1


def document_reference(doc, *, snippet=None, chunk_id=None, page=None, section=None, supports=None):
    """Only call with a row already read under the caller's document policy."""
    record_reference({'document_id':str(doc.id),'title':doc.title,'author':getattr(doc,'author_or_organization',None),
        'organization':getattr(doc,'publisher',None),'version':getattr(doc,'version',None),
        'content_hash':getattr(doc,'content_hash',None),'publication_date':str(doc.publication_date) if getattr(doc,'publication_date',None) else None,
        'approval_status':getattr(doc,'approval_status',None),'publication_status':getattr(doc,'publication_status',None),
        'chunk_id':chunk_id,'physical_page':page,'section':section,'snippet':snippet,
        'verification':'retrieved' if snippet else 'catalog_metadata',
        'supports':supports or ('Đoạn đã truy xuất; chưa tự động xác nhận mọi khuyến nghị.' if snippet else 'Thông tin tài liệu đã đọc; chưa phải bằng chứng nội dung.'),
        'url':f'/api/v1/knowledge/documents/{doc.id}/content'})


def begin(tool, args, ctx, tool_call_id):
    active={'tool':tool,'args':dict(args),'ctx':ctx,'tool_call_id':tool_call_id,'execution_id':str(uuid4()),
            'started_at':now(),'sources':[],'references':[],'omitted_sources':0,'omitted_references':0}
    return active,capture.set(active)


def inherit_report_sources(ctx):
    active=capture.get()
    if not active or not ctx:return []
    selected=[]
    for execution_id in getattr(ctx,'_report_source_execution_ids',[]):
        receipt=getattr(ctx,'_turn_provenance',{}).get(execution_id)
        if not receipt or receipt['request_id']!=ctx.request_id:continue
        source_farm=receipt.get('scope',{}).get('farm_id') or receipt.get('scope',{}).get('farm_context_id')
        if source_farm and str(source_farm)!=str(ctx.active_farm_id):continue
        selected.append(receipt)
        active['sources'].extend(receipt['data_sources'])
        active['references'].extend(receipt['references'])
    if selected:
        active.setdefault('transformations',[]).append({'method':'Tổng hợp artifact từ các kết quả đã thu thập',
            'inputs':[r['execution_id'] for r in selected],'outputs':['report artifact'],
            'limitations':['Artifact kế thừa giới hạn của các dữ liệu cấu thành.']})
    return selected


def _payload(result):
    try:
        return json.loads('\n'.join(c.get('text','') for c in result.content if c.get('type')=='text'))
    except (TypeError,ValueError):
        return None


def _structured_sources(data, active, scope):
    """Use explicit producer contracts; no provider inferred from a tool name."""
    rows=data if isinstance(data,list) else [data] if isinstance(data,dict) else []
    for row in rows[:64]:
        if not isinstance(row,dict): continue
        prov=row.get('provenance')
        prov=prov if isinstance(prov,dict) else {}
        source=prov.get('source') or row.get('source')
        has_weather_receipt=any(s['source_type'] in {'weather','weather_cache'} and re.sub(r'[^a-z0-9]','',str(s.get('provider') or '').lower())==re.sub(r'[^a-z0-9]','',str(source or '').lower()) for s in active['sources'])
        if isinstance(source,str) and not has_weather_receipt:
            record_source('provider_result',source,provider=source,state=str(prov.get('data_origin') or 'reported'),
                verification='producer_reported',scope={**scope,**{k:public_value(row[k]) for k in ('device_id','station_id','channel_id','start_ts','end_ts','coord') if k in row}},
                data_time=prov.get('measurement_timestamp') if 'measurement_timestamp' in prov else row.get('observed_at') or row.get('recorded_at') or prov.get('recorded_at'),
                fields=[{'parameter':key,'value':public_value(row[key]),'unit':'raw %, chưa xác minh VWC' if key=='soil_moisture' else None}
                        for key in ('temperature','humidity','soil_moisture','pump','data_freshness') if key in row],
                limitations=['Nguồn do service trả về; không tự xác nhận hiệu chuẩn hoặc trạng thái thiết bị.'])
        if isinstance(row.get('standard_code'),str):
            record_reference({'title':row['standard_code'],'verification':'declared',
                'supports':'Số hiệu đang được schema biểu mẫu khai báo; chưa đối chiếu bản tiêu chuẩn trong lượt này.'})
        if row.get('draft_id'):
            record_source('application_draft','Bản nháp ứng dụng',state='draft',scope={**scope,'draft_id':row['draft_id']},
                limitations=['Chưa phải bản ghi được người dùng xác nhận hoặc chứng nhận VietGAP.'])
        if isinstance(prov,dict) and prov.get('data_origin'):
            active.setdefault('transformations',[]).append({'method':'Tổng hợp telemetry',
                'source':text(prov.get('source')),'outputs':['history','initial_observation','latest_observation'],
                'details':{k:public_value(row[k]) for k in ('telemetry_keys','initial_observation','latest_observation','gaps','pagination','start_ts','end_ts','channel_id') if k in row},
                'limitations':['Mẫu đầu không tự coi là lần chuyển trạng thái. Không suy diễn sự kiện trong khoảng mất dữ liệu.']})
        inputs=row.get('input_provenance')
        for item in inputs if isinstance(inputs,list) else []:
            if not isinstance(item,dict):continue
            fields=[{k:public_value(item[k]) for k in ('parameter','value','unit','quality','freshness','normalization','fallback_reason','calibration_status') if k in item}]
            record_source('model_input',str(item.get('parameter') or item.get('source') or 'Đầu vào mô hình'),
                provider=item.get('source'),state=str(item.get('source_type') or 'not_provided'),verification='producer_reported',
                scope=scope,data_time=item.get('timestamp'),fields=fields,
                limitations=[item['fallback_reason']] if item.get('fallback_reason') else [])
            if item.get('source_type')=='default' and item.get('source'):
                record_reference({'title':item['source'],'verification':'declared','supports':'Nguồn tham số khai báo trong code; chưa đối chiếu đoạn tài liệu tại lượt này.'})
        model=row.get('model_info')
        if isinstance(model,dict):
            record_source('inference','Kết quả inference ảnh của lượt hiện tại',provider=model.get('engine') or model.get('model_name'),
                state='derived',verification='producer_reported',scope={**scope,'input_turn_id':getattr(active['ctx'],'request_id',None)},
                fields=[{'parameter':k,'value':public_value(row[k])} for k in ('predicted_class','confidence') if k in row],
                limitations=['Confidence mô hình không phải xác nhận bệnh thực địa.','Phiên bản: '+str(model.get('model_version') or model.get('version') or 'chưa cung cấp')])
        if row.get('download_url') and not any(s['source_type']=='artifact' and s.get('url')==safe_url(row['download_url']) for s in active['sources']):
            record_source('artifact','Artifact do tool trả về',state='derived',scope=scope,url=row['download_url'],
                          fields=[{'parameter':'filename','value':text(row.get('filename'))}],verification='producer_reported')
        state_lifecycle=row.get('state_lifecycle')
        if isinstance(state_lifecycle,dict):
            record_source('command_receipt','Biên nhận lệnh — tách ACK và trạng thái quan sát',state='command_result',scope=scope,
                fields=[{'parameter':key,'value':value} for key,value in state_lifecycle.items() if key in {'requested','acknowledged','observed'}],
                limitations=['Gửi/ACK không xác nhận thiết bị đang vận hành.'])
        # Web search results are snippets; an index rank/trusted bit is never
        # promoted to official publication or verified full-text evidence.
        for item in row.get('results',[]) if isinstance(row.get('results'),list) else []:
            if not isinstance(item,dict) or not safe_url(item.get('url') or item.get('href')):continue
            record_source('web_snippet',str(item.get('title') or item.get('url')),provider=(prov.get('engine') or None),
                state='snippet',scope=scope,data_time=item.get('published_date'),url=item.get('url') or item.get('href'),
                retrieved_at=item.get('retrieved_at_iso') or active['started_at'],
                fields=[{'parameter':'Trích đoạn tìm kiếm','value':text(item.get('snippet') or item.get('body'))}],
                limitations=['Chỉ có snippet; chưa xác minh toàn văn hoặc cơ quan phát hành.'])


def finish(active, result, tool=None):
    """Pure bounded projection: does not call tools, retrieval, providers or DB."""
    data=_payload(result)
    ctx=active['ctx']; scope=scope_of(active['args'],ctx)
    expected_farm=active['args'].get('farm_id')
    scope_mismatch=(isinstance(data,dict) and expected_farm is not None and data.get('farm_id') is not None
                    and str(expected_farm)!=str(data['farm_id']))
    if scope_mismatch:
        active['sources']=[];active['references']=[];active['transformations']=[]
        data={'status':'error','error_code':'PROVENANCE_SCOPE_MISMATCH',
              'message':'Chưa xác minh được kết quả đúng phạm vi. Không tự gửi lại thao tác ghi/điều khiển.'}
        result.content=MCPToolResult.json_result(data).content;result.isError=True
    _structured_sources(data,active,scope)
    row=data if isinstance(data,dict) else {}
    for key in ('id','record_id','notification_id','batch_id'):
        if row.get(key):
            try:scope['result_entity_id']=str(UUID(str(row[key])));break
            except (ValueError,TypeError):pass
    reported_status=row.get('status')
    reported_status=reported_status if isinstance(reported_status,str) and re.fullmatch(r'[A-Za-z_]{1,60}',reported_status) else 'returned'
    status='error' if result.isError else reported_status
    if row.get('has_sufficient_evidence') is False:status=str(row.get('status') or 'insufficient_evidence')
    rec=row.get('recommendation') if isinstance(row.get('recommendation'),dict) else {}
    warning_rows=[]
    for value in (row.get('warnings'),rec.get('warnings')):
        warning_rows.extend(value if isinstance(value,list) else [value] if isinstance(value,str) else [])
    warnings=list(dict.fromkeys(text(w) for w in warning_rows if text(w)))
    for source in active['sources']:
        source_scope=source.get('scope') or {}
        if source_scope.get('cache_age_seconds',0)>source_scope.get('cache_freshness_limit_seconds',float('inf')):
            warnings.append('Cache thời tiết đã cũ so với ngưỡng WeatherService; cần đối chiếu thời điểm lấy dữ liệu, không coi là quan trắc hiện tại tại ruộng.')
    if scope_mismatch:
        warnings.append('Kết quả trả về khác trang trại đã yêu cầu; chưa dùng dữ liệu này làm bằng chứng.')
    for key in ('farm_name','device_name','document_title'):
        if isinstance(row.get(key),str):scope[key]=text(row[key],200)
    transformations=active.get('transformations',[])
    if row.get('model_version') or row.get('assumptions'):
        transformations.append({'method':'Phép tính/mô hình do công cụ cung cấp','version':text(row.get('model_version')),
            'inputs':[s['source_id'] for s in active['sources']],
            'outputs':[key for key in ('recommendation','latest_daily_water_balance') if key in row] or ['result'],
            'assumptions':public_value(row.get('assumptions')) if isinstance(row.get('assumptions'),list) else [text(row['assumptions'])] if isinstance(row.get('assumptions'),str) else [],'limitations':warnings})
    if row.get('model_info'):
        transformations.append({'method':'Inference ảnh','model':public_value(row['model_info']),
                                'outputs':['predicted_class','confidence'],'assumptions':[]})
    pagination={k:public_value(row[k]) for k in ('pagination','returned_count','total','total_records','count','limit','offset','page','page_size','has_more','returned_chunks') if k in row}
    if isinstance(data,list):pagination['returned_count']=len(data)
    for key in ('farms','users','notifications','devices','alarms','records','chunks','documents','results','matches'):
        if isinstance(row.get(key),list) and 'returned_count' not in pagination:pagination['returned_count']=len(row[key])
    if 'applied_filters' in row:scope['applied_filters']=public_value(row['applied_filters'])
    # Inherited/nested receipts can overlap; keep one bounded copy of each ID.
    active['sources']=list({s['source_id']:s for s in active['sources']}.values())
    active['references']=list({s['source_id']:s for s in active['references']}.values())
    for key,maximum,counter in [('sources',160,'omitted_sources'),('references',64,'omitted_references')]:
        if len(active[key])>maximum:
            active[counter]+=len(active[key])-maximum
            active[key]=active[key][:maximum]
    missing=[]
    if not active['sources']:missing.append('Tool chưa cung cấp nguồn dữ liệu bên trong; chỉ xác minh được ranh giới thực thi.')
    if active['omitted_sources']:missing.append(f"Còn {active['omitted_sources']} nguồn không nằm trong bản xem có giới hạn.")
    if active['omitted_references']:missing.append(f"Còn {active['omitted_references']} tham chiếu không nằm trong bản xem có giới hạn.")
    # Keep citations in the same existing manager; structured references below
    # mean retrieved content, not a new promise of claim-level validation.
    reference_status='provided' if active['references'] else 'not_applicable' if active['sources'] and all(s['source_type']=='database' for s in active['sources']) else 'not_provided'
    envelope=ToolProvenance(request_id=getattr(ctx,'request_id',None),tool_call_id=active['tool_call_id'],
        data_mode='SIMULATED' if getattr(ctx,'sandbox_fixture_id',None) or row.get('data_mode')=='SIMULATED' else 'unspecified',
        execution_id=active['execution_id'],tool=active['tool'],status=status,retrieved_at=now(),scope=scope,
        data_sources=[ProvenanceSource(**s) for s in active['sources']],references=active['references'],
        transformations=transformations,warnings=warnings,pagination=pagination,reference_status=reference_status,missing=missing)
    result.provenance=envelope.model_dump(mode='json',exclude_none=True)
    if ctx:
        ctx._turn_provenance[active['execution_id']]=result.provenance
        while len(ctx._turn_provenance)>24:ctx._turn_provenance.pop(next(iter(ctx._turn_provenance)))
    return result
