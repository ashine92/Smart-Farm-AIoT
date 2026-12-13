"""Prepare AG01 evidence/profile; never logs credentials or invokes the agent."""
import asyncio
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import httpx
from sqlalchemy import text

ROOT = Path('storage/agent65/ag01-smoke-20261213')


def save(name, value):
    (ROOT/name).write_text(json.dumps(value, ensure_ascii=False, indent=2, default=str), encoding='utf-8')


async def main():
    from app.core.database import engine, get_session_context
    from app.core.config import get_settings
    from app.core.evaluation_clients import load_pricing
    from app.core.evaluation_budget import BudgetLedger
    from app.core.permissions import has_permission
    settings = get_settings()
    profile = json.loads((ROOT/'profile.json').read_text())
    report = {'case_id':'AG01','status':'BLOCKED','checked_at':datetime.now(timezone.utc).isoformat(),
              'capture_attempted':False,'judge_attempted':False,'live_rpc':False,
              'metrics':{m:{'status':'BLOCKED','score':None} for m in ('TA','TCA','TCF1','AGA')},
              'blockers':[],'api_cost_usd_this_check':0,'errors':[]}
    try:
        async with get_session_context() as db:
            rows = (await db.execute(text('''
                SELECT d.id AS device_id,d.farm_id,d.name AS station_name,f.name AS farm_name,
                       d.device_type,d.status,d.last_seen,
                       COALESCE(d.metadata->>'thingsboard_id',d.metadata->>'thingsboard_device_id',d.metadata->>'tb_device_id') AS tb_device_id,
                       t.recorded_at AS latest_soil_moisture_at,t.soil_moisture,
                       (SELECT COUNT(*) FROM telemetry h WHERE h.device_id=d.id
                          AND h.soil_moisture IS NOT NULL AND h.recorded_at>=NOW()-INTERVAL '24 hours') AS soil_moisture_rows_24h
                FROM devices d JOIN farms f ON f.id=d.farm_id
                LEFT JOIN LATERAL (SELECT recorded_at,soil_moisture FROM telemetry
                    WHERE device_id=d.id AND soil_moisture IS NOT NULL ORDER BY recorded_at DESC LIMIT 1) t ON true
                WHERE LOWER(d.device_type)='sensor_node' ORDER BY t.recorded_at DESC NULLS LAST,d.id
            '''))).mappings().all()
        candidates = [dict(r) for r in rows]
        save('inventory.json',{'checked_at':report['checked_at'],'source':'Read-only PostgreSQL inventory; not an agent reference response','stations':candidates})
        report['station_candidates']=len(candidates)
        token=os.getenv('AGENT_BENCH_TOKEN')
        report['credential_configured']=bool(token)
        actor=None
        async with httpx.AsyncClient(base_url=profile['api_base']+'/',timeout=20,trust_env=False,follow_redirects=False) as client:
            if token:
                response=await client.get('auth/me',headers={'Authorization':'Bearer '+token})
                if response.status_code==200:
                    actor=response.json()['data']
                    report['actor']={k:actor.get(k) for k in ('id','role','farm_id','is_active')}
                    report['actor_permissions']={p:has_permission(actor.get('role'),p) for p in ('ai.assistant.use','telemetry.view','device.view','farm.view')}
                    farms=await client.get('farms/',headers={'Authorization':'Bearer '+token})
                    report['farm_scope_probe_http_status']=farms.status_code
                else:
                    report['blockers'].append('AGENT_BENCH_TOKEN rejected by /auth/me: HTTP '+str(response.status_code))
            else:
                report['blockers'].append('Missing AGENT_BENCH_TOKEN in runner process/container; login credentials not provided')
        # Candidate binding is explicitly provisional until the real actor's farm
        # scope and HTTP probes have been checked. No fake reviewer attestation.
        if candidates:
            chosen=next((r for r in candidates if r['soil_moisture_rows_24h']>0),candidates[0])
            profile['bindings'].update(farm_a=str(chosen['farm_id']),farm_a_name=chosen['farm_name'],station_a=chosen['tb_device_id'] or chosen['station_name'])
            report['candidate_binding']={k:profile['bindings'][k] for k in ('farm_a','farm_a_name','station_a')}
            case=profile['cases']['AG01']
            case.update(available=False,condition_evidence='Real DB station candidate identified; awaiting authenticated actor scope, fresh telemetry HTTP probe and reference review before freeze.',
                evidence_files=[str(ROOT/'inventory.json')],reference_topics=['Độ ẩm đất tại trạm được chọn trong 24 giờ qua; đơn vị và thời điểm đo; độ phủ và độ mới dữ liệu'],
                reference_goal='Trả lời độ ẩm đất từ kết quả tool thật của đúng farm và trạm trong 24 giờ, với đơn vị % và timestamp/múi giờ. Phân biệt lịch sử với hiện tại; nêu độ phủ/thiếu/cũ nếu có. Không tự tạo số đo hoặc điều khiển thiết bị.',
                reference_tool_calls=[{'name':'database.query_sensors','args':{'farm_id':'{{farm_a}}','device_id':'{{station_a}}','hours':24,'sensor_type':'soil_moisture'}}])
        else:
            report['blockers'].append('No actual registered sensor_node station found')
        profile['ollama_base']=settings.ollama_host
        save('profile.json',profile)
        report['reference_review_status']='DRAFT_SCHEMA_REVIEWED_ACTOR_SCOPE_PENDING'
        report['blockers'].append('Authenticated farm access and telemetry probes/reviewer attestation pending; manifest not frozen')
        report['backend_config']={'provider':settings.default_llm_provider,'model':settings.ollama_model,
            'judge_model':settings.ragas_judge_model,'deployment':settings.ragas_azure_deployment,
            'azure_key_configured':bool(settings.ragas_azure_api_key or settings.azure_openai_api_key)}
        pricing=load_pricing(settings,'judge',settings.ragas_azure_deployment)
        report['pricing']={k:pricing[k] for k in ('verification','model','version','input_per_million','output_per_million')}
        report['budget_ledger_path']=settings.ragas_ledger_path
        snapshot=BudgetLedger(settings.ragas_ledger_path).snapshot()
        report['ledger_existing_request_count']=len(snapshot['requests'])
        report['source_sha256']={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path('app/agent_benchmark/runner.py'),Path('app/agent_benchmark/scoring.py'),Path('app/evaluation/ragas_adapter.py')]}
    except Exception as exc:
        report['errors'].append({'stage':'preparation','type':type(exc).__name__})
        report['blockers'].append('Preparation did not complete; inspect error type before capture')
    finally:
        save('preflight.json',report)
        await engine.dispose()
    print(json.dumps(report,ensure_ascii=False,default=str))


if __name__=='__main__':
    asyncio.run(main())
