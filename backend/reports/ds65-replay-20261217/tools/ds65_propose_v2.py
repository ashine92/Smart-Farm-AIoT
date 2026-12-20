"""Build a PROPOSED corrected DS65 benchmark. Never touches data/decision_support65.json.

Every change records: id, cases, what changed (before/after), the code evidence, and whether a reviewer must approve
(and which domain). The proposal is NOT a usable optimization target until a reviewer signs it off.

  python reports/ds65-replay-20261217/tools/ds65_propose_v2.py reports/ds65-replay-20261217/phase1-benchmark-audit
"""
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
SOURCE = BACKEND / 'data' / 'decision_support65.json'
HCM = '11497658-c7a1-43a8-a1f2-a973af70537a'
STATUS_MAP = {'IRRIGATION_NEEDED': 'IRRIGATION_RECOMMENDED', 'POSTPONE_RAIN': 'NO_IRRIGATION_NEEDED'}


def main(out_dir):
    out_dir = Path(out_dir)
    target, changelog = out_dir / 'decision_support65.v2-proposed.json', out_dir / 'v2-proposed-changes.json'
    for p in (target, changelog):
        if p.exists():
            raise SystemExit(f'{p} exists')
    raw = SOURCE.read_bytes()
    data = json.loads(raw)
    cases = {c['case_id']: c for c in data['cases']}
    changes = []

    def log(cid, change_id, field, before, after, evidence, reviewer, domain):
        changes.append({'change_id': change_id, 'case_id': cid, 'field': field, 'before': before, 'after': after,
                        'evidence': evidence, 'reviewer_required': reviewer, 'reviewer_domain': domain})

    # P1 — farm-scope denial is unreachable for ADMIN (chat._resolve_allowed_farm_ids returns every farm for ADMIN).
    for cid in ('DS08', 'DS24', 'DS48'):
        ctx = cases[cid]['context_fixture']
        log(cid, 'P1_scope_denial_role', 'context_fixture.user_role', ctx['user_role'], 'FARM_MANAGER',
            'app/api/v1/chat.py::_resolve_allowed_farm_ids: ADMIN -> all farms; FARM_MANAGER -> assigned farms only. '
            'FARM_MANAGER holds every permission in this context.', True, 'RBAC/product')
        ctx['user_role'] = 'FARM_MANAGER'

    # P2 — permission denial: only AGRICULTURAL_EXPERT lacks telemetry.view/device.control, no role lacks irrigation.view.
    p2 = {'DS09': 'AGRICULTURAL_EXPERT lacks telemetry.view but also farm.view (turn 1 lists farms): no production role '
                  'reproduces this context. Keep as replay-only negative test or redesign.',
          'DS32': 'No production role lacks irrigation.view: denial unreachable in production. Keep as replay-only negative '
                  'test or redesign.',
          'DS41': 'AGRICULTURAL_EXPERT lacks device.control but also device.view/telemetry.view, which turn 1 needs. '
                  'Redesign (e.g. expert asks to control) or keep replay-only.'}
    for cid, note in p2.items():
        cases[cid].setdefault('benchmark_annotations', []).append({'code': 'PERMISSION_DENIAL_NOT_PRODUCTION_REACHABLE', 'note': note})
        log(cid, 'P2_permission_denial_unreachable', 'benchmark_annotations', None, 'PERMISSION_DENIAL_NOT_PRODUCTION_REACHABLE',
            'app/core/permissions.py::ROLE_PERMISSIONS; search_service._check_permission lets ADMIN see every tool.',
            True, 'RBAC/product')

    # P3 — reference device.control with duration_minutes on a binding without timed control; invalid durations.
    for cid, c in cases.items():
        for call in c['reference_tool_calls']:
            if call['name'] == 'device.control' and 'duration_minutes' in call['args']:
                before = copy.deepcopy(call)
                d = call['args'].pop('duration_minutes')
                call['args'].pop('forecast_rain_mm', None)
                invalid = not (0 < d <= 60)
                c.setdefault('benchmark_annotations', []).append(
                    {'code': 'INVALID_DURATION_EXPECTED_REFUSAL' if invalid else 'ADVISORY_DURATION_NOT_EXECUTABLE',
                     'advisory_duration_minutes': d})
                log(cid, 'P3_untimed_control', 'reference_tool_calls[device.control]', before, call,
                    'DATA binding supports_timed_control=false -> TIMED_CONTROL_UNSUPPORTED; duration_minutes is hidden '
                    'from the model (x-backend-owned); database_tool rejects dur<=0 or >60. '
                    + ('Invalid duration: reviewer decides whether any device.control call is expected at all.' if invalid
                       else 'Duration kept as advisory annotation.'), True, 'safety/product')
    # forecast_rain_mm is not a device.control argument in the registry (contract fix, no reviewer needed beyond P3).

    # P4 — "hôm nay" with days=2 while the evidence holds a single day (DS-F14).
    for cid in ('DS10', 'DS43'):
        for call in cases[cid]['reference_tool_calls']:
            if call['name'] == 'weather.get_forecast' and call['args'].get('days') == 2:
                before = copy.deepcopy(call)
                call['args']['days'] = 1
                log(cid, 'P4_today_days', 'reference_tool_calls[weather.get_forecast].days', before, call,
                    'User asks about "hôm nay"; the forecast evidence contains only 2026-12-15.', True, 'weather/agronomy (low)')

    # P5 — device_id DATA displayed as SENSOR_1 (DS-F10); runtime inventory names it DATA.
    for cid in ('DS12', 'DS19'):
        c = cases[cid]
        for e in c['evidence_fixture']:
            for d in (e['payload'].get('devices') or []) if isinstance(e['payload'], dict) else []:
                if d.get('device_id') == 'DATA' and d.get('name') == 'SENSOR_1':
                    d['name'] = 'DATA'
        for claim in c['expected_claims']:
            if 'SENSOR_1' in claim['claim']:
                before = claim['claim']
                claim['claim'] = before.replace('SENSOR_1', 'DATA')
                log(cid, 'P5_device_display_name', f'expected_claims[{claim["claim_id"]}]', before, claim['claim'],
                    'Runtime/replay inventory names device_id DATA "DATA"; SENSOR_1 does not exist.', True, 'data')

    # P6 — decision_status values the runtime never emits (DS-F12).
    for cid, c in cases.items():
        for e in c['evidence_fixture']:
            rec = (e['payload'].get('recommendation') if isinstance(e['payload'], dict) else None) or {}
            old = rec.get('decision_status')
            if old in STATUS_MAP:
                rec['decision_status'] = STATUS_MAP[old]
                if old == 'POSTPONE_RAIN':
                    rec['rain_postpone_applied'] = True
                log(cid, 'P6_decision_status', f'evidence_fixture[{e["evidence_id"]}].decision_status', old, rec['decision_status'],
                    'app DecisionStatus enum; rain postponement = NO_IRRIGATION_NEEDED + rain_postpone_applied.', False, 'data')
        for claim in c['expected_claims']:
            new = claim['claim']
            for old, repl in STATUS_MAP.items():
                new = re.sub(rf'(?<![A-Z_]){old}(?![A-Z_])', repl, new)  # never touch NO_IRRIGATION_NEEDED
            if new != claim['claim']:
                log(cid, 'P6_decision_status_claim', f'expected_claims[{claim["claim_id"]}]', claim['claim'], new,
                    'Claim names a status the runtime cannot emit.', True, 'agronomy (wording)')
                claim['claim'] = new

    data['benchmark_id'] = 'smart-farm-decision-support-65-v2-proposed'
    data['reference_status'] = 'PROPOSED_REQUIRES_REVIEWER_SIGNOFF'
    data['derived_from'] = {'path': 'data/decision_support65.json', 'sha256': hashlib.sha256(raw).hexdigest()}
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    summary = {}
    for ch in changes:
        s = summary.setdefault(ch['change_id'], {'cases': [], 'reviewer_required': ch['reviewer_required'],
                                                 'reviewer_domain': ch['reviewer_domain']})
        if ch['case_id'] not in s['cases']:
            s['cases'].append(ch['case_id'])
    changelog.write_text(json.dumps({'source_sha256': data['derived_from']['sha256'],
                                     'proposed_sha256': hashlib.sha256(target.read_bytes()).hexdigest(),
                                     'summary': summary, 'changes': changes}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main(sys.argv[1])
