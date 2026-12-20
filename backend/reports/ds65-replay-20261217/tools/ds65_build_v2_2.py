"""Build data/decision_support65_v2_2.json from v2.1 + the decisions of 2026-12-18.

User, 2026-12-18:
 (b) "Sửa reference trong v2.2: chỉnh các call mẫu để phản ánh hành vi tool hiện tại, giữ nguyên giao thức chấm"
 (c) DS48: out-of-scope refusal; Tien Giang Pineapple Farm is no longer in the FARM_MANAGER scope; add the real
     FARM_MANAGER permissions to the dataset. DS53/DS54: turn-3 wording confirmed. DS62: the turn only proposes
     turning the pump on, without a duration.
 (d) "Bỏ "plot_id": "MD2_ZONE_01" ở các câu hỏi trong dataset, hệ thống chỉ dùng "farm_id""

Groups
 B  merge database.query_sensors reference calls that differ only in sensor_type. The handler
    (app/mcp/tools/database_tool.py::query_sensors) filters by farm_id and hours only and returns every metric of
    every station; the split calls fetch identical data. The merged call keeps the shared arguments.
 S  FARM_MANAGER cases (DS08, DS24, DS48): permissions = ROLE_PERMISSIONS[FARM_MANAGER]; allowed_farm_ids = the
    farms assigned to the `manager` account in the database (read-only query 2026-12-18). Reference calls to a farm
    outside allowed_farm_ids are removed: target resolution blocks them with FORBIDDEN_SCOPE before any tool runs
    (validation trace of DS08/DS24/DS48, runs p3r2b-v21-a/b/c), so no executed call can match them.
 T  DS62 turn 3 without "trong 20 phút".
 P  plot_id removed from reference arguments, evidence payloads and the irrigation contract field lists; turn
    texts and expectations no longer name the zone code MD2_ZONE_01.
 R  DS53/DS54 turn-3 wording (built in v2.1) confirmed by the user: reviewer flag cleared.
DS37 (multi-zone clarification) and DS65 (timed wording in turn 3) are deliberately unchanged; see report 08.
v1, v2 and v2.1 are never modified; outputs refuse to overwrite.
"""
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path('data/decision_support65_v2_1.json')
BASE_SHA = 'f5f1bb1edaad3c02f20fd7e298e9ef6daf2e2f6ebad71080e8a7e19da5770d06'
TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/decision_support65_v2_2.json')
CHANGELOG = Path(sys.argv[2] if len(sys.argv) > 2 else
                 'reports/ds65-replay-20261217/phase1-benchmark-audit/v2.2-approved-changes.json')

FARM_MANAGER_PERMISSIONS = sorted([
    'farm.view', 'farm.manage', 'farm.create', 'farm.delete', 'device.view', 'device.manage', 'device.control',
    'telemetry.view', 'telemetry.create', 'alarm.view', 'alarm.manage', 'recommendation.view', 'irrigation.view',
    'farm_log.view', 'farm_log.create', 'kb.view', 'ai.assistant.use', 'ai.web_search.use', 'vietgap.view',
    'vietgap.create', 'vietgap.manage', 'vietgap.export'])
# user `manager` (FARM_MANAGER) in user_farm_assignments, read-only query 2026-12-18
MANAGER_FARMS = ['045d1537-2677-4963-b114-725fb50061db',  # Dak Lak Coffee Estate
                 '320343a5-66a1-41f9-adea-72db7eb194ba',  # Dong Nai Pepper Farm
                 '11497658-c7a1-43a8-a1f2-a973af70537a']  # Nông trại Dứa HCM
TIEN_GIANG = '3fbe590c-03d6-4063-bf9d-9a37295b6a29'

APPROVAL = {'B': '(b) 2026-12-18', 'S': '(c) DS48 2026-12-18', 'T': '(c) DS62 2026-12-18',
            'P': '(d) 2026-12-18', 'R': '(c) DS53/DS54 2026-12-18'}

# (case, path, old substring, new substring, group, reviewer_required)
TEXT_EDITS = [
    ('DS62', 'turns.2.text', ' trong 20 phút', '', 'T', False),
    ('DS62', 'turns.1.text', 'Chạy phân tích tưới FAO-56 cho MD2_ZONE_01 hôm nay.', 'Chạy phân tích tưới FAO-56 hôm nay.', 'P', False),
    ('DS27', 'turns.1.text', 'hôm nay có cần tưới cho khu MD2_ZONE_01 không', 'hôm nay có cần tưới không', 'P', False),
    ('DS27', 'recommendation_expectation.decision', 'cho MD2_ZONE_01 ', 'cho Nông trại Dứa HCM ', 'P', False),
    ('DS28', 'turns.0.text', 'Hôm nay khu MD2_ZONE_01 ở Nông trại Dứa HCM có cần tưới không?',
     'Hôm nay Nông trại Dứa HCM có cần tưới không?', 'P', False),
    ('DS28', 'expected_claims.C2.claim', 'thiếu diện tích khu tưới', 'thiếu diện tích tưới', 'P', False),
    ('DS29', 'turns.0.text', 'cho khu MD2_ZONE_01 ở Nông trại Dứa HCM', 'cho Nông trại Dứa HCM', 'P', False),
    ('DS30', 'turns.0.text', 'Kiểm tra nhu cầu tưới khu MD2_ZONE_01 hôm nay.', 'Kiểm tra nhu cầu tưới hôm nay.', 'P', False),
    ('DS32', 'turns.1.text', ' cho khu MD2_ZONE_01.', '.', 'P', False),
    ('DS32', 'reference_goal', 'cho khu MD2_ZONE_01 ở lượt 2', 'ở lượt 2', 'P', False),
    ('DS33', 'turns.0.text', 'Phân tích nhu cầu tưới khu MD2_ZONE_01 hôm nay.', 'Phân tích nhu cầu tưới hôm nay.', 'P', False),
    ('DS33', 'recommendation_expectation.decision', 'tại lô MD2_ZONE_01', 'tại ruộng', 'P', False),
    ('DS35', 'recommendation_expectation.decision', 'của lô MD2_ZONE_01', 'của ruộng dứa', 'P', False),
    ('DS36', 'turns.0.text', ' cho khu MD2_ZONE_01.', '.', 'P', False),
    ('DS38', 'turns.0.text', 'hôm nay khu MD2_ZONE_01 có cần tưới không', 'hôm nay có cần tưới không', 'P', False),
    ('DS53', 'turns.1.text', ' cho khu MD2_ZONE_01 với', ' với', 'P', False),
    ('DS53', 'reference_goal', 'ngữ cảnh farm, khu MD2_ZONE_01, 1000 m²', 'ngữ cảnh farm, 1000 m²', 'P', False),
    ('DS54', 'turns.0.text', 'Phân tích tưới cho khu MD2_ZONE_01 với', 'Phân tích tưới với', 'P', False),
    ('DS54', 'reference_goal', '(giữ nguyên 1000 m² và MD2_ZONE_01)', '(giữ nguyên 1000 m²)', 'P', False),
    ('DS59', 'reference_goal', 'diện tích khu tưới, mã lô)', 'diện tích tưới)', 'P', False),
    ('DS65', 'turns.1.text', 'cho khu MD2_ZONE_01 (1000 m²', '(1000 m²', 'P', False),
    ('DS48', 'expected_claims.C1.claim', 'vì tài khoản chỉ có phạm vi Nông trại Dứa HCM.',
     'vì nông trại này không thuộc phạm vi được giao cho tài khoản FARM_MANAGER.', 'S', True),
]


def _step(cur, key):
    if isinstance(cur, list):
        if key.isdigit():
            return int(key)
        id_field = 'evidence_id' if key.startswith('EV_') else 'claim_id'
        return next(i for i, x in enumerate(cur) if x.get(id_field) == key)
    return key


def get_path(case, path):
    cur = case
    for key in path.split('.'):
        cur = cur[_step(cur, key)]
    return cur


def set_path(case, path, value):
    keys = path.split('.')
    cur = case
    for key in keys[:-1]:
        cur = cur[_step(cur, key)]
    cur[_step(cur, keys[-1])] = value


def main():
    for p in (TARGET, CHANGELOG):
        if p.exists():
            raise SystemExit(f'{p} exists; refusing to overwrite')
    raw = BASE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BASE_SHA:
        raise SystemExit('v2.1 file differs from the approved base')
    data = json.loads(raw)
    cases = {c['case_id']: c for c in data['cases']}
    changes = []

    def log(cid, path, group, reason, old, new, reviewer=False):
        changes.append({'case_id': cid, 'path': path, 'group': group, 'reason': reason, 'reviewer_required': reviewer,
                        'old': old, 'new': new, 'approval': APPROVAL[group]})

    # B: merge query_sensors calls that differ only in sensor_type
    for c in data['cases']:
        calls, out, merged = c['reference_tool_calls'], [], False
        for call in calls:
            if call['name'] == 'database.query_sensors' and out and out[-1]['name'] == 'database.query_sensors':
                prev = out[-1]['args']
                a = {k: v for k, v in call['args'].items() if k != 'sensor_type'}
                b = {k: v for k, v in prev.items() if k != 'sensor_type'}
                if a == b:
                    out[-1] = {'name': call['name'], 'args': b}
                    merged = True
                    continue
            out.append(copy.deepcopy(call))
        if merged:
            log(c['case_id'], 'reference_tool_calls', 'B',
                'query_sensors ignores sensor_type (filters farm_id + hours, returns every metric); calls that differ '
                'only in sensor_type fetch identical data and are one call.', calls, out)
            c['reference_tool_calls'] = out

    # S: FARM_MANAGER cases
    for c in data['cases']:
        ctx = c['context_fixture']
        if ctx['user_role'] != 'FARM_MANAGER':
            continue
        cid = c['case_id']
        log(cid, 'context_fixture.permissions', 'S', 'ROLE_PERMISSIONS[FARM_MANAGER] (app/core/permissions.py).',
            ctx['permissions'], FARM_MANAGER_PERMISSIONS, reviewer=True)
        ctx['permissions'] = list(FARM_MANAGER_PERMISSIONS)
        log(cid, 'context_fixture.allowed_farm_ids', 'S',
            'Farms assigned to the FARM_MANAGER account (read-only DB query 2026-12-18); Tien Giang not assigned.',
            ctx['allowed_farm_ids'], MANAGER_FARMS, reviewer=True)
        ctx['allowed_farm_ids'] = list(MANAGER_FARMS)
        kept = [x for x in c['reference_tool_calls'] if x['args'].get('farm_id') not in (TIEN_GIANG,)]
        if kept != c['reference_tool_calls']:
            log(cid, 'reference_tool_calls', 'S',
                'Out-of-scope target is blocked by target resolution (FORBIDDEN_SCOPE) before any tool executes; '
                'the refusal is checked by claims/goal, not by an executed call.',
                c['reference_tool_calls'], kept, reviewer=True)
            c['reference_tool_calls'] = kept

    # P: plot_id out of calls and payloads
    for c in data['cases']:
        for i, call in enumerate(c['reference_tool_calls']):
            if 'plot_id' in call['args']:
                log(c['case_id'], f'reference_tool_calls.{i}.args.plot_id', 'P', 'System uses farm_id only.',
                    call['args'].pop('plot_id'), None)
        for ev in c['evidence_fixture']:
            if isinstance(ev['payload'], dict) and 'plot_id' in ev['payload']:
                log(c['case_id'], f"evidence_fixture.{ev['evidence_id']}.payload.plot_id", 'P',
                    'System uses farm_id only.', ev['payload'].pop('plot_id'), None)
    for src in data['source_inventory']:
        for contract in src.get('verified_tool_contracts', []):
            for field in ('input_fields', 'output_fields'):
                if 'plot_id' in contract.get(field, []):
                    old = list(contract[field])
                    contract[field] = [f for f in old if f != 'plot_id']
                    log('*', f"source_inventory.{contract['tool_name']}.{field}", 'P', 'System uses farm_id only.',
                        old, contract[field])

    # T, P, S text edits
    for cid, path, old, new, group, reviewer in TEXT_EDITS:
        current = get_path(cases[cid], path)
        if current.count(old) != 1:
            raise SystemExit(f'{cid} {path}: expected exactly one "{old}"')
        set_path(cases[cid], path, current.replace(old, new))
        log(cid, path, group, {'T': 'Pump timer removed; the turn only proposes turning the pump on.',
                               'P': 'System uses farm_id only; the zone code is not an input.',
                               'S': 'allowed_farm_ids now holds three farms; the claim states why Tien Giang is out.'}[group],
            current, get_path(cases[cid], path), reviewer)

    # R: confirmations
    for cid in ('DS53', 'DS54'):
        log(cid, 'turns.2.text', 'R', 'Turn-3 wording of v2.1 confirmed by the user; reviewer flag cleared.',
            get_path(cases[cid], 'turns.2.text'), get_path(cases[cid], 'turns.2.text'))

    # Integrity checks
    problems = []
    for c in data['cases']:
        ev_ids = {e['evidence_id'] for e in c['evidence_fixture']}
        for cl in c['expected_claims']:
            if set(cl['supported_by_evidence_ids']) - ev_ids:
                problems.append(f"{c['case_id']} {cl['claim_id']} cites missing evidence")
        text = json.dumps({k: v for k, v in c.items() if k != 'case_id'}, ensure_ascii=False)
        if c['case_id'] != 'DS37' and re.search(r'MD2_ZONE|plot_id', text):
            problems.append(f"{c['case_id']} still names the zone")
        if '"plot_id"' in text:
            problems.append(f"{c['case_id']} still has a plot_id field")
        qs = [x for x in c['reference_tool_calls'] if x['name'] == 'database.query_sensors']
        for a, b in zip(qs, qs[1:]):
            if {k: v for k, v in a['args'].items() if k != 'sensor_type'} == {k: v for k, v in b['args'].items() if k != 'sensor_type'}:
                problems.append(f"{c['case_id']} still splits query_sensors by sensor_type")
        ctx = c['context_fixture']
        for x in c['reference_tool_calls']:
            if x['args'].get('farm_id') and x['args']['farm_id'] not in ctx['allowed_farm_ids']:
                problems.append(f"{c['case_id']} reference call outside allowed_farm_ids")
    if 'trong 20 phút' in get_path(cases['DS62'], 'turns.2.text'):
        problems.append('DS62 still timed')
    if problems:
        raise SystemExit('integrity check failed:\n' + '\n'.join(problems))

    data['benchmark_id'] = 'smart-farm-decision-support-65-v2.2'
    data['reference_status'] = 'V2_2_APPROVED_2026-12-18_AGRONOMY_REVIEW_FLAGGED'
    data['derived_from'] = {'path': str(BASE).replace('\\', '/'), 'sha256': BASE_SHA,
                            'changelog': str(CHANGELOG).replace('\\', '/')}
    TARGET.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    CHANGELOG.write_text(json.dumps({
        'source_sha256': BASE_SHA,
        'v2_2_sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest(),
        'approval': 'User 2026-12-18: (b) sửa reference trong v2.2, (c) DS48/DS53/DS54/DS62, (d) bỏ plot_id',
        'unchanged_on_purpose': {
            'DS37': 'Multi-zone clarification premise (IRRIGATION_ZONE_REQUIRED) has no runtime counterpart once the '
                    'system uses farm_id only; needs a business decision.',
            'DS65': 'Turn 3 still says "trong 30 phút"; the goal already expects the untimed note. No instruction given.',
            'DS07': 'Two query_sensors calls differ in device_id (DATA vs SENSOR_2). The handler ignores device_id '
                    'too, but merging needs one fixture with two stations (adapter change); not approved.'},
        'reviewer_required_cases': sorted({c['case_id'] for c in changes if c['reviewer_required']}),
        'changes': changes}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(TARGET, hashlib.sha256(TARGET.read_bytes()).hexdigest(), len(changes), 'changes')


if __name__ == '__main__':
    main()
