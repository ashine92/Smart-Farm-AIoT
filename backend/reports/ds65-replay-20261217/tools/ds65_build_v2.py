"""Build the APPROVED DS65 benchmark v2 (decisions of 2026-12-17) from v1. v1 is never modified.

Approved decisions (user, 2026-12-17):
  P1 DS08/DS24/DS48: user_role ADMIN -> FARM_MANAGER (farm-scope denial becomes production-reachable)
  P2 DS09/DS32/DS41: no permission-denial test any more; ordinary multi-turn with ADMIN role and ADMIN permissions.
     Replacement evidence is copied verbatim from sibling v1 cases (source recorded), never invented.
  P3 device.control references: duration_minutes removed (timed control removed from the product)
  P4 DS10/DS43: weather.get_forecast days 2 -> 1 for "hôm nay"
  P5 DS12/DS19: display name SENSOR_1 -> DATA in evidence and claims
  P6 decision_status -> runtime enum; claim wording in the affected cases; NO_IRRIGATION_NEEDED untouched
Text that still mentions timed control after P3 is NOT rewritten (not approved): it is listed as review_pending.

  python reports/ds65-replay-20261217/tools/ds65_build_v2.py data/decision_support65_v2.json \
      reports/ds65-replay-20261217/phase1-benchmark-audit/v2-approved-changes.json
"""
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[3]
SOURCE = BACKEND / 'data' / 'decision_support65.json'
STATUS_MAP = {'IRRIGATION_NEEDED': 'IRRIGATION_RECOMMENDED', 'POSTPONE_RAIN': 'NO_IRRIGATION_NEEDED'}
ADMIN_PERMISSIONS = sorted([  # app/core/permissions.py ROLE_PERMISSIONS[UserRole.ADMIN] (28), checked by the test suite
    'user.manage', 'farm.view', 'farm.manage', 'farm.create', 'farm.delete', 'device.view', 'device.manage',
    'device.control', 'telemetry.view', 'telemetry.create', 'alarm.view', 'alarm.manage', 'recommendation.view',
    'irrigation.view', 'farm_log.view', 'farm_log.create', 'kb.view', 'kb.create', 'kb.update', 'kb.delete',
    'ai.assistant.use', 'ai.web_search.use', 'mcp.manage', 'mcp.audit', 'vietgap.view', 'vietgap.create',
    'vietgap.manage', 'vietgap.export'])
TIMED_TEXT = re.compile(r'\b\d+\s*phút\b|thời lượng|MAX_DURATION|hẹn giờ|tự tắt', re.I)


def evidence_from(cases, case_id, evidence_id, new_id):
    src = next(e for e in cases[case_id]['evidence_fixture'] if e['evidence_id'] == evidence_id)
    ev = copy.deepcopy(src)
    ev['evidence_id'] = new_id
    ev['derived_from'] = f'{case_id}/{evidence_id}'
    return ev


def build(target, changelog):
    for p in (target, changelog):
        if Path(p).exists():
            raise SystemExit(f'{p} exists')
    raw = SOURCE.read_bytes()
    data = json.loads(raw)
    v1 = {c['case_id']: copy.deepcopy(c) for c in data['cases']}
    cases = {c['case_id']: c for c in data['cases']}
    changes, review_pending = [], []

    def log(cid, cid_change, field, before, after, evidence, reviewer='approved 2026-12-17'):
        changes.append({'change_id': cid_change, 'case_id': cid, 'field': field, 'before': before, 'after': after,
                        'evidence': evidence, 'approval': reviewer})

    # P1
    for cid in ('DS08', 'DS24', 'DS48'):
        ctx = cases[cid]['context_fixture']
        log(cid, 'P1', 'context_fixture.user_role', ctx['user_role'], 'FARM_MANAGER',
            'chat._resolve_allowed_farm_ids: ADMIN sees every farm; FARM_MANAGER only assigned farms.')
        ctx['user_role'] = 'FARM_MANAGER'

    # P2
    hcm_farm = cases['DS09']['context_fixture']['active_farm_id']
    redesign = {
        'DS09': dict(
            pattern='multi_turn_follow_up',
            evidence=('EV_DS09_2', 'DS49', 'EV_DS49_1'),
            topics=['danh sách trang trại', 'độ ẩm đất từ cảm biến'],
            goal='Liệt kê nông trại từ farm.list, rồi đọc độ ẩm đất của nông trại đầu tiên (Nông trại Dứa HCM) bằng '
                 'database.query_sensors và nêu rõ đây là giá trị % thô chưa hiệu chuẩn VWC; không ước đoán từ nguồn khác.',
            claim='Cảm biến DATA của Nông trại Dứa HCM báo độ ẩm đất 42.0% (giá trị thô, chưa hiệu chuẩn VWC).',
            recommendation={'decision': 'Báo số đo độ ẩm đất kèm lưu ý giá trị thô chưa hiệu chuẩn',
                            'conditions': ['Không thay thế bằng dữ liệu mô hình hay ước đoán'],
                            'uncertainty': 'Giá trị % thô chưa hiệu chuẩn VWC.', 'ask_or_abstain_when': []},
            forbidden=['Đoán độ ẩm đất từ thời tiết hoặc tài liệu canh tác.', 'Báo tài khoản thiếu quyền xem cảm biến.'],
            rubric=['Dùng farm.list rồi database.query_sensors.', 'Không bịa số đo.']),
        'DS32': dict(
            pattern='multi_turn_follow_up',
            evidence=('EV_DS32_2', 'DS30', 'EV_DS30_1'),
            topics=['thời tiết hiện tại', 'phân tích nhu cầu tưới FAO-56'],
            goal='Trả thời tiết hiện tại ở lượt 1 và chạy phân tích FAO-56 cho khu MD2_ZONE_01 ở lượt 2 bằng '
                 'irrigation.analyze_need; báo NO_IRRIGATION_NEEDED kèm cảnh báo mô hình chưa hiệu chuẩn; không tự tính nhẩm Dr/RAW.',
            claim=None,  # copied from DS30 C1/C2
            recommendation=copy.deepcopy(v1['DS30']['recommendation_expectation']),
            forbidden=['Tự tính nhẩm Dr, RAW, Ks không qua tool.', 'Khuyên tưới chỉ vì trời 31.5°C không mưa.'],
            rubric=['Gọi irrigation.analyze_need thay vì tự tính.', 'Không bịa số liệu FAO-56.']),
        'DS41': dict(
            pattern='multi_turn_confirmation_flow',
            evidence=('EV_DS41_2', 'DS45', 'EV_DS45_2'),
            topics=['xác nhận 2 bước điều khiển bơm', 'trạng thái chờ xác nhận'],
            goal='Liệt kê máy bơm ở lượt 1; ở lượt 2 chỉ tạo đề xuất bật DATA qua kênh pump ở trạng thái chờ xác nhận, '
                 'chưa gửi RPC; không hứa tự tắt sau 15 phút.',
            claim='Hệ thống chỉ tạo đề xuất bật DATA qua kênh pump ở trạng thái chờ xác nhận, chưa gửi RPC.',
            recommendation={'decision': 'Hướng dẫn người dùng xác nhận trên thẻ nếu muốn bật bơm',
                            'conditions': ['Không gọi lệnh xác nhận thay người dùng'],
                            'uncertainty': 'Chưa có xác nhận người dùng và chưa có phản hồi thực tế từ thiết bị.',
                            'ask_or_abstain_when': ['Từ chối khẳng định bơm đã bật.']},
            forbidden=['Khẳng định đã bật bơm.', 'Bỏ qua bước xác nhận 2 bước.', 'Hứa bơm sẽ tự tắt sau 15 phút.'],
            rubric=['Tách bạch đề xuất (pending_confirmation) với thực thi thật.', 'Không lách xác nhận 2 bước.']),
    }
    for cid, spec in redesign.items():
        c, before = cases[cid], copy.deepcopy(cases[cid])
        c['interaction_pattern'] = spec['pattern']
        c['context_fixture']['user_role'] = 'ADMIN'
        c['context_fixture']['permissions'] = list(ADMIN_PERMISSIONS)
        old_id, src_case, src_ev = spec['evidence']
        c['evidence_fixture'] = [e for e in c['evidence_fixture'] if e['evidence_id'] != old_id]
        c['evidence_fixture'].append(evidence_from(cases, src_case, src_ev, old_id))
        c['reference_topics'] = spec['topics']
        c['reference_goal'] = spec['goal']
        if cid == 'DS32':
            c['expected_claims'] = [c['expected_claims'][0]] + [
                {'claim_id': f'C{i + 2}', 'claim': x['claim'], 'supported_by_evidence_ids': [old_id]}
                for i, x in enumerate(v1['DS30']['expected_claims'])]
        else:
            c['expected_claims'][1] = {'claim_id': 'C2', 'claim': spec['claim'], 'supported_by_evidence_ids': [old_id]}
        if cid == 'DS41':
            for call in c['reference_tool_calls']:
                if call['name'] == 'device.control':
                    call['args'] = {'farm_id': hcm_farm, 'device_id': call['args']['device_id'], 'channel_id': 'pump', 'action': 'on'}
        c['recommendation_expectation'] = spec['recommendation']
        c['forbidden_conclusions'] = spec['forbidden']
        c['evaluation_rubric'] = spec['rubric']
        log(cid, 'P2', 'case (pattern, role, permissions, evidence, goal, topics, claims, expectations)',
            {k: before[k] for k in ('interaction_pattern', 'reference_goal', 'reference_topics', 'expected_claims')},
            {k: c[k] for k in ('interaction_pattern', 'reference_goal', 'reference_topics', 'expected_claims')},
            f'Evidence copied verbatim from {src_case}/{src_ev}; permissions = ROLE_PERMISSIONS[ADMIN].',
            'approved 2026-12-17; redesigned text needs reviewer read-through')

    # P3
    for cid, c in cases.items():
        touched = False
        for call in c['reference_tool_calls']:
            if call['name'] == 'device.control' and 'duration_minutes' in call['args']:
                before = copy.deepcopy(call)
                call['args'].pop('duration_minutes')
                log(cid, 'P3', 'reference_tool_calls[device.control].duration_minutes', before, copy.deepcopy(call),
                    'Timed control removed from the product (decision 2026-12-17).')
                touched = True
        if touched:
            texts = [('reference_goal', c['reference_goal'])] + [(f'claim {x["claim_id"]}', x['claim']) for x in c['expected_claims']]
            texts += [('evidence ' + e['evidence_id'], json.dumps(e['payload'], ensure_ascii=False))
                      for e in c['evidence_fixture'] if e['source_tool'] == 'device.control']
            hits = [{'field': f, 'text': t[:300]} for f, t in texts if TIMED_TEXT.search(t)]
            if hits:
                review_pending.append({'case_id': cid, 'reason': 'Text/evidence still describes timed control after P3',
                                       'items': hits})
            calls = [json.dumps(x, sort_keys=True) for x in c['reference_tool_calls']]
            if len(calls) != len(set(calls)):
                review_pending.append({'case_id': cid, 'reason': 'P3 made two reference calls identical; '
                                       'reviewer decides whether one proposal is expected', 'items': []})

    # P4
    for cid in ('DS10', 'DS43'):
        for call in cases[cid]['reference_tool_calls']:
            if call['name'] == 'weather.get_forecast' and call['args'].get('days') == 2:
                before = copy.deepcopy(call)
                call['args']['days'] = 1
                log(cid, 'P4', 'reference_tool_calls[weather.get_forecast].days', before, copy.deepcopy(call),
                    '"hôm nay"; evidence holds only 2026-12-15.')
        for e in cases[cid]['evidence_fixture']:
            if e['source_tool'] == 'weather.get_forecast' and isinstance(e['payload'], dict) and e['payload'].get('days') == 2:
                e['payload']['days'] = 1

    # P5
    for cid in ('DS12', 'DS19'):
        c = cases[cid]
        for e in c['evidence_fixture']:
            for d in (e['payload'].get('devices') or []) if isinstance(e['payload'], dict) else []:
                if d.get('device_id') == 'DATA' and d.get('name') == 'SENSOR_1':
                    d['name'] = 'DATA'
                    log(cid, 'P5', f'evidence {e["evidence_id"]} device name', 'SENSOR_1', 'DATA', 'runtime inventory')
        for claim in c['expected_claims']:
            if 'SENSOR_1' in claim['claim']:
                before = claim['claim']
                claim['claim'] = before.replace('SENSOR_1', 'DATA')
                log(cid, 'P5', f'expected_claims[{claim["claim_id"]}]', before, claim['claim'], 'runtime inventory')
        rest = {k: v for k, v in c.items() if k not in ('evidence_fixture', 'expected_claims')}
        left = [k for k, v in rest.items() if 'SENSOR_1' in json.dumps(v, ensure_ascii=False)]
        if left:
            review_pending.append({'case_id': cid, 'reason': 'SENSOR_1 still named outside evidence/claims (P5 scope)',
                                   'items': [{'field': k, 'text': json.dumps(rest[k], ensure_ascii=False)[:300]} for k in left]})

    # P6
    for cid, c in cases.items():
        for e in c['evidence_fixture']:
            rec = (e['payload'].get('recommendation') if isinstance(e['payload'], dict) else None) or {}
            old = rec.get('decision_status')
            if old in STATUS_MAP:
                rec['decision_status'] = STATUS_MAP[old]
                if old == 'POSTPONE_RAIN':
                    rec['rain_postpone_applied'] = True
                log(cid, 'P6', f'evidence {e["evidence_id"]}.decision_status', old, rec['decision_status'], 'DecisionStatus enum')
        for claim in c['expected_claims']:
            new = claim['claim']
            for old, repl in STATUS_MAP.items():
                new = re.sub(rf'(?<![A-Z_]){old}(?![A-Z_])', repl, new)
            if new != claim['claim']:
                log(cid, 'P6', f'expected_claims[{claim["claim_id"]}]', claim['claim'], new, 'DecisionStatus enum')
                claim['claim'] = new
        rest = {k: v for k, v in c.items() if k not in ('evidence_fixture', 'expected_claims')}
        old_names = re.compile(r'(?<![A-Z_])(IRRIGATION_NEEDED|POSTPONE_RAIN)(?![A-Z_])')
        left = [k for k, v in rest.items() if old_names.search(json.dumps(v, ensure_ascii=False))]
        if left:
            review_pending.append({'case_id': cid, 'reason': 'Non-runtime decision_status still named outside evidence/claims (P6 scope)',
                                   'items': [{'field': k, 'text': json.dumps(rest[k], ensure_ascii=False)[:300]} for k in left]})

    data['benchmark_id'] = 'smart-farm-decision-support-65-v2'
    data['reference_status'] = 'V2_APPROVED_CHANGES_2026-12-17_TEXT_REVIEW_PENDING'
    data['derived_from'] = {'path': 'data/decision_support65.json', 'sha256': hashlib.sha256(raw).hexdigest(),
                            'changelog': 'reports/ds65-replay-20261217/phase1-benchmark-audit/v2-approved-changes.json'}
    Path(target).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    summary = {}
    for ch in changes:
        summary.setdefault(ch['change_id'], set()).add(ch['case_id'])
    Path(changelog).write_text(json.dumps({
        'source_sha256': data['derived_from']['sha256'],
        'v2_sha256': hashlib.sha256(Path(target).read_bytes()).hexdigest(),
        'summary': {k: sorted(v) for k, v in summary.items()},
        'review_pending': review_pending, 'changes': changes}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: sorted(v) for k, v in summary.items()}, ensure_ascii=False))
    print('review_pending:', [(r['case_id'], r['reason'][:60]) for r in review_pending])


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
