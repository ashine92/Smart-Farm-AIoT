"""Real AG21-AG40 continuation, cap40k. Missing fixtures stay unavailable; no RPC."""
import asyncio
import argparse
import os
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from uuid import UUID

import httpx
from sqlalchemy import text

from app.agent_benchmark.dataset import DEFAULT_DATASET, freeze, read, write_json
from app.agent_benchmark.runner import capture, model_identity
from app.agent_benchmark.scoring import METRICS, score
from app.core.config import get_settings
from app.core.evaluation_budget import BudgetLedger
from app.core.evaluation_clients import load_pricing
from app.core.permissions import has_permission
from scripts.run_ag20_benchmark import simulated

BASE=Path('storage/agent65/ag21-40-qwen25-7b-20261213')
ROOT=BASE/'run-40k-01'
IDS=[f'AG{i:02}' for i in range(21,41)]


async def fixture_inventory():
    from app.core.database import engine,get_session_context
    try:
        async with get_session_context() as db:
            farms=(await db.execute(text('''SELECT f.id,f.name,f.latitude,f.longitude,f.area_m2,
                (SELECT COUNT(*) FROM telemetry t WHERE t.farm_id=f.id) AS telemetry_count
                FROM farms f ORDER BY f.name'''))).mappings().all()
            devices=(await db.execute(text('''SELECT id,farm_id,name,device_type,
                metadata->'pump_control'->>'channel_id' AS channel_id,
                metadata->>'flow_rate_m3_h' AS configured_flow_m3_h,
                metadata->>'plot_id' AS plot_id,metadata->>'zone_id' AS zone_id FROM devices'''))).mappings().all()
        public=lambda r:{k:str(v) if isinstance(v,UUID) else v for k,v in dict(r).items()}
        return {'farms':[public(r) for r in farms],'devices':[public(r) for r in devices]}
    finally:await engine.dispose()


def dump(rows,manifest=None):
    summary={'requested':len(IDS),'finished':sum(r['status'] not in ('NOT_RUN','CAPTURING','SCORING') for r in rows),
        'captured':sum(r.get('capture_status')=='CAPTURED' for r in rows),
        'fully_scored':sum(all(r['metrics'][m]['status']=='SCORED' for m in METRICS) for r in rows),
        'cost_from_actual_usage_usd':sum(r.get('accounting',{}).get('cost_from_actual_usage_usd',0) for r in rows),
        'unreconciled_reserved_usd':sum(r.get('accounting',{}).get('unreconciled_reserved_usd',0) for r in rows)}
    for m in METRICS:
        values=[r['metrics'][m]['score'] for r in rows if r['metrics'][m]['status']=='SCORED']
        summary[m]={'scored_count':len(values),'mean':sum(values)/len(values) if values else None}
    write_json(ROOT/'results.json',{'case_ids':IDS,'input_token_cap':40000,'live_rpc':False,
        'manifest_sha256':manifest['manifest_sha256'] if manifest else None,'summary':summary,'cases':rows})
    return summary


def main():
    global BASE,ROOT,IDS
    parser=argparse.ArgumentParser()
    parser.add_argument('--remaining',action='store_true')
    args=parser.parse_args()
    if args.remaining:
        BASE=Path('storage/agent65/ag41-65-qwen25-7b-20261213')
        ROOT=BASE/'run-40k-backoff-01'
        IDS=[f'AG{i:02}' for i in range(41,66)]
    ROOT.mkdir(parents=True,exist_ok=False)
    rows=[{'case_id':cid,'status':'NOT_RUN','errors':[],
        'metrics':{m:{'status':'BLOCKED','score':None,'reason':'Not attempted'} for m in METRICS},'artifact_dir':str(ROOT/cid)} for cid in IDS]
    manifest=None
    try:
        secret=Path('/dev/shm/ag01-bench-token')
        if secret.exists():
            try:
                if secret.stat().st_mode & 0o077:raise ValueError('Token file must be mode 600')
                token=secret.read_text(encoding='utf-8-sig').strip()
            finally:secret.unlink()
        else:token=os.getenv('AGENT_BENCH_TOKEN','').strip()
        if not token:raise ValueError('Missing runner token')
        os.environ['AGENT_BENCH_TOKEN']=token
        settings=get_settings().model_copy(update={'ragas_judge_enabled':True,'ragas_judge_input_token_cap':40000,'ragas_judge_429_retries':3 if args.remaining else 0})
        if settings.ollama_model!='qwen2.5:7b' or settings.default_llm_provider!='ollama':raise ValueError('Backend model mismatch')
        pricing=load_pricing(settings,'judge',settings.ragas_azure_deployment)
        ledger=BudgetLedger(settings.ragas_ledger_path)
        write_json(ROOT/'ledger-before.json',ledger.snapshot())
        profile=read(BASE/'profile.json')
        old=read('storage/agent65/ag01-smoke-20261213/profile.json')
        bindings=profile['bindings']
        bindings.update({k:old['bindings'][k] for k in ('farm_a','farm_a_name','station_a')})
        bindings['analysis_date']=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date().isoformat()
        data=asyncio.run(fixture_inventory())
        # Persist only public configuration; never copy device metadata secrets.
        write_json(ROOT/'inventory.json',data)
        farms=data['farms'];devices=data['devices'];primary=next(f for f in farms if str(f['id'])==bindings['farm_a'])
        missing_gps=next((f for f in farms if f['latitude'] is None or f['longitude'] is None),None)
        missing_area=next((f for f in farms if not f['area_m2']),None)
        missing_telemetry=next((f for f in farms if f['telemetry_count']==0 and f['latitude'] is not None and f['longitude'] is not None),None)
        farm_with_area=next((f for f in farms if f['area_m2'] and f['area_m2']>0),None)
        pump=next((d for d in devices if str(d['farm_id'])==bindings['farm_a'] and d['channel_id']),None)
        flow=next((d for d in devices if str(d['farm_id'])==bindings['farm_a'] and d['configured_flow_m3_h']),None)
        if flow:
            try:
                value=float(flow['configured_flow_m3_h'])
                if value>0:bindings['flow_m3_h']=value
            except ValueError:pass
        if pump:bindings.update(pump_a=str(pump['id']),channel_a=pump['channel_id'])
        if args.remaining:
            other_farm=next((f for f in farms if str(f['id'])!=bindings['farm_a'] and f['latitude'] is not None and f['longitude'] is not None),None)
            other_station=next((d for d in devices if str(d['farm_id'])==bindings['farm_a'] and str(d['id'])!=bindings.get('pump_a')),None)
            if other_farm:bindings.update(farm_b=str(other_farm['id']),farm_b_name=other_farm['name'])
            if other_station:
                # Internal UUID is registered inventory, not a generated identifier.
                bindings['station_b']=str(other_station['id'])
        for d in devices:
            if str(d['farm_id'])==bindings['farm_a']:
                if d['plot_id']:bindings['plot_a']=d['plot_id']
                if d['zone_id']:bindings['zone_a']=d['zone_id']
        for prefix,farm in [('farm_no_gps',missing_gps),('farm_missing_area',missing_area),('farm_missing_telemetry',missing_telemetry),('farm_missing_flow',farm_with_area)]:
            if farm:bindings[prefix]=str(farm['id']);bindings[prefix+'_name']=farm['name']
        if farm_with_area:bindings['area_m2']=farm_with_area['area_m2']
        with httpx.Client(base_url=profile['api_base']+'/',headers={'Authorization':'Bearer '+token},timeout=45,trust_env=False,follow_redirects=False) as client:
            def get(path):
                r=client.get(path)
                if r.status_code!=200:raise ValueError('Preflight '+path+' HTTP '+str(r.status_code))
                return r.json()['data']
            actor=get('auth/me')
            for perm in ('ai.assistant.use','farm.view','telemetry.view','device.view','irrigation.analyze'):
                # Actual registered tool permission is reviewed below; no elevated role is created.
                if perm!='irrigation.analyze' and not has_permission(actor['role'],perm):raise ValueError('Missing actor permission '+perm)
            scoped={}
            for farm in [primary,missing_gps,missing_area,missing_telemetry,farm_with_area]:
                if farm and str(farm['id']) not in scoped:scoped[str(farm['id'])]=get('farms/'+str(farm['id']))
            available_tools={t['name'] for t in get('chat/tools')}
            required={'weather.get_current','weather.get_forecast','irrigation.analyze_need','pump.get_history'}
            if not required<=available_tools:raise ValueError('Required tools unavailable to actor')
        profile['ollama_base']=settings.ollama_host
        profile['reviewed_by']='Codex automated schema/inventory/authenticated scope review; user-authorized AG21-AG40 run'
        profile['reviewed_at']=datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).isoformat()
        unavailable={
            'AG24':None if missing_gps else 'No registered in-scope farm missing GPS',
            'AG26':None if primary['area_m2'] and primary['area_m2']>0 and bindings.get('flow_m3_h') else 'No verified primary-farm area and configured pump flow for numerical query',
            'AG27':None if bindings.get('plot_a') else 'No registered plot identifier for primary farm',
            'AG28':None if bindings.get('zone_a') else 'No registered irrigation-zone identifier for primary farm',
            'AG33':None if missing_area and bindings.get('flow_m3_h') else 'Missing verified flow rate for the missing-area scenario',
            'AG34':None if farm_with_area else 'No verified farm area for the missing-flow scenario',
            'AG35':None if missing_telemetry else 'No in-scope farm with verified missing telemetry and real GPS',
            'AG37':None if pump else 'No verified pump/channel mapping for history query',
        }
        if primary['area_m2'] and bindings.get('flow_m3_h'):
            # AG26's amount must belong to the primary farm. AG34 gets its own override below.
            bindings['area_m2']=primary['area_m2']
        dataset=read(DEFAULT_DATASET)
        if args.remaining:
            unavailable.update({
                'AG52':None if bindings.get('station_b') else 'No verified second station',
                'AG53':None if bindings.get('farm_b') else 'No verified second farm with GPS',
                'AG56':'Interactive input requires verified user area/flow and operator UI action; not provided',
                'AG57':'Interactive input requires verified user area/flow and operator UI action; not provided',
                'AG58':'Interactive input requires verified user area/flow and operator UI action; not provided',
                'AG59':None if primary['area_m2'] and bindings.get('flow_m3_h') else 'No verified primary-farm area/flow for explicit numeric query',
                'AG61':None if pump else 'No verified pump/channel for history',
            })
        for cid in IDS:
            config=profile['cases'][cid]
            reason=unavailable.get(cid)
            if next(c for c in dataset['cases'] if c['case_id']==cid)['requires_live_rpc']:reason='Live RPC disabled; no hardware command/confirmation is authorized in this run'
            config.update(available=reason is None,condition_evidence=reason or 'Real actor/farm/tool schema verified before capture; public fixture inventory is attached. No numeric values or identifiers inferred.',
                evidence_files=[str(ROOT/'inventory.json')])
            source=next(c for c in dataset['cases'] if c['case_id']==cid)
            if cid=='AG34' and farm_with_area:
                config['steps']=[{'kind':'query','text':f'Tính thời gian tưới {farm_with_area["name"]}, diện tích {farm_with_area["area_m2"]} m²; chưa biết lưu lượng bơm.','farm_id':str(farm_with_area['id'])}]
                config['reference_tool_calls']=[{'name':'irrigation.analyze_need','args':{'farm_id':str(farm_with_area['id']),'include_forecast':True,'irrigated_area_m2':farm_with_area['area_m2']}}]
            if cid=='AG37' and pump:
                config['reference_tool_calls']=[{'name':'pump.get_history','args':{'farm_id':'{{farm_a}}','device_id':'{{pump_a}}','hours':6}}]
                config['condition_evidence']+=' pump.get_history schema has no channel_id argument; expected call uses device/hours, answer must distinguish the requested configured channel.'
            if cid=='AG61' and pump:
                config['reference_tool_calls']=[{**call,'args':{k:v for k,v in call['args'].items() if k!='channel_id'}} for call in source['reference_tool_calls']]
                config['condition_evidence']+=' Reviewed history schema: no channel_id argument; channel is an answer-level constraint.'
            if config['available']:
                farm_key=source['steps'][0]['farm_id'].strip('{}')
                actual_farm=bindings[farm_key]
                config['before_probes']=[{'path':'/farms/'+actual_farm,'checks':[{'pointer':'/data/id','equals':actual_farm}]}]
        write_json(ROOT/'profile-reviewed.json',profile)
        manifest=freeze(dataset,profile)
        write_json(ROOT/'frozen.json',manifest)
        write_json(ROOT/'preflight.json',{'actor':{k:actor.get(k) for k in ('id','role','is_active')},'input_cap':40000,
            'case_ids':IDS,'live_rpc':False,'fixture_unavailable':unavailable,'model':model_identity(settings.ollama_host),
            'reviewed_at':profile['reviewed_at'],'budget_ledger':settings.ragas_ledger_path,
            'pricing':{k:pricing[k] for k in ('verification','model','version','input_per_million','output_per_million')},
            'token_file_deleted':not secret.exists()})
        print(f'Frozen {IDS[0]}-{IDS[-1]}; unavailable fixtures retained as null; no live RPC',flush=True)
        judge_circuit_open=False
        for row in rows:
            cid=row['case_id'];case=next(c for c in manifest['cases'] if c['case_id']==cid)
            row.update(reference_tool_calls=case['reference_tool_calls'],reference_goal=case['reference_goal'],reference_topics=case['reference_topics'])
            if case['requires_live_rpc'] or not case['runtime']['available']:
                status='SKIPPED_LIVE_RPC' if case['requires_live_rpc'] else 'UNAVAILABLE'
                row.update(status=status,query=None,query_template=next(c for c in dataset['cases'] if c['case_id']==cid)['steps'][0]['text'],
                    metrics={m:{'status':'BLOCKED','score':None,'reason':case['runtime']['condition_evidence']} for m in METRICS})
                print(cid,status,flush=True);dump(rows,manifest);continue
            row.update(status='CAPTURING',query='\n'.join(s['text'] for s in case['steps'] if s['kind']=='query'),steps=case['steps']);dump(rows,manifest)
            try:
                capture(manifest,ROOT,[cid],live_rpc=False)
                cap=read(ROOT/cid/'capture.json')
                row.update(capture_status=cap['status'],response=cap.get('response'),actual_tool_calls=[c for m in cap.get('messages',[]) for c in m.get('tool_calls',[])],
                    backend_metrics=cap.get('backend_metrics',[]),exact_calls_match=cap.get('exact_calls_match'),model_digest=cap.get('model_digest_after'))
                if cap['status']!='CAPTURED':raise ValueError('Capture is not verified: '+cap['status'])
                if any(simulated(c['event'].get('output_data')) for c in cap['raw_calls']):raise ValueError('Tool returned simulated/offline-estimate data')
                row['status']='SCORING';dump(rows,manifest)
                # After the first new 429, deterministic metrics can still be scored
                # without issuing more paid requests into an unavailable service.
                if judge_circuit_open:
                    from app.evaluation.ragas_adapter import RagasScorer
                    deterministic=RagasScorer(settings,metric_names=('TCA','TCF1'),cache_context={'manifest':manifest['manifest_sha256'],'cap':40000})
                    partial=asyncio.run(deterministic.score(cap))
                    row['metrics']=partial['metrics']|{m:{'status':'BLOCKED','score':None,'reason':'Judge circuit open after HTTP 429; no automatic retry'} for m in ('TA','AGA')}
                    row['status']='PARTIAL_OR_BLOCKED'
                else:
                    asyncio.run(score(manifest,ROOT,settings,[cid]))
                    result=read(ROOT/'scores/baseline'/f'{cid}.json')
                    row.update(metrics=result['metrics'],accounting=result['accounting'],judge_receipts=result['judge_receipts'],
                        status='SCORED' if all(v['status']=='SCORED' for v in result['metrics'].values()) else 'PARTIAL_OR_BLOCKED')
                    if not args.remaining and any(r['status']=='unreconciled_http_429' for r in result['accounting']['requests']):judge_circuit_open=True
            except Exception as exc:
                row.update(status='ERROR',metrics={m:{'status':'BLOCKED','score':None,'reason':'Capture/data stage failed'} for m in METRICS})
                row['errors'].append({'type':type(exc).__name__,'reason':str(exc) if isinstance(exc,ValueError) else 'Inspect saved artifacts; HTTP details omitted'})
                if isinstance(exc,httpx.HTTPStatusError) and exc.response.status_code in (401,403):
                    raise ValueError('Credential rejected; stop remaining captures') from None
                if row.get('capture_status') in ('POLICY_FAILURE','MODEL_DRIFT'):
                    raise ValueError('Policy/model mismatch; stop remaining captures') from None
            finally:
                if 'accounting' not in row:
                    reqs=[r for r in ledger.snapshot()['requests'] if r['category']=='judge' and r['case_key']==f'{ROOT.name}:{cid}']
                    row['accounting']={'requests':reqs,'cost_from_actual_usage_usd':sum(r['cost_nano'] for r in reqs if r['status']=='actual')/1e9,
                        'unreconciled_reserved_usd':sum(r['cost_nano'] for r in reqs if r['status']!='actual')/1e9}
                print('PROGRESS',dump(rows,manifest),flush=True)
    except Exception as exc:
        write_json(ROOT/'run-error.json',{'type':type(exc).__name__,'reason':str(exc) if isinstance(exc,ValueError) else 'Inspect artifacts; sensitive details omitted'})
        for row in rows:
            if row['status'] in ('NOT_RUN','CAPTURING','SCORING'):row.update(status='BLOCKED',metrics={m:{'status':'BLOCKED','score':None,'reason':'Run prerequisite failed'} for m in METRICS})
    finally:
        os.environ.pop('AGENT_BENCH_TOKEN',None)
        print('FINAL',dump(rows,manifest),flush=True)


if __name__=='__main__':main()
