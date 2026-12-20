"""Sensitivity only (not an official score): what TCA/TCF1 would be if `sensor_type` on
database.query_sensors were treated like the other no-op arguments.

The registry documents `sensor_type` as "Ignored by the handler: every reading of the station
is returned. Do not split one request into several calls by sensor type." The reference still
splits by sensor_type. Variant E5 drops sensor_type on both sides and merges reference calls
that become identical (they would fetch the same data). Nothing is written to the run; the
result goes to the path given. Requires the RAGAS 0.4.3 venv.

usage: ds65_e5_sensitivity.py DATASET RUN_DIR OUT_JSON
"""
from __future__ import annotations

import asyncio
import copy
import json
import sys
from pathlib import Path


from app.agent_benchmark.ds65.evaluate import projected_messages, protocol_v3_inputs, ragas_tool_scores
from app.agent_benchmark.ds65.__main__ import registry_snapshot

IGNORED = {'database.query_sensors': {'sensor_type'}}


def drop_ignored(calls):
    out = []
    for c in calls:
        args = {k: v for k, v in c['args'].items() if k not in IGNORED.get(c['name'], set())}
        item = {'name': c['name'], 'args': args}
        if item not in out or c['name'] not in IGNORED:  # merge only calls the variant makes identical
            out.append(item)
    return out


def strip_messages(messages):
    messages = copy.deepcopy(messages)
    for m in messages:
        for c in m.get('tool_calls') or []:
            for k in IGNORED.get(c['name'], set()):
                c['args'].pop(k, None)
    return messages


async def main(dataset, run, out):
    data = json.loads(Path(dataset).read_text(encoding='utf-8'))
    registry = registry_snapshot()
    rows = []
    for case in data['cases']:
        path = Path(run) / 'captures' / f"{case['case_id']}.json"
        if not path.exists():
            continue
        capture = json.loads(path.read_text(encoding='utf-8'))
        if capture.get('status') != 'CAPTURED':
            continue
        msgs, refs = protocol_v3_inputs(projected_messages(capture), case['reference_tool_calls'], registry,
                                        case['context_fixture'], capture.get('run_date'))
        v3 = await ragas_tool_scores(msgs, refs)
        e5 = await ragas_tool_scores(strip_messages(msgs), drop_ignored(refs))
        rows.append({'case_id': case['case_id'], 'v3': {k: v3[k]['score'] for k in ('TCA', 'TCF1')},
                     'e5': {k: e5[k]['score'] for k in ('TCA', 'TCF1')}})

    def mean(key, metric):
        vals = [r[key][metric] for r in rows if r[key][metric] is not None]
        return round(sum(vals) / len(vals), 4) if vals else None
    result = {'status': 'SENSITIVITY_NOT_OFFICIAL', 'run': str(run), 'n': len(rows),
              'v3': {m: mean('v3', m) for m in ('TCA', 'TCF1')}, 'e5': {m: mean('e5', m) for m in ('TCA', 'TCF1')},
              'rows': rows}
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    if Path(out).exists():
        raise SystemExit(f'{out} exists')
    Path(out).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: result[k] for k in ('n', 'v3', 'e5')}))


if __name__ == '__main__':
    asyncio.run(main(*sys.argv[1:4]))
