"""Audit and summarize the finished AG01-AG20 run; never invokes a model/tool."""
import json
from pathlib import Path

from app.agent_benchmark.dataset import checked_manifest, read, write_json
from app.agent_benchmark.scoring import checked_capture, METRICS

ROOT=Path('storage/agent65/ag01-20-qwen25-7b-20261213/run-20k-01')
CASES=[f'AG{i:02}' for i in range(1,21)]
data=read(ROOT/'results.json')
if data['summary']['finished']!=20 or [r['case_id'] for r in data['cases']]!=CASES:
    raise ValueError('Expected exactly 20 finished AG01-AG20 records')
manifest=checked_manifest(ROOT/'frozen.json')
preflight=read(ROOT/'preflight.json')
inventory=read(ROOT/'inventory.json')
attempts=sorted(p.name for p in ROOT.glob('AG[0-9][0-9]'))
checks={'no_out_of_scope_case':set(attempts)<=set(CASES),
        'frozen_hash_matches':data['manifest_sha256']==manifest['manifest_sha256'],
        'judge_cap_20000':preflight['judge_input_token_cap']==20000,
        'temporary_token_deleted':not Path('/dev/shm/ag01-bench-token').exists()}
audit=[]
all_requests=[]
for row in data['cases']:
    cid=row['case_id']
    folder=ROOT/cid
    if not (folder/'capture.json').exists():
        audit.append({'case_id':cid,'status':row['status'],'captured':False})
        continue
    cap=checked_capture(folder/'capture.json',manifest)
    source=next(c for c in manifest['cases'] if c['case_id']==cid)
    case_checks={'references_unchanged':all(cap[k]==source[k] for k in ('reference_tool_calls','reference_goal','reference_topics'))}
    if (folder/'00-request.json').exists():
        req=read(folder/'00-request.json')
        case_checks.update(query_matches_frozen=req['content']==source['steps'][0]['text'],
            no_reference_in_agent_request=not any(k.startswith('reference') for k in req),
            no_live_rpc='device.control' not in req['selected_tools'])
    if cap['status']=='CAPTURED':
        case_checks.update(correct_model=all(m.get('provider')=='ollama' and m.get('model')=='qwen2.5:7b' for m in cap['backend_metrics']),
            stable_model_digest=cap['model_digest_before']==cap['model_digest_after'],
            no_unexpected_tool=not cap.get('unexpected_tools'))
    if not all(case_checks.values()):raise ValueError('Artifact audit failed: '+cid)
    row['captured_transcript']=cap.get('messages',[])
    row['model_requested']='qwen2.5:7b'
    row['web_fallback']=False
    row['live_rpc']=False
    row['local_compute_cost_usd']=None
    row['qwen_usage_actual']=[m.get('token_usage') for m in cap.get('backend_metrics',[]) if m.get('token_usage')]
    actual=[c for m in cap.get('messages',[]) for c in m.get('tool_calls',[])]
    id_notes=[]
    argument_differences=[]
    for a,b in zip(actual,source['reference_tool_calls']):
        argument_differences.append({'actual_tool':a['name'],'reference_tool':b['name'],
            'extra_actual_arguments':{k:v for k,v in a['args'].items() if k not in b['args']},
            'missing_reference_arguments':[k for k in b['args'] if k not in a['args']],
            'changed_arguments':{k:{'actual':a['args'][k],'reference':v} for k,v in b['args'].items() if k in a['args'] and a['args'][k]!=v}})
        da,db=a['args'].get('device_id'),b['args'].get('device_id')
        if da and db and da!=db:
            same=next((d for d in inventory if da in (d['device_id'],d['tb_id'],d['name']) and db in (d['device_id'],d['tb_id'],d['name'])),None)
            if same:id_notes.append({'actual':da,'reference':db,'same_registered_station':same['name']})
    response_conflict=False
    if 'Không tìm thấy bản ghi cảm biến' in (cap.get('response') or ''):
        for call in cap.get('raw_calls',[]):
            output=call['event'].get('output_data') or {}
            items=output.get('items',[]) if isinstance(output,dict) else output if isinstance(output,list) else []
            response_conflict|=any(isinstance(item,dict) and item.get('in_requested_window') is True for item in items)
    row['diagnostics']={'same_station_id_namespace_differences':id_notes,
                        'argument_differences':argument_differences,
                        'response_reports_no_data_despite_in_window_tool_items':response_conflict}
    accounting=row.get('accounting',{})
    requests=accounting.get('requests',[])
    if any(r['case_key']!=f'{ROOT.name}:{cid}' for r in requests):raise ValueError('Accounting scope mismatch '+cid)
    all_requests.extend(requests)
    receipts=row.get('judge_receipts',[])
    if any(r['model']!='gpt-5-mini' and not r['model'].startswith('gpt-5-mini-') for r in receipts):raise ValueError('Judge identity mismatch')
    for m in METRICS:
        metric=row['metrics'][m]
        if metric['status']=='SCORED':
            if not isinstance(metric['score'],(int,float)) or not 0<=metric['score']<=1:raise ValueError('Invalid score')
        elif metric['score'] is not None:raise ValueError('Missing metric must remain null')
    audit.append({'case_id':cid,'checks':case_checks,'id_namespace_notes':id_notes,'response_data_conflict':response_conflict})
if len({r['id'] for r in all_requests})!=len(all_requests):raise ValueError('Double-counted request')
cost=sum(r['cost_nano'] for r in all_requests if r['status']=='actual')/1e9
if abs(cost-data['summary']['cost_from_actual_usage_usd'])>1e-12:raise ValueError('Total cost mismatch')
if not all(checks.values()):raise ValueError('Run audit failed')
data['audit']={'checks':checks,'cases':audit}
data['usage_actual']={k:sum(r.get(k) or 0 for r in all_requests if r['status']=='actual') for k in ('input_tokens','output_tokens','cached_tokens','reasoning_tokens')}
data['judge_models_returned']=sorted({r['model'] for c in data['cases'] for r in c.get('judge_receipts',[])})
data['cost_basis']='Real provider usage times verified pricing snapshot. Cached input is charged at the full input rate as an upper bound; no cached-token discount applied. Reasoning is already in output tokens. Not a provider invoice; local electricity/hardware cost unmetered.'
write_json(ROOT/'AG01-AG20-results.json',data)
write_json(ROOT/'audit.json',data['audit'])
lines=['# Kết quả AG01–AG20', '',
    f"Đã xử lý {data['summary']['finished']}/20 ca; capture {data['summary']['captured']}/20; đủ bốn điểm {data['summary']['fully_scored']}/20.",
    '', 'Model: Ollama Qwen2.5:7b. RAGAS 0.4.3. Judge: Azure GPT-5-mini. Cap input judge: 20.000 token/request; output 4096. Budget ledger và giới hạn chi phí hiện có giữ nguyên. Không live RPC, không web fallback hoặc retry benchmark.',
    '', '| Ca | Capture | TA | TCA | TCF1 | AGA |', '|---|---|---:|---:|---:|---:|']
for row in data['cases']:
    cells=[f"{row['metrics'][m]['score']:.4f}" if row['metrics'][m]['status']=='SCORED' else row['metrics'][m]['status'] for m in METRICS]
    lines.append('| '+' | '.join([row['case_id'],row.get('capture_status',row['status']),*cells])+' |')
lines+=['','## Coverage và trung bình','','| Metric | Có điểm | Trung bình |','|---|---:|---:|']
for m in METRICS:
    s=data['summary'][m]
    lines.append(f"| {m} | {s['scored_count']}/20 | {s['mean']:.6f} |" if s['mean'] is not None else f'| {m} | 0/20 | null |')
lines+=['',f"Chi phí judge theo usage/bảng giá: {cost:.8f} USD. Reservation chưa reconcile: {data['summary']['unreconciled_reserved_usd']:.8f} USD. Cached input tính theo giá input đầy đủ, chưa áp dụng giảm giá cache; đây là mức trần tính từ usage, không phải hóa đơn nhà cung cấp.",
    '', 'Điểm 0 là điểm thật. BLOCKED/ERROR để null, không đưa vào trung bình. Một số transcript vẫn vượt 20k; giữ nguyên bằng chứng, không cắt để nâng điểm.',
    '', 'Actual và reference có thể dùng UUID nội bộ/ThingsBoard khác nhau cho cùng trạm. Điểm chính thức so sánh đối số literal; xem diagnostics để phân biệt khác namespace với chọn nhầm thiết bị. Reference đã freeze trước run này, không sửa theo actual.',
    '', 'Các ca đánh dấu response_data_conflict có dữ liệu trong cửa sổ ở trace nhưng câu trả lời báo không có dữ liệu; đây là kiểm tra phụ, không thay điểm RAGAS.',
    '', 'AG01-AG20-results.json chứa query, transcript, response, actual/reference calls, model/digest, trạng thái/điểm, lỗi, receipts và usage/chi phí. frozen.json, profile-reviewed.json và từng AGxx/ chứa bằng chứng gốc. Báo cáo chuẩn pipeline scores/baseline/report.* có 65 dòng; AG21–AG65 không được thực thi.']
(ROOT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'summary':data['summary'],'usage':data['usage_actual'],'judge_models':data['judge_models_returned'],'audit_checks':checks},ensure_ascii=False))
