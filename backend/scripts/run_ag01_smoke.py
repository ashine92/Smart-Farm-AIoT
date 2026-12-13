"""Exactly one real AG01 attempt. Consumes a private RAM token; no retries/RPC."""
import asyncio
import importlib.metadata
import json
import math
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.agent_benchmark.dataset import DEFAULT_DATASET, freeze, read, write_json
from app.agent_benchmark.runner import capture, model_identity
from app.agent_benchmark.scoring import score
from app.core.config import get_settings
from app.core.evaluation_budget import BudgetLedger
from app.core.evaluation_clients import load_pricing
from app.core.permissions import has_permission

BASE=Path('storage/agent65/ag01-smoke-20261213')
RUN=BASE/'run01'
METRICS=('TA','TCA','TCF1','AGA')


def main():
    RUN.mkdir(parents=True,exist_ok=False)
    summary={'case_ids':['AG01'],'status':'BLOCKED','stage':'credential',
        'capture_attempted':False,'judge_attempted':False,'live_rpc':False,
        'metrics':{m:{'status':'BLOCKED','score':None} for m in METRICS},
        'errors':[],'blockers':[], 'accounting':{'cost_from_actual_usage_usd':0,'usage_actual':None},
        'artifact_dir':str(RUN),'started_at':datetime.now(timezone.utc).isoformat()}
    try:
        secret=Path('/dev/shm/ag01-bench-token')
        if secret.exists():
            try:
                if secret.stat().st_mode & 0o077:
                    raise ValueError('Token file must be private mode 600')
                token=secret.read_text(encoding='utf-8-sig').strip()
            finally:
                secret.unlink()
        else:
            token=os.getenv('AGENT_BENCH_TOKEN','').strip()
        if not token:
            raise ValueError('Missing nonempty access token in runner')
        os.environ['AGENT_BENCH_TOKEN']=token
        summary['temporary_token_deleted']=not secret.exists()
        settings=get_settings()
        summary['stage']='preflight'
        if settings.default_llm_provider!='ollama' or settings.ollama_model!='qwen2.5:7b':
            raise ValueError('Backend settings do not select Ollama qwen2.5:7b')
        if importlib.metadata.version('ragas')!='0.4.3':
            raise ValueError('RAGAS must be 0.4.3')
        if settings.ragas_judge_model!='gpt-5-mini' or settings.ragas_judge_provider!='azure':
            raise ValueError('Judge must be Azure GPT-5-mini')
        pricing=load_pricing(settings,'judge',settings.ragas_azure_deployment)
        ledger=BudgetLedger(settings.ragas_ledger_path)
        before=ledger.snapshot()
        before_ids={r['id'] for r in before['requests']}
        summary['budget_ledger_path']=settings.ragas_ledger_path
        summary['ragas_version']=importlib.metadata.version('ragas')
        summary['judge_deployment']=settings.ragas_azure_deployment
        summary['pricing']={k:pricing.get(k) for k in ('verification','model','version','input_per_million','output_per_million')}
        profile=read(BASE/'profile.json')
        farm_id=profile['bindings']['farm_a']
        station=next(s for s in read(BASE/'inventory.json')['stations']
                     if s['farm_id']==farm_id and s['tb_device_id']==profile['bindings']['station_a'])
        with httpx.Client(base_url=profile['api_base']+'/',headers={'Authorization':'Bearer '+token},
                          timeout=30,follow_redirects=False,trust_env=False) as client:
            def get(path):
                r=client.get(path)
                if r.status_code!=200:
                    raise ValueError(f'Preflight GET {path.split("?")[0]} returned HTTP {r.status_code}')
                return r.json()['data']
            actor=get('auth/me')
            if not actor.get('is_active'):
                raise ValueError('Actor is not active')
            permissions={p:has_permission(actor['role'],p) for p in ('ai.assistant.use','telemetry.view','farm.view')}
            if not all(permissions.values()):
                raise ValueError('Actor lacks required assistant/telemetry/farm permission')
            farm=get('farms/'+farm_id)
            if farm['id']!=farm_id:
                raise ValueError('Farm identity differs from binding')
            telemetry_path=f'telemetry/device/{station["device_id"]}?hours=24'
            telemetry=get(telemetry_path)
            samples=[r for r in telemetry if r.get('soil_moisture') is not None]
            if not samples or any(r['device_id']!=station['device_id'] or r['farm_id']!=farm_id for r in samples):
                raise ValueError('No verified 24-hour soil-moisture data for the bound station')
            if not all(isinstance(r['soil_moisture'],(int,float)) and math.isfinite(r['soil_moisture']) for r in samples):
                raise ValueError('Invalid numeric soil-moisture telemetry')
            tools=get('chat/tools')
            if not any(t.get('name')=='database.query_sensors' for t in tools):
                raise ValueError('database.query_sensors is not available to actor')
        write_json(RUN/'telemetry-before.json',telemetry)
        proof={'checked_at':datetime.now(timezone.utc).isoformat(),
            'actor':{k:actor.get(k) for k in ('id','role','farm_id','is_active')},
            'permissions':permissions,'farm':{'id':farm['id'],'name':farm['name']},
            'station':station,'soil_moisture_rows_24h':len(samples),
            'latest_soil_moisture_at':max(r['recorded_at'] for r in samples),
            'schema_source':'app/mcp/tools/database_tool.py: database.query_sensors',
            'reviewer':'Codex automated schema/inventory/authenticated-API review, authorized by user',
            'reference_basis':'Independent tool schema, registered inventory, authenticated scope and historical telemetry; before any agent request',
            'review_limitations':'References contain stable business arguments. Extra runtime arguments remain in actual calls; no post-capture reference changes.'}
        write_json(RUN/'preflight.json',proof)
        identity=model_identity(settings.ollama_host)
        write_json(RUN/'model-preflight.json',identity)
        profile['ollama_base']=settings.ollama_host
        profile['reviewed_by']=proof['reviewer']
        profile['reviewed_at']=proof['checked_at']
        profile['cases']['AG01'].update(available=True,
            condition_evidence=f'Authenticated actor has farm and telemetry access; {len(samples)} genuine 24-hour soil-moisture rows for station {station["device_id"]}. Historical timestamps must not be called current.',
            evidence_files=[str(RUN/'preflight.json'),str(RUN/'telemetry-before.json')],
            before_probes=[{'path':'/farms/'+farm_id,'checks':[{'pointer':'/data/id','equals':farm_id}]},
                {'path':'/'+telemetry_path,'checks':[{'pointer':'/data/0/device_id','equals':station['device_id']},
                 {'pointer':'/data/0/recorded_at','max_age_seconds':86400}]}])
        if [cid for cid,cfg in profile['cases'].items() if cfg['available']]!=['AG01']:
            raise ValueError('Only AG01 may be available in this smoke profile')
        write_json(RUN/'profile-reviewed.json',profile)
        manifest=freeze(read(DEFAULT_DATASET),profile)
        write_json(RUN/'frozen.json',manifest)
        summary['query_bound']=next(c for c in manifest['cases'] if c['case_id']=='AG01')['steps'][0]['text']
        summary['reference_tool_calls']=next(c for c in manifest['cases'] if c['case_id']=='AG01')['reference_tool_calls']
        summary['stage']='capture'
        summary['capture_attempted']=True
        write_json(RUN/'smoke-summary.json',summary)
        print('AG01 references frozen; starting exactly one authenticated whole-agent capture',flush=True)
        try:
            capture(manifest,RUN,['AG01'],live_rpc=False)
        except Exception as exc:
            summary['errors'].append({'category':'capture','type':type(exc).__name__})
        record=read(RUN/'AG01/capture.json')
        summary['capture_status']=record['status']
        summary['response']=record.get('response')
        summary['actual_tool_calls']=[c for m in record.get('messages',[]) for c in m.get('tool_calls',[])]
        summary['backend_metrics']=record.get('backend_metrics',[])
        summary['exact_calls_match']=record.get('exact_calls_match')
        if record['status'] not in ('CAPTURED','POLICY_FAILURE'):
            summary['blockers'].append('Capture is not verified; no judge requests allowed')
        else:
            summary['stage']='score'
            summary['judge_attempted']=True
            write_json(RUN/'smoke-summary.json',summary)
            print('AG01 capture completed; scoring only TA/TCA/TCF1/AGA',flush=True)
            # Explicit judge opt-in applies only to this evaluation process.
            asyncio.run(score(manifest,RUN,settings.model_copy(update={'ragas_judge_enabled':True}),['AG01']))
            result=read(RUN/'scores/baseline/AG01.json')
            summary['metrics']=result['metrics']
            summary['accounting']=result['accounting']
            summary['judge_models_returned']=sorted({r['model'] for r in result['judge_receipts']})
            summary['status']='SCORED' if all(v['status']=='SCORED' for v in result['metrics'].values()) else 'PARTIAL_OR_BLOCKED'
            summary['stage']='complete'
        new=[r for r in ledger.snapshot()['requests'] if r['id'] not in before_ids and r['case_key']==f'{RUN.name}:AG01' and r['category']=='judge']
        write_json(RUN/'cost-receipts.json',new)
        write_json(RUN/'environment.json',{'versions':{d.metadata['Name']:d.version for d in importlib.metadata.distributions()},'model':identity})
    except Exception as exc:
        summary['errors'].append({'stage':summary['stage'],'type':type(exc).__name__,
                                  'reason':str(exc) if isinstance(exc,ValueError) else 'See saved artifacts; sensitive HTTP details omitted'})
    finally:
        os.environ.pop('AGENT_BENCH_TOKEN',None)
        summary['completed_at']=datetime.now(timezone.utc).isoformat()
        write_json(RUN/'smoke-summary.json',summary)
    print(json.dumps({k:summary.get(k) for k in ('case_ids','status','stage','capture_status','metrics','errors','blockers','accounting','artifact_dir')},ensure_ascii=False),flush=True)


if __name__=='__main__':
    main()
