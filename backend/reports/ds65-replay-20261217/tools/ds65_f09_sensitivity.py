"""Sensitivity only: functional F1 if device.control duration_minutes were ignored (dataset finding F09).

Runtime hides/strips duration_minutes (qwen_loop model_input_schema + args.pop), so the agent can never
send it. This does not change the primary metric; it quantifies how much of the gap is that contract conflict.
Run inside the backend container: python sens.py <run-dir> <tag>
"""
import json
import sys
from pathlib import Path
from statistics import mean

from app.agent_benchmark.ds65 import oracle as O
from app.agent_benchmark.ds65.__main__ import registry_snapshot
from app.agent_benchmark.ds65.capture import executed_calls
from app.agent_benchmark.ds65.dataset import load

run, tag = Path(sys.argv[1]), sys.argv[2]
data = load('data/decision_support65.json')
registry = registry_snapshot()
primary = {r['case_id']: r['functional']['f1'] for r in
           (lambda x: x['cases'] if isinstance(x, dict) else x)(json.loads((run / 'scores' / tag / 'cases.json').read_text(encoding='utf-8')))}

original = O.canonical_call
def lenient(name, args, ctx, run_date=None):
    n, a = original(name, args, ctx, run_date)
    if n == 'device.control':
        a = {k: v for k, v in a.items() if k != 'duration_minutes'}
    return n, a
O.canonical_call = lenient

rows = []
for case in data['cases']:
    cap = json.loads((run / 'captures' / f"{case['case_id']}.json").read_text(encoding='utf-8'))
    actual = [c for t in cap['turns'] for c in executed_calls(t['trace'])]
    f = O.functional_call_metrics(O.build_oracle(case, registry), actual, case['context_fixture'], cap.get('run_date'))
    rows.append((case['case_id'], primary[case['case_id']], f['f1']))
changed = [(c, p, s) for c, p, s in rows if p != s]
print(json.dumps({'run': str(run), 'primary_mean_f1': round(mean(p for _, p, _ in rows), 4),
                  'duration_ignored_mean_f1': round(mean(s for _, _, s in rows), 4),
                  'changed_cases': changed}, ensure_ascii=False))
