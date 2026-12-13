"""Consolidate old valid scores, the explicit 40k re-score and AG21-AG40. No API."""
from pathlib import Path
import json

from app.agent_benchmark.dataset import checked_manifest, read, write_json
from app.agent_benchmark.scoring import checked_capture, METRICS

OLD=Path('storage/agent65/ag01-20-qwen25-7b-20261213/run-20k-01')
NEW=Path('storage/agent65/ag21-40-qwen25-7b-20261213/run-40k-01')
OUT=Path('storage/agent65/ag01-40-latest-20261213')
baseline=read(OLD/'AG01-AG20-results.json')
retried=read(OLD/'scores/input40k/AG01-AG08-results.json')
continuation=read(NEW/'results.json')
if continuation['summary']['finished']!=20:raise ValueError('Continuation is not finished')
old_manifest=checked_manifest(OLD/'frozen.json')
new_manifest=checked_manifest(NEW/'frozen.json')
rows=[]
captures=[]
for original in baseline['cases']:
    row=dict(original)
    cid=row['case_id']
    updated=next((r for r in retried['cases'] if r['case_id']==cid),None)
    if updated:
        row['previous_metrics']=row['metrics']
        row.update(metrics=updated['metrics'],accounting=updated['accounting'],judge_receipts=updated['judge_receipts'],
            scoring_input_cap=40000,scoring_tag='input40k',capture_reused=True)
        row['status']='SCORED' if all(v['status']=='SCORED' for v in row['metrics'].values()) else 'PARTIAL_OR_ERROR'
    else:row.update(scoring_input_cap=20000,scoring_tag='baseline',capture_reused=True)
    rows.append(row)
for original in continuation['cases']:
    row=dict(original)
    row.update(scoring_input_cap=40000,scoring_tag='baseline',capture_reused=False)
    rows.append(row)
if [r['case_id'] for r in rows]!=[f'AG{i:02}' for i in range(1,41)]:raise ValueError('Wrong case range')
audit=[]
for row in rows:
    root=OLD if int(row['case_id'][2:])<=20 else NEW
    manifest=old_manifest if root==OLD else new_manifest
    path=root/row['case_id']/'capture.json'
    if path.exists():
        cap=checked_capture(path,manifest)
        captures.append(row['case_id'])
        row['captured_transcript']=cap.get('messages',[])
        row['model_digest_before']=cap.get('model_digest_before')
        row['model_digest_after']=cap.get('model_digest_after')
        row['qwen_usage_actual']=[m.get('token_usage') for m in cap.get('backend_metrics',[]) if m.get('token_usage')]
        if (root/row['case_id']/'00-request.json').exists():
            request=read(root/row['case_id']/'00-request.json')
            if 'device.control' in request['selected_tools']:raise ValueError('Live RPC unexpectedly selected')
            if any(k.startswith('reference') for k in request):raise ValueError('Reference sent to agent')
        if cap['status']=='CAPTURED':
            if cap['model_digest_before']!=cap['model_digest_after']:raise ValueError('Model digest drift')
            if any(m['model']!='qwen2.5:7b' or m['provider']!='ollama' for m in cap['backend_metrics']):raise ValueError('Wrong model')
            if cap.get('unexpected_tools'):raise ValueError('Out of scope tool')
        audit.append({'case_id':row['case_id'],'capture_checksum_valid':True,'references_unchanged':True})
    for m in METRICS:
        metric=row['metrics'][m]
        if metric['status']=='SCORED':
            if not isinstance(metric['score'],(int,float)) or not 0<=metric['score']<=1:raise ValueError('Invalid scored metric')
        elif metric['score'] is not None:raise ValueError('Non-scored metric must stay null')

phases=[('AG01-AG20 baseline20k',baseline['cases']),('AG01-AG08 explicit rescore40k',retried['cases']),('AG21-AG40 new40k',continuation['cases'])]
requests={}
phase_summary=[]
for label,cases in phases:
    records=[r for c in cases for r in c.get('accounting',{}).get('requests',[])]
    for request in records:
        if request['id'] in requests and requests[request['id']]!=request:raise ValueError('Conflicting accounting receipt')
        requests[request['id']]=request
    phase_summary.append({'phase':label,'actual_usd':sum(r['cost_nano'] for r in records if r['status']=='actual')/1e9,
        'unreconciled_usd':sum(r['cost_nano'] for r in records if r['status']!='actual')/1e9})
summary={'cases':40,'captured_total_unique':len(captures),
    'fully_scored':sum(all(r['metrics'][m]['status']=='SCORED' for m in METRICS) for r in rows),
    'rescore':retried['summary'],'new20':continuation['summary'],
    'cost_actual_usage_usd_cumulative':sum(r['cost_nano'] for r in requests.values() if r['status']=='actual')/1e9,
    'unreconciled_usd_cumulative':sum(r['cost_nano'] for r in requests.values() if r['status']!='actual')/1e9,
    'new_cost_actual_usage_usd':retried['summary']['cost_from_actual_usage_usd']+continuation['summary']['cost_from_actual_usage_usd'],
    'new_unreconciled_usd':retried['summary']['unreconciled_reserved_usd']+continuation['summary']['unreconciled_reserved_usd']}
for m in METRICS:
    values=[r['metrics'][m]['score'] for r in rows if r['metrics'][m]['status']=='SCORED']
    summary[m]={'scored_count':len(values),'mean':sum(values)/len(values) if values else None}
models=sorted({c['model'] for r in rows for c in r.get('judge_receipts',[])})
if any(m!='gpt-5-mini' and not m.startswith('gpt-5-mini-') for m in models):raise ValueError('Judge identity mismatch')
OUT.mkdir(parents=True,exist_ok=True)
write_json(OUT/'AG01-AG40-results.json',{'summary':summary,'phase_costs':phase_summary,'judge_models':models,'max_judge_input_token_cap':40000,
    'live_rpc':False,'cost_basis':'Real usage times verified pricing, cached input at full input rate upper bound; not an invoice. Unreconciled HTTP receipts remain held, not counted as free or actual billed cost.',
    'cases':rows,'audit':audit})
lines=['# AG01–AG40: kết quả mới nhất','',
    'Cap judge tối đa 40.000 input token/request. Cap task/audit, output, USD ledger và retry giữ nguyên. Reference/capture cũ không sửa.',
    '',f"Chấm lại AG01–AG08 từ capture cũ: {retried['summary']['fully_scored']}/8 ca đủ bốn điểm. AG02–AG08 có TA/AGA ERROR do Azure HTTP 429; không tự retry. TCA/TCF1 được giữ đúng thuật toán chính thức.",
    '',f"AG21–AG40: xử lý 20 trạng thái; capture thật {continuation['summary']['captured']}/20, đủ bốn điểm {continuation['summary']['fully_scored']}/20. Ca thiếu fixture giữ UNAVAILABLE; ca live RPC giữ SKIPPED_LIVE_RPC; không gửi yêu cầu điều khiển.",
    '', '| Ca | Capture/trạng thái | TA | TCA | TCF1 | AGA |','|---|---|---:|---:|---:|---:|']
for row in rows:
    points=[f"{row['metrics'][m]['score']:.4f}" if row['metrics'][m]['status']=='SCORED' else row['metrics'][m]['status'] for m in METRICS]
    lines.append('| '+' | '.join([row['case_id'],row.get('capture_status',row['status']),*points])+' |')
lines+=['','## Chi phí','','| Giai đoạn | Theo usage (USD) | Chưa đối soát (USD) |','|---|---:|---:|']
for phase in phase_summary:lines.append(f"| {phase['phase']} | {phase['actual_usd']:.8f} | {phase['unreconciled_usd']:.8f} |")
lines+=['',f"Phần mới theo yêu cầu này: {summary['new_cost_actual_usage_usd']:.8f} USD từ usage; {summary['new_unreconciled_usd']:.8f} USD chưa đối soát.",
    '',f"Lũy kế các giai đoạn AG01–AG40: {summary['cost_actual_usage_usd_cumulative']:.8f} USD từ usage; {summary['unreconciled_usd_cumulative']:.8f} USD chưa đối soát. Không coi request 429 là miễn phí. Cached input tính giá input đầy đủ; đây không phải hóa đơn nhà cung cấp. Điện/phần cứng cục bộ chưa đo.",
    '', '## Các ca mới chưa chạy/không đủ điểm','']
for row in continuation['cases']:
    if row['status']!='SCORED':
        reasons=sorted({v.get('reason','') for v in row['metrics'].values() if v['status']!='SCORED'})
        if row['errors']:reasons+=[e.get('reason',e['type']) for e in row['errors']]
        lines.append(f"- {row['case_id']}: {row['status']}. "+' '.join(reasons))
lines+=['','AG01-AG40-results.json lưu query, response, actual/reference calls, điểm/trạng thái, lỗi, model/digest, usage và đường dẫn artifact. AG09–AG20 dùng kết quả hợp lệ của run20k trước, không chạy/chấm lại. Các kết quả 20k cũ, tag input40k và run mới được giữ riêng để kiểm toán.']
(OUT/'README.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps({'summary':summary,'phase_costs':phase_summary,'judge_models':models},ensure_ascii=False))
