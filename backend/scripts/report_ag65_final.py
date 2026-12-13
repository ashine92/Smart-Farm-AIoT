"""Read-only consolidation of real captures/scoring receipts for all 65 scenarios."""
from pathlib import Path
from app.agent_benchmark.dataset import read,write_json,checked_manifest
from app.agent_benchmark.scoring import checked_capture,METRICS

OLD40=Path('storage/agent65/ag01-40-latest-20261213/AG01-AG40-results.json')
RETRY=Path('storage/agent65/ag01-20-qwen25-7b-20261213/run-20k-01/scores/retry-backoff')
REST=Path('storage/agent65/ag41-65-qwen25-7b-20261213/run-40k-backoff-01')
OUT=Path('storage/agent65/ag01-65-final-20261213')
old=read(OLD40)
retry=read(RETRY/'AG01-AG08-results.json')
rest=read(REST/'results.json')
if len(rest['cases'])!=25 or any(r['status'] in ('NOT_RUN','CAPTURING','SCORING') for r in rest['cases']):raise ValueError('Remaining cases not finished')
rows=old['cases']
requests={}
def collect(cases,phase):
    for row in cases:
        for req in row.get('accounting',{}).get('requests',[]):
            requests[req['id']]={**req,'phase':phase,'case_id':row['case_id']}
collect(rows,'Previous AG01-AG40')
collect(retry['cases'],'AG02-AG08 retry-backoff')
collect(rest['cases'],'AG41-AG65')
supplement=[]
for row in rest['cases']:
    supplemental=REST/'scores/judge-backoff'/(row['case_id']+'.json')
    if supplemental.exists():
        result=read(supplemental)
        supplement.append({'case_id':row['case_id'],'accounting':result['accounting']})
        row['previous_attempt_metrics']=row['metrics']
        row.update(metrics=result['metrics'],accounting=result['accounting'],judge_receipts=result['judge_receipts'],retry_events=result.get('retry_events',[]))
        row['status']='SCORED' if all(v['status']=='SCORED' for v in row['metrics'].values()) else ('PARTIAL_OR_ERROR' if any(v['status']=='ERROR' for v in row['metrics'].values()) else 'PARTIAL_OR_BLOCKED')
collect(supplement,'Remaining saved captures judge-backoff')
for new in retry['cases']:
    row=next(r for r in rows if r['case_id']==new['case_id'])
    row['previous_attempt_metrics']=row['metrics']
    row.update(metrics=new['metrics'],accounting=new['accounting'],judge_receipts=new['judge_receipts'],scoring_tag='retry-backoff')
    row['retry_events']=read(RETRY/(row['case_id']+'.json')).get('retry_events',[])
    row['status']='SCORED' if all(v['status']=='SCORED' for v in row['metrics'].values()) else ('PARTIAL_OR_ERROR' if any(v['status']=='ERROR' for v in row['metrics'].values()) else 'PARTIAL_OR_BLOCKED')
manifest=checked_manifest(REST/'frozen.json')
for row in rest['cases']:
    path=REST/row['case_id']/'capture.json'
    if path.exists():
        cap=checked_capture(path,manifest)
        row.update(captured_transcript=cap.get('messages',[]),model_digest_before=cap.get('model_digest_before'),model_digest_after=cap.get('model_digest_after'))
        reqpath=path.with_name('00-request.json')
        if reqpath.exists():
            req=read(reqpath)
            if 'device.control' in req['selected_tools'] or any(k.startswith('reference') for k in req):raise ValueError('Request scope mismatch')
        if cap['status']=='CAPTURED' and (cap['model_digest_before']!=cap['model_digest_after'] or cap.get('unexpected_tools')):raise ValueError('Capture verification failed')
    scorepath=REST/'scores/baseline'/(row['case_id']+'.json')
    if scorepath.exists() and not (REST/'scores/judge-backoff'/(row['case_id']+'.json')).exists():
        row['retry_events']=read(scorepath).get('retry_events',[])
rows+=rest['cases']
high_context=[]
for cid in ('AG51','AG65'):
    path=REST/'scores/ta-aga-100k'/(cid+'.json')
    if not path.exists():
        continue
    result=read(path)
    row=next(r for r in rows if r['case_id']==cid)
    cap=checked_capture(REST/cid/'capture.json',manifest)
    if result['capture_sha256']!=cap['record_sha256'] or set(result['metrics'])!={'TA','AGA'}:
        raise ValueError('High-context score scope or capture mismatch')
    high_context.append({'case_id':cid,'accounting':result['accounting']})
    row['previous_attempt_metrics']=dict(row['metrics'])
    row['metrics'].update(result['metrics'])
    previous=row.get('accounting',{})
    accounting=result['accounting'].copy()
    accounting['requests']=previous.get('requests',[])+accounting['requests']
    for k in ('cost_from_actual_usage_usd','unreconciled_reserved_usd'):
        accounting[k]+=previous.get(k,0)
    accounting['usage_actual']={k:v+previous.get('usage_actual',{}).get(k,0) for k,v in accounting['usage_actual'].items()}
    row.update(accounting=accounting,scoring_tag='ta-aga-100k',judge_input_token_cap=100000)
    row['judge_receipts']=row.get('judge_receipts',[])+result['judge_receipts']
    row['retry_events']=row.get('retry_events',[])+result.get('retry_events',[])
    row['metric_artifacts']={m:str(path) for m in ('TA','AGA')}
    row['status']='SCORED' if all(v['status']=='SCORED' for v in row['metrics'].values()) else ('PARTIAL_OR_ERROR' if any(v['status']=='ERROR' for v in row['metrics'].values()) else 'PARTIAL_OR_BLOCKED')
collect(high_context,'AG51/AG65 saved captures TA/AGA 100k')
if [r['case_id'] for r in rows]!=[f'AG{i:02}' for i in range(1,66)]:raise ValueError('Wrong range')
summary={'total':65,'captured':sum(r.get('capture_status')=='CAPTURED' for r in rows),
    'fully_scored':sum(all(r['metrics'][m]['status']=='SCORED' for m in METRICS) for r in rows),
    'status_counts':{s:sum(r['status']==s for r in rows) for s in sorted({r['status'] for r in rows})},
    'actual_usage_cost_usd':sum(r['cost_nano'] for r in requests.values() if r['status']=='actual')/1e9,
    'unreconciled_reserved_usd':sum(r['cost_nano'] for r in requests.values() if r['status']!='actual')/1e9}
for m in METRICS:
    values=[r['metrics'][m]['score'] for r in rows if r['metrics'][m]['status']=='SCORED']
    summary[m]={'scored_count':len(values),'mean':sum(values)/len(values) if values else None}
    if any(r['metrics'][m]['score'] is not None for r in rows if r['metrics'][m]['status']!='SCORED'):raise ValueError('Missing result is not null')
phases=old['phase_costs']+[
    {'phase':'AG02-AG08 retry-backoff','actual_usd':retry['summary']['cost_from_actual_usage_usd'],'unreconciled_usd':retry['summary']['unreconciled_reserved_usd']},
    {'phase':'AG41-AG65','actual_usd':rest['summary']['cost_from_actual_usage_usd'],'unreconciled_usd':rest['summary']['unreconciled_reserved_usd']}]
if supplement:
    phases.append({'phase':'Remaining saved captures judge-backoff',
        'actual_usd':sum(c['accounting']['cost_from_actual_usage_usd'] for c in supplement),
        'unreconciled_usd':sum(c['accounting']['unreconciled_reserved_usd'] for c in supplement)})
if high_context:
    phases.append({'phase':'AG51/AG65 saved captures TA/AGA 100k',
        'actual_usd':sum(c['accounting']['cost_from_actual_usage_usd'] for c in high_context),
        'unreconciled_usd':sum(c['accounting']['unreconciled_reserved_usd'] for c in high_context)})
if abs(sum(p['actual_usd'] for p in phases)-summary['actual_usage_cost_usd'])>1e-9:raise ValueError('Cost accounting mismatch')
OUT.mkdir(parents=True,exist_ok=True)
write_json(OUT/'AG01-AG65-results.json',{'summary':summary,'phase_costs':phases,'cases':rows,'all_accounting_requests':list(requests.values()),
    'cost_basis':'Provider usage times verified prices; cached input charged at full rate upper bound, not an invoice. Unreconciled HTTP failures retained. Local compute cost unmetered.',
    'input_token_cap':40000,'input_token_cap_overrides':{'AG51':100000,'AG65':100000} if high_context else {},
    'output_cap':4096,'max_429_retries':3,'live_rpc':False})
print(summary)
