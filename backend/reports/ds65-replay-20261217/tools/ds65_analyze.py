"""Deterministic post-hoc analysis of a scored DS65 run (reads cases.json + captures only)."""
import collections as C
import glob
import json
import sys
from pathlib import Path

run = Path(sys.argv[1]); tag = sys.argv[2]
rows = json.loads((run / 'scores' / tag / 'cases.json').read_text(encoding='utf-8'))
rows = rows['cases'] if isinstance(rows, dict) else rows
caps = {Path(f).stem: json.loads(Path(f).read_text(encoding='utf-8')) for f in glob.glob(str(run / 'captures' / 'DS*.json'))}
F09 = {'DS40', 'DS41', 'DS42', 'DS43', 'DS44', 'DS52', 'DS65'}
SIDE = {'vietgap.create_draft', 'vietgap.confirm_record', 'device.control'}

out = {}
miss = C.Counter(); misroute_kb = []; vietgap_misuse = []; denials = C.Counter()
dur_ref = dur_sent = 0; ctl_calls = C.Counter()
for r in rows:
    cap = caps[r['case_id']]
    for e in cap['replay_events']:
        if e['outcome'] == 'FIXTURE_MISS':
            miss[e['name']] += 1
        if e['outcome'].startswith('DENIED'):
            denials[(e['name'], e['outcome'])] += 1
        if e['name'] == 'knowledge.search' and e['outcome'] == 'FIXTURE_MISS':
            misroute_kb.append((r['case_id'], e['turn']))
        if e['name'].startswith('vietgap.') and not any(c['name'].startswith('vietgap.') for c in r['reference_tool_calls']):
            vietgap_misuse.append((r['case_id'], e['turn'], e['name']))
        if e['name'] == 'device.control':
            ctl_calls[e['outcome']] += 1
            dur_sent += 'duration_minutes' in (e.get('arguments') or {})
    dur_ref += sum(1 for c in r['adapted_reference_tool_calls'] if c['name'] == 'device.control' and 'duration_minutes' in c['args'])

out['fixture_miss_by_tool'] = dict(miss.most_common())
out['knowledge_search_without_fixture'] = {'events': len(misroute_kb), 'cases': len({c for c, _ in misroute_kb})}
out['vietgap_tool_called_without_vietgap_reference'] = vietgap_misuse
out['denials'] = {f'{k[0]}:{k[1]}': v for k, v in denials.items()}
out['device_control_events'] = dict(ctl_calls)
out['device_control_duration'] = {'reference_calls_with_duration': dur_ref, 'agent_calls_with_duration': dur_sent}
out['cases_with_any_fixture_miss'] = sum(1 for r in rows if any(o['outcome'] == 'FIXTURE_MISS' for o in r['replay_outcomes']))
out['exact_functional_match'] = [r['case_id'] for r in rows if r['functional']['f1'] == 1]
out['zero_functional_f1'] = [r['case_id'] for r in rows if r['functional']['f1'] == 0]
out['per_case'] = [{'case_id': r['case_id'], 'group': r['group'],
                    'TCA': r['ragas']['TCA'].get('score'), 'TCF1': r['ragas']['TCF1'].get('score'),
                    'func_f1': r['functional']['f1'], 'categories': r['classification']['categories'],
                    'actual': [c['name'] for c in r['actual_calls']],
                    'reference': [c['name'] for c in r['adapted_reference_tool_calls']],
                    'latency_s': r['latency_s'], 'F09_duration_ambiguous': r['case_id'] in F09}
                   for r in rows]
dest = run / 'scores' / tag / 'error-analysis.json'
if dest.exists():
    raise SystemExit(f'{dest} exists')
dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps({k: v for k, v in out.items() if k != 'per_case'}, ensure_ascii=False, indent=1))
