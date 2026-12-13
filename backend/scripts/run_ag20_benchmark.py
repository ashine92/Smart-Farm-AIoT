"""Run only AG01..AG20, one capture/score attempt each, judge input cap 20k.

Uses real API sessions and existing RAGAS adapter/ledger. No implicit retry/RPC.
"""
import asyncio
import importlib.metadata
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import text

from app.agent_benchmark.dataset import DEFAULT_DATASET, freeze, read, write_json
from app.agent_benchmark.runner import capture, model_identity
from app.agent_benchmark.scoring import METRICS, score
from app.core.config import get_settings
from app.core.evaluation_budget import BudgetLedger
from app.core.evaluation_clients import load_pricing
from app.core.permissions import has_permission

BASE=Path('storage/agent65/ag01-20-qwen25-7b-20261213')
RUN=BASE/'run-20k-01'
CASES=tuple(f'AG{i:02}' for i in range(1,21))


async def inventory(farm_id):
    from app.core.database import engine, get_session_context
    try:
        async with get_session_context() as db:
            rows=(await db.execute(text('''
                SELECT d.id AS device_id,d.name,d.farm_id,d.device_type,d.status,
                  COALESCE(d.metadata->>'thingsboard_id',d.metadata->>'thingsboard_device_id',d.metadata->>'tb_device_id') AS tb_id,
                  t.recorded_at AS latest_soil_moisture_at,t.soil_moisture
                FROM devices d LEFT JOIN LATERAL (
                  SELECT recorded_at,soil_moisture FROM telemetry WHERE device_id=d.id
                    AND soil_moisture IS NOT NULL ORDER BY recorded_at DESC LIMIT 1) t ON true
                WHERE d.farm_id=CAST(:farm AS uuid) ORDER BY d.name
            '''),{'farm':farm_id})).mappings().all()
        return [{k:v.isoformat() if isinstance(v,datetime) else str(v) if k in ('device_id','farm_id') else v
                 for k,v in dict(r).items()} for r in rows]
    finally:
        await engine.dispose()


def simulated(value):
    if isinstance(value,list):return any(simulated(v) for v in value)
    if not isinstance(value,dict):return False
    if value.get('is_simulated') is True:return True
    if any(any(term in str(value.get(k,'')).lower() for term in ('offline-climatology','offline_estimate','simulated','mock'))
           for k in ('source','data_quality','data_source_mode','weather_source','input_source')):return True
    return any(simulated(v) for v in value.values())


def aggregate(rows, manifest_hash=None):
    done=[r for r in rows if r['status'] not in ('NOT_RUN','CAPTURING','SCORING')]
    summary={'requested':20,'finished':len(done),'captured':sum(r.get('capture_status')=='CAPTURED' for r in rows),
             'fully_scored':sum(all(r['metrics'][m]['status']=='SCORED' for m in METRICS) for r in rows),
             'cost_from_actual_usage_usd':sum(r.get('accounting',{}).get('cost_from_actual_usage_usd',0) for r in rows),
             'unreconciled_reserved_usd':sum(r.get('accounting',{}).get('unreconciled_reserved_usd',0) for r in rows)}
    for m in METRICS:
        values=[r['metrics'][m]['score'] for r in rows if r['metrics'][m]['status']=='SCORED']
        summary[m]={'scored_count':len(values),'mean':sum(values)/len(values) if values else None}
    write_json(RUN/'results.json',{'case_ids':list(CASES),'judge_input_token_cap':20000,
        'manifest_sha256':manifest_hash,'model':'qwen2.5:7b','judge':'gpt-5-mini','summary':summary,'cases':rows})
    return summary


def main():
    RUN.mkdir(parents=True,exist_ok=False)
    rows=[{'case_id':cid,'status':'NOT_RUN','metrics':{m:{'status':'BLOCKED','score':None,'reason':'Not attempted yet'} for m in METRICS},
           'errors':[],'artifact_dir':str(RUN/cid)} for cid in CASES]
    manifest=None
    try:
        secret=Path('/dev/shm/ag01-bench-token')
        if secret.exists():
            try:
                if secret.stat().st_mode & 0o077:raise ValueError('Token file must be mode 600')
                token=secret.read_text(encoding='utf-8-sig').strip()
            finally:secret.unlink()
        else:token=os.getenv('AGENT_BENCH_TOKEN','').strip()
        if not token:raise ValueError('Missing access token for runner')
        os.environ['AGENT_BENCH_TOKEN']=token
        settings=get_settings().model_copy(update={'ragas_judge_enabled':True,'ragas_judge_input_token_cap':20000})
        if settings.default_llm_provider!='ollama' or settings.ollama_model!='qwen2.5:7b':raise ValueError('Backend model mismatch')
        if importlib.metadata.version('ragas')!='0.4.3':raise ValueError('RAGAS must be 0.4.3')
        if settings.ragas_judge_model!='gpt-5-mini' or settings.ragas_judge_provider!='azure':raise ValueError('Judge model mismatch')
        pricing=load_pricing(settings,'judge',settings.ragas_azure_deployment)
        ledger=BudgetLedger(settings.ragas_ledger_path)
        write_json(RUN/'ledger-before.json',ledger.snapshot())
        profile=read(BASE/'profile.json')
        binding=read('storage/agent65/ag01-smoke-20261213/profile.json')['bindings']
        farm_id=binding['farm_a']
        profile['bindings'].update(farm_a=farm_id,farm_a_name=binding['farm_a_name'],station_a=binding['station_a'])
        profile['ollama_base']=settings.ollama_host
        with httpx.Client(base_url=profile['api_base']+'/',headers={'Authorization':'Bearer '+token},
                          timeout=45,follow_redirects=False,trust_env=False) as client:
            def get(path):
                r=client.get(path)
                if r.status_code!=200:raise ValueError(f'Preflight GET {path.split("?")[0]} returned HTTP {r.status_code}')
                return r.json()['data']
            actor=get('auth/me')
            if not actor.get('is_active'):raise ValueError('Actor is inactive')
            perms={p:has_permission(actor['role'],p) for p in ('ai.assistant.use','farm.view','telemetry.view','device.view','alarm.view')}
            if not all(perms.values()):raise ValueError('Actor lacks required AG01-AG20 permissions')
            farm=get('farms/'+farm_id)
            devices=asyncio.run(inventory(farm_id))
            station=next(d for d in devices if d['tb_id']==binding['station_a'])
            telemetry=get(f'telemetry/device/{station["device_id"]}?hours=24')
            if not telemetry:raise ValueError('No real station telemetry within 24 hours')
            if any(r['farm_id']!=farm_id or r['device_id']!=station['device_id'] for r in telemetry):raise ValueError('Telemetry scope mismatch')
            available_tools={t['name'] for t in get('chat/tools')}
            needed={'database.query_sensors','database.get_devices','database.get_alarms','weather.get_current','weather.get_forecast'}
            if not needed<=available_tools:raise ValueError('Required benchmark tools are not available to actor')
            weather=None
            weather_error=None
            try:weather=get(f'farms/{farm_id}/weather')
            except Exception as exc:weather_error=type(exc).__name__
        write_json(RUN/'inventory.json',devices)
        write_json(RUN/'telemetry-before.json',telemetry)
        write_json(RUN/'weather-before.json',{'data':weather,'error_type':weather_error})
        now=datetime.now(timezone.utc)
        stale=next((d for d in devices if d['device_type']=='sensor_node' and d['tb_id'] and d['latest_soil_moisture_at']
            and datetime.fromisoformat(d['latest_soil_moisture_at'])<now-timedelta(hours=24)),None)
        if stale:profile['bindings']['stale_station']=stale['tb_id']
        weather_ok=bool(weather and weather.get('is_configured') and weather.get('current') and not simulated(weather)
                        and farm.get('latitude') is not None and farm.get('longitude') is not None)
        reviewed=now.isoformat()
        for cid in CASES:
            config=profile['cases'][cid]
            ready=(cid!='AG12' or bool(stale)) and (int(cid[2:])<13 or weather_ok)
            reason=(f'Authenticated actor/farm verified; real telemetry and registered inventory at {reviewed}. '
                    'Reference calls reviewed against current tool schemas before capture; retain namespace contract from dataset.')
            if cid=='AG12':reason+=f' Stale station evidence: {stale}.' if stale else ' No verified stale station.'
            if int(cid[2:])>=13:reason+=' Live weather service/GPS verified.' if weather_ok else ' Real weather source not verified; unavailable.'
            config.update(available=ready,condition_evidence=reason,evidence_files=[str(RUN/'inventory.json'),str(RUN/'telemetry-before.json'),str(RUN/'weather-before.json')],
                before_probes=[{'path':'/farms/'+farm_id,'checks':[{'pointer':'/data/id','equals':farm_id}]}])
        profile['reviewed_by']='Codex automated schema/inventory/authenticated-API review, user-authorized AG01-AG20 run'
        profile['reviewed_at']=reviewed
        write_json(RUN/'profile-reviewed.json',profile)
        manifest=freeze(read(DEFAULT_DATASET),profile)
        write_json(RUN/'frozen.json',manifest)
        identity=model_identity(settings.ollama_host)
        preflight={'actor':{k:actor.get(k) for k in ('id','role','is_active')},'permissions':perms,'farm':farm,
            'station':station,'stale_station':stale,'weather_verified':weather_ok,'model':identity,
            'ragas_version':importlib.metadata.version('ragas'),'judge_deployment':settings.ragas_azure_deployment,
            'judge_input_token_cap':settings.ragas_judge_input_token_cap,'budget_ledger':settings.ragas_ledger_path,
            'pricing':{k:pricing[k] for k in ('verification','model','version','input_per_million','output_per_million')},
            'live_rpc':False,'case_ids':list(CASES),'token_file_deleted':not secret.exists(),
            'reference_limitations':'Internal UUID and ThingsBoard UUID refer to the same registered station; official metrics retain frozen literal-argument comparison. No references adjusted after capture.'}
        write_json(RUN/'preflight.json',preflight)
        write_json(RUN/'environment.json',{'versions':{d.metadata['Name']:d.version for d in importlib.metadata.distributions()}})
        print('Frozen AG01-AG20 references; judge cap=20000, no live RPC',flush=True)
        for row in rows:
            cid=row['case_id']
            case=next(c for c in manifest['cases'] if c['case_id']==cid)
            row.update(query=case['steps'][0]['text'],reference_tool_calls=case['reference_tool_calls'],
                reference_topics=case['reference_topics'],reference_goal=case['reference_goal'])
            row['status']='CAPTURING'
            aggregate(rows,manifest['manifest_sha256'])
            try:
                with httpx.Client(base_url=profile['api_base']+'/',headers={'Authorization':'Bearer '+token},timeout=20,trust_env=False) as client:
                    auth=client.get('auth/me')
                    if auth.status_code!=200:raise ValueError('Credential expired/rejected before '+cid)
                capture(manifest,RUN,[cid],live_rpc=False)
                cap=read(RUN/cid/'capture.json')
                row.update(capture_status=cap['status'],response=cap.get('response'),
                    actual_tool_calls=[c for m in cap.get('messages',[]) for c in m.get('tool_calls',[])],
                    backend_metrics=cap.get('backend_metrics',[]),exact_calls_match=cap.get('exact_calls_match'),
                    model_digest_before=cap.get('model_digest_before'),model_digest_after=cap.get('model_digest_after'))
                if cap['status']!='CAPTURED':
                    row['status']=cap['status']
                    row['metrics']={m:{'status':'BLOCKED','score':None,'reason':cap.get('reason',cap['status'])} for m in METRICS}
                    if cap['status'] in ('MODEL_DRIFT','POLICY_FAILURE'):raise ValueError('Policy/model drift; stop run')
                elif any(simulated(c['event'].get('output_data')) for c in cap.get('raw_calls',[])):
                    row['status']='DATA_UNVERIFIED'
                    row['metrics']={m:{'status':'BLOCKED','score':None,'reason':'Tool returned simulated/offline-estimate data'} for m in METRICS}
                else:
                    row['status']='SCORING'
                    aggregate(rows,manifest['manifest_sha256'])
                    asyncio.run(score(manifest,RUN,settings,[cid]))
                    result=read(RUN/'scores/baseline'/f'{cid}.json')
                    row.update(metrics=result['metrics'],judge_receipts=result['judge_receipts'],accounting=result['accounting'],
                        status='SCORED' if all(v['status']=='SCORED' for v in result['metrics'].values()) else 'PARTIAL_OR_BLOCKED')
            except Exception as exc:
                row['errors'].append({'type':type(exc).__name__,'reason':str(exc) if isinstance(exc,ValueError) else 'Inspect saved capture; HTTP details omitted'})
                row['status']='ERROR'
                if isinstance(exc,ValueError) and ('Credential' in str(exc) or 'Policy/model' in str(exc)):raise
            finally:
                receipts=[r for r in ledger.snapshot()['requests'] if r['category']=='judge' and r['case_key']==f'{RUN.name}:{cid}']
                if 'accounting' not in row:
                    row['accounting']={'requests':receipts,'cost_from_actual_usage_usd':sum(r['cost_nano'] for r in receipts if r['status']=='actual')/1e9,
                        'unreconciled_reserved_usd':sum(r['cost_nano'] for r in receipts if r['status']!='actual')/1e9}
                progress=aggregate(rows,manifest['manifest_sha256'])
                print('PROGRESS '+json.dumps(progress),flush=True)
    except Exception as exc:
        for row in rows:
            if row['status'] in ('NOT_RUN','CAPTURING','SCORING'):
                row.update(status='BLOCKED',metrics={m:{'status':'BLOCKED','score':None,'reason':'Run prerequisites failed: '+type(exc).__name__} for m in METRICS})
        write_json(RUN/'run-error.json',{'type':type(exc).__name__,'reason':str(exc) if isinstance(exc,ValueError) else 'See preflight/artifacts; sensitive details omitted'})
    finally:
        os.environ.pop('AGENT_BENCH_TOKEN',None)
        final=aggregate(rows,manifest['manifest_sha256'] if manifest else None)
        print('FINAL '+json.dumps(final),flush=True)


if __name__=='__main__':main()
