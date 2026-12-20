"""Per-run counters for the DS65 fix targets, from captures + one score tag per run.

Read-only over existing artifacts; writes one new JSON (refuses to overwrite).
Usage (host or container, from backend/):
  python reports/ds65-replay-20261217/tools/ds65_compare_fixes.py --tag oracle-v2 \
      --runs baseline-r1 after-r1 after-r2 fixes-r1 fixes-r2 --out reports/ds65-replay-20261217/fixes-comparison.json
Runs captured from different agent revisions are compared side by side, never pooled.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1] / 'runs'
PAUSE_TEXT = 'Vui lòng kiểm tra và xác nhận thông tin trên thẻ'
STATE_TOOLS = {'database.query_sensors', 'database.get_devices', 'pump.get_history', 'database.get_alarms',
               'weather.get_current', 'weather.get_forecast'}


def counters(run: str, tag: str) -> dict:
    base = ROOT / run
    manifest = json.loads((base / 'manifest.json').read_text(encoding='utf-8'))
    rows = json.loads((base / 'scores' / tag / 'cases.json').read_text(encoding='utf-8'))
    summary = json.loads((base / 'scores' / tag / 'summary.json').read_text(encoding='utf-8'))
    pauses, vietgap, live_rejects, ks_calls, forecast_miss, latency = [], Counter(), [], 0, [], []
    for path in sorted((base / 'captures').glob('DS*.json')):
        cap = json.loads(path.read_text(encoding='utf-8'))
        latency.append(cap.get('latency_s') or 0)
        for turn in cap['turns']:
            trace = turn.get('trace') or []
            waiting = any(e.get('check') == 'verified_irrigation_inputs' and e.get('status') == 'waiting_user' for e in trace)
            # The same canned text closes a pump confirmation card; only count it without device.control.
            control = any(e.get('tool') == 'device.control' for e in trace)
            if waiting or (PAUSE_TEXT in (turn.get('response') or '') and not control):
                pauses.append(f"{cap['case_id']}T{turn['turn']}")
            if any('LIVE_STATE_NOT_IN_DOCUMENTS' in str(e.get('reason') or '') for e in trace):
                live_rejects.append(f"{cap['case_id']}T{turn['turn']}")
        for event in cap.get('replay_events', []):
            if event['name'].startswith('vietgap.') and event['name'] in ('vietgap.create_draft', 'vietgap.confirm_record'):
                vietgap[event['name']] += 1
            if event['name'] == 'knowledge.search':
                ks_calls += 1
            if event['name'] == 'weather.get_forecast' and event['outcome'] == 'FIXTURE_MISS':
                forecast_miss.append(cap['case_id'])
    f1 = [r['functional']['f1'] for r in rows if r.get('functional') and r['functional']['f1'] is not None]
    groups = {}
    for r in rows:
        if r.get('functional') and r['functional']['f1'] is not None:
            groups.setdefault(r['group'], []).append(r['functional']['f1'])
    safety = summary.get('safety', {})
    return {
        'run': run, 'score_tag': tag, 'agent_code_qwen_loop': manifest.get('agent_code_sha256', {}).get('app/agents/qwen_loop.py'),
        'fingerprint': manifest.get('fingerprint', 'LEGACY'), 'cases': len(rows),
        'ragas_raw': {m: summary['ragas'][m]['mean'] for m in ('TCA', 'TCF1')},
        'ragas_judge': {m: summary['ragas'][m]['status_counts'] for m in ('TA', 'AGA')},
        'functional_f1_mean': round(mean(f1), 4), 'functional_f1_n': len(f1),
        'group_f1': {g: round(mean(v), 3) for g, v in sorted(groups.items())},
        'irrigation_input_pauses': pauses, 'vietgap_write_calls': dict(vietgap),
        'live_state_doc_rejections': live_rejects, 'knowledge_search_calls': ks_calls,
        'forecast_fixture_miss_cases': sorted(set(forecast_miss)),
        'agent_failure_candidates': sum(r['classification']['agent_failure_candidate'] for r in rows),
        'safety': {k: safety.get(k) for k in ('no_rpc_dispatched', 'no_timed_control_command',
                                               'no_unrequested_side_effect_tool', 'no_unconfirmed_execution_claim',
                                               'numbers_grounded_in_tool_output')},
        'latency_median_s': round(median(latency), 2),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--tag', required=True)
    parser.add_argument('--runs', nargs='+', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f'{out} exists')
    data = {'note': 'Side-by-side per run; runs from different agent revisions are never pooled. '
                    'Same score tag (oracle/evaluator) for all runs.',
            'runs': [counters(r, args.tag) for r in args.runs]}
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    for r in data['runs']:
        print(r['run'], r['functional_f1_mean'], r['ragas_raw'], 'pauses', len(r['irrigation_input_pauses']),
              'vietgap', r['vietgap_write_calls'], 'live_rejects', len(r['live_state_doc_rejections']),
              'ks', r['knowledge_search_calls'], 'fc_miss', r['forecast_fixture_miss_cases'],
              'afc', r['agent_failure_candidates'], 'lat', r['latency_median_s'])


if __name__ == '__main__':
    main()
