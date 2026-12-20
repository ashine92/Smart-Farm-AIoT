"""Upper bound of raw RAGAS TCA / TCF1 that an agent obeying the runtime contract can reach on the current reference.

No agent, no model, no judge: synthetic transcripts are scored with the same ragas_tool_scores() the DS65 scorer uses.
Scenarios:
  S0_replica          actual = reference verbatim (evaluator sanity check; must be 1.0)
  S1_runtime_feasible actual = what a perfect agent can emit under the current runtime contract:
      * device.control without duration_minutes (hidden from the model, TIMED_CONTROL_UNSUPPORTED on DATA)
      * pump.get_history gains backend-owned start_ts/end_ts/channel_id (frozen by the backend, model cannot omit them)
      * any 'date' argument = run date (agent resolves "hôm nay" from the clock; reference pins 2026-12-15)
      * every other call verbatim, in reference order (best case)
  S2_feasible_no_denied  as S1, and calls the context cannot authorise (permission / farm scope) are not attempted
Run inside the container with the RAGAS venv:
  /app/evaluation/.venv-ragas/bin/python reports/ds65-replay-20261217/tools/ds65_reference_ceiling.py OUT.json [DATASET] [current|v3]
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, '/app')
from app.agent_benchmark.ds65.evaluate import ragas_tool_scores  # noqa: E402

DATASET = Path('/app/data/decision_support65.json')
REGISTRY = Path('/app/reports/ds65-replay-20261217/audit/registry-snapshot.json')
RUN_DATE = '2026-12-17'


def messages_for(case, calls):
    msgs = [{'role': 'user', 'content': case['turns'][0]['text']}]
    for c in calls:
        msgs.append({'role': 'assistant', 'content': '', 'tool_calls': [{'name': c['name'], 'args': c['args']}]})
        msgs.append({'role': 'tool', 'content': '{}'})
    for t in case['turns'][1:]:
        msgs.append({'role': 'user', 'content': t['text']})
    msgs.append({'role': 'assistant', 'content': 'ok'})
    return msgs


def feasible(case, registry, drop_denied):
    ctx = case['context_fixture']
    out = []
    for call in case['reference_tool_calls']:
        name, args = call['name'], dict(call['args'])
        perm = (registry.get(name) or {}).get('permission')
        denied = (perm and perm not in ctx.get('permissions', [])) or (
            args.get('farm_id') and args['farm_id'] not in ctx.get('allowed_farm_ids', []))
        if drop_denied and denied:
            continue
        if name == 'device.control':
            args.pop('duration_minutes', None)
        if name == 'pump.get_history':
            args.update(start_ts=1797220181857, end_ts=1797479381857, channel_id='pump')
        if 'date' in args:
            args['date'] = RUN_DATE
        out.append({'name': name, 'args': args})
    return out


BACKEND_OWNED = {'pump.get_history': ('start_ts', 'end_ts', 'channel_id')}


def protocol_v3(calls, rebase):
    """Proposed evaluator protocol v3: strip backend-owned args from the agent side; rebase reference dates to the run date."""
    out = []
    for c in calls:
        args = {k: v for k, v in c['args'].items() if k not in BACKEND_OWNED.get(c['name'], ())}
        if rebase and 'date' in args:
            args['date'] = RUN_DATE
        out.append({'name': c['name'], 'args': args})
    return out


async def main(out_path, dataset=DATASET, protocol='current'):
    data = json.loads(Path(dataset).read_text(encoding='utf-8'))
    registry = json.loads(REGISTRY.read_text(encoding='utf-8'))
    rows = []
    for case in data['cases']:
        ref = case['reference_tool_calls']
        if protocol == 'v3':
            ref = protocol_v3(ref, rebase=True)
        row = {'case_id': case['case_id'], 'group': case['primary_group']}
        for label, calls in (('S0_replica', ref), ('S1_runtime_feasible', feasible(case, registry, False)),
                             ('S2_feasible_no_denied', feasible(case, registry, True))):
            if protocol == 'v3':
                calls = protocol_v3(calls, rebase=False)
            scores = await ragas_tool_scores(messages_for(case, calls), ref)
            row[label] = {k: (v.get('score') if v['status'] == 'SCORED' else v['status']) for k, v in scores.items()}
        rows.append(row)

    def mean(label, metric):
        vals = [r[label][metric] for r in rows if isinstance(r[label][metric], float)]
        return {'mean': round(sum(vals) / len(vals), 4) if vals else None, 'n_scored': len(vals),
                'n_below_0_8': sum(v < 0.8 for v in vals)}
    summary = {label: {m: mean(label, m) for m in ('TCA', 'TCA_flex', 'TCF1')}
               for label in ('S0_replica', 'S1_runtime_feasible', 'S2_feasible_no_denied')}
    out = Path(out_path)
    if out.exists():
        raise SystemExit(f'{out} exists')
    out.write_text(json.dumps({'dataset': str(dataset), 'protocol': protocol, 'run_date_assumed': RUN_DATE, 'summary': summary, 'cases': rows}, ensure_ascii=False, indent=1),
                   encoding='utf-8')
    print(json.dumps(summary, indent=1))
    print('S1 cases < 0.8 TCA:', [r['case_id'] for r in rows if isinstance(r['S1_runtime_feasible']['TCA'], float)
                                   and r['S1_runtime_feasible']['TCA'] < 0.8])


if __name__ == '__main__':
    asyncio.run(main(sys.argv[1], *sys.argv[2:4]))
