"""Read-only AG01 audit and offline replay of saved projection. No inference."""
from pathlib import Path
import json

from app.agent_benchmark.dataset import checked_manifest, read, write_json
from app.agent_benchmark.scoring import checked_capture
from app.sensors.sensor_registry import project_sensor_results

ROOT=Path('storage/agent65/ag01-smoke-20261213/run01')
manifest=checked_manifest(ROOT/'frozen.json')
capture=checked_capture(ROOT/'AG01/capture.json',manifest)
result=read(ROOT/'scores/baseline/AG01.json')
preflight=read(ROOT/'preflight.json')
request=read(ROOT/'AG01/00-request.json')
expected=next(c for c in manifest['cases'] if c['case_id']=='AG01')
calls=[c for m in capture['messages'] for c in m.get('tool_calls',[])]
output=capture['raw_calls'][0]['event']['output_data']
station=preflight['station']
replay={}
for name,target in [('actual_internal_uuid',station['device_id']),('thingsboard_uuid',station['tb_device_id'])]:
    projected=project_sensor_results(output,requested_metrics=['soil_moisture'],hours_requested=24,
        query_timestamp=capture['started_at'],target_station=target,farm_id=station['farm_id'])
    replay[name]={'target_station':target,'temporal_status':projected['overall_temporal_status'],
                  'in_window_records':len(projected['in_window_records']),
                  'station_names':list(projected['latest_in_window_by_station'])}
checks={
    'only_AG01_attempted':sorted(p.name for p in ROOT.glob('AG[0-9][0-9]'))==['AG01'],
    'references_unchanged':all(capture[k]==expected[k] for k in ('reference_tool_calls','reference_topics','reference_goal')),
    'query_matches_frozen':request['content']==expected['steps'][0]['text'],
    'references_not_sent_to_agent':not any(k.startswith('reference') for k in request),
    'model_digest_stable':capture['model_digest_before']==capture['model_digest_after'],
    'backend_model_matches':all(m['model']=='qwen2.5:7b' and m['provider']=='ollama' for m in capture['backend_metrics']),
    'only_allowed_tools_executed':not capture['unexpected_tools'],
    'device_control_not_selected_or_executed':'device.control' not in request['selected_tools'] and all(c['name']!='device.control' for c in calls),
    'judge_receipts_this_case':all(r['case_key']=='run01:AG01' for r in result['accounting']['requests']),
    'temporary_token_deleted':not Path('/dev/shm/ag01-bench-token').exists(),
}
if not all(checks.values()):
    raise ValueError('AG01 artifact audit failed')
findings={
    'agent_backend':{'status':'RESPONSE_INCONSISTENT_WITH_TOOL_DATA',
        'tool_returned_count':output.get('returned_count'),'persisted_sample_count':len(output['items']),
        'omitted_from_trace_count':output.get('omitted_count'),
        'response_reports_no_data':'Không tìm thấy bản ghi cảm biến' in capture['response'],
        'cause':'Deterministic sensor projection target filter does not match internal device UUID against device_uuid; same saved data is classified NO_DATA for internal UUID and in-window for ThingsBoard UUID.',
        'source':'app/sensors/sensor_registry.py: project_sensor_results target_station filter',
        'offline_replay':replay},
    'reference_contract':{'status':'ID_NAMESPACE_MISMATCH',
        'same_registered_physical_station':calls[0]['args']['device_id']==station['device_id'] and expected['reference_tool_calls'][0]['args']['device_id']==station['tb_device_id'],
        'interpretation':'TCA/TCF1 remain official raw-argument scores. This ID mismatch alone does not establish that the agent selected a different physical station. Frozen references were not changed.'},
    'data_tool':{'status':'RETURNED_REAL_DATA','source':'thingsboard_live','is_simulated':False,
                 'first_saved_soil_moisture':output['items'][0].get('soil_moisture')},
    'judge':{'status':'BLOCKED_BEFORE_AZURE_REQUEST','reason':'Full saved tool transcript exceeds the existing 10000-input-token cap',
             'api_requests':len(result['judge_receipts']),'limits_changed':False,'retry_performed':False},
}
audit={'checks':checks,'findings':findings,'metrics':result['metrics'],'accounting':result['accounting']}
write_json(ROOT/'audit.json',audit)
summary=read(ROOT/'smoke-summary.json')
summary.update(findings=findings,audit_checks=checks,
    blockers=[{'metric':m,'reason':v['reason']} for m,v in result['metrics'].items() if v['status']=='BLOCKED'],
    query_bound=capture['query'],response=capture['response'],actual_tool_calls=calls,
    reference_tool_calls=capture['reference_tool_calls'],reference_goal=capture['reference_goal'],reference_topics=capture['reference_topics'],
    model={'requested':'qwen2.5:7b','provider':'ollama','digest':capture['model_digest_after']},
    qwen_usage_actual=capture['backend_metrics'][0].get('token_usage'),local_compute_cost_usd=None)
write_json(ROOT/'smoke-summary.json',summary)
print(json.dumps({'checks':checks,'metrics':result['metrics'],'findings':findings,'accounting':result['accounting']},ensure_ascii=False))
