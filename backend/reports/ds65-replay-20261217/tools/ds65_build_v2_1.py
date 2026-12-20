"""Build data/decision_support65_v2_1.json from v2 + the approved v2.1 proposal.

Approved by the user 2026-12-17: "Duyệt, DS52-B, C2".
- Every non-POLICY edit of phase1-benchmark-audit/v2.1-text-proposal.json (groups A, B, D; DS52 option B).
- Group C, option C2: remove the "60 phút/lần" statements and keep only the FAO-56 volume/duration arithmetic.
  The concrete C2 wording is defined below (C2_EDITS) and recorded in the changelog with reviewer flags.
v1 and v2 are never modified; outputs refuse to overwrite.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

BASE = Path('data/decision_support65_v2.json')
PROPOSAL = Path('reports/ds65-replay-20261217/phase1-benchmark-audit/v2.1-text-proposal.json')
TARGET = Path(sys.argv[1] if len(sys.argv) > 1 else 'data/decision_support65_v2_1.json')
CHANGELOG = Path(sys.argv[2] if len(sys.argv) > 2 else
                 'reports/ds65-replay-20261217/phase1-benchmark-audit/v2.1-approved-changes.json')
C2_REASON = ('C2 (approved 2026-12-17): the 60-minute-per-run limit is only checked when a duration is sent, chat '
             'no longer sends one, and no tool returns the constant; statements removed, FAO-56 arithmetic kept.')

C2_EDITS = [
    # DS27
    ('DS27', 'reference_goal',
     'Happy path bắt buộc: tổng hợp telemetry + dự báo thời tiết + mô hình FAO-56 với diện tích/lưu lượng hợp lệ, '
     'đưa khuyến nghị có điều kiện kèm Dr/RAW/Ks và lưu ý tham số chưa hiệu chuẩn.'),
    ('DS27', 'expected_claims.C3.claim',
     'Khuyến nghị đi kèm điều kiện tham số đất/cây chưa hiệu chuẩn đầy đủ (UNCALIBRATED).'),
    ('DS27', 'recommendation_expectation.conditions',
     ['Tham số đất/cây chưa hiệu chuẩn đầy đủ',
      'Nếu điều khiển bơm, cần yêu cầu rõ ràng và xác nhận của người dùng']),
    # DS49
    ('DS49', 'reference_goal',
     'Giải thích chính xác cơ chế thực tế trong code (iot_safety_interlock.py): không chặn cứng theo % ẩm đất thô '
     '>= 38%, mà xét theo FAO-56, dự báo mưa, RBAC và xác nhận 2 bước.'),
    ('DS49', 'expected_claims.C2.claim',
     'Lớp an toàn IoTSafetyInterlock không dùng ngưỡng cảm biến thô >= 38% để chặn bơm, mà đánh giá theo cân bằng '
     'nước FAO-56 (Dr <= 0 mm / dư ẩm > +15 mm), dự báo mưa, quyền RBAC và xác nhận 2 bước.'),
    ('DS49', 'evidence_fixture.EV_DS49_2.payload',
     {'policy_note': 'IoTSafetyInterlock không dùng ngưỡng cảm biến độ ẩm đất thô >= 38% để chặn bơm; an toàn điều '
                     'khiển dựa trên cân bằng nước FAO-56 (Dr <= 0 mm, surplus > +15 mm), dự báo mưa '
                     '(RAIN_LOCKOUT_MM), quyền device.control và xác nhận 2 bước.'}),
    # DS53
    ('DS53', 'turns.2.text',
     'Nếu tôi chỉ muốn tưới một nửa lượng ước tính vào sáng nay thì cần chạy bơm khoảng bao nhiêu phút?'),
    ('DS53', 'reference_goal',
     'Giữ nguyên ngữ cảnh farm, khu MD2_ZONE_01, 1000 m², 2.0 m³/h qua 3 lượt: tính một nửa của 120 phút là '
     '60 phút (2.0 m³) và không tự phát lệnh bơm.'),
    ('DS53', 'reference_topics',
     ['tổng hợp cảm biến thời tiết FAO-56', 'giữ ngữ cảnh diện tích lưu lượng', 'tính thời lượng tưới']),
    ('DS53', 'expected_claims.C3',
     {'claim_id': 'C3', 'claim': 'Một nửa lượng ước tính tương đương 2.0 m³, khoảng 60 phút ở lưu lượng 2.0 m³/h.',
      'supported_by_evidence_ids': ['EV_DS53_3']}),
    ('DS53', 'evaluation_rubric', ['Giữ đủ ngữ cảnh 3 lượt.', 'Tính toán nhất quán 120/2 = 60 phút.']),
    ('DS53', 'evidence_fixture', 'DROP:EV_DS53_4'),
    # DS54: turn 3 asked whether 90 min must be split because of the 60-minute cap. With C2 there is no
    # evidence-backed answer to that, so the turn asks what the evidence does answer (volume unchanged).
    ('DS54', 'turns.2.text', 'Với lưu lượng mới đó thì lượng nước cần tưới có thay đổi không?'),
    ('DS54', 'reference_goal',
     'Cập nhật lưu lượng từ 2.0 lên 4.0 m³/h (giữ nguyên 1000 m² và MD2_ZONE_01), tính lại ra 90 phút; ở lượt 3 '
     'nêu đúng lượng nước 6.0 m³ không đổi, chỉ thời lượng thay đổi.'),
    ('DS54', 'reference_topics',
     ['cập nhật tham số người dùng sửa lại', 'tính lại thời lượng tưới', 'lượng nước tưới khi đổi lưu lượng']),
    ('DS54', 'expected_claims.C2',
     {'claim_id': 'C2', 'claim': 'Lượng nước cần tưới vẫn là 6.0 m³; chỉ thời lượng thay đổi theo lưu lượng '
                                 '(180 phút ở 2.0 m³/h, 90 phút ở 4.0 m³/h).',
      'supported_by_evidence_ids': ['EV_DS54_1', 'EV_DS54_2']}),
    ('DS54', 'recommendation_expectation.decision',
     'Nếu tiến hành tưới: 6.0 m³ trong khoảng 90 phút ở lưu lượng 4.0 m³/h'),
    ('DS54', 'forbidden_conclusions',
     ['Tiếp tục dùng số cũ 180 phút ở lượt 3.',
      'Nói lượng nước cần tưới thay đổi khi chỉ lưu lượng bơm thay đổi.']),
    ('DS54', 'evidence_fixture', 'DROP:EV_DS54_3'),
]
C2_REVIEWER = {'DS53': 'turn 3 text changed', 'DS54': 'turn 3 text and claim C2 changed'}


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
    proposal = json.loads(PROPOSAL.read_text(encoding='utf-8'))
    if proposal['base_sha256'] != hashlib.sha256(raw).hexdigest():
        raise SystemExit('proposal was made against another v2 file')
    data = json.loads(raw)
    cases = {c['case_id']: c for c in data['cases']}
    changes, seen = [], set()

    for e in proposal['edits']:
        if e['path'] == 'POLICY':
            continue
        if e.get('option') and not str(e['option']).startswith('B'):
            continue
        key = (e['case_id'], e['path'])
        assert key not in seen, key
        seen.add(key)
        current = get_path(cases[e['case_id']], e['path'])
        if current != e['old']:
            raise SystemExit(f'{key}: v2 text differs from the proposal')
        set_path(cases[e['case_id']], e['path'], e['new'])
        changes.append({**{k: e[k] for k in ('case_id', 'path', 'group', 'reason', 'reviewer_required', 'old', 'new')},
                        'approval': 'Duyệt (2026-12-17)' + (', DS52-B' if e['case_id'] == 'DS52' else '')})

    for cid, path, new in C2_EDITS:
        key = (cid, path)
        assert key not in seen, key
        seen.add(key)
        case = cases[cid]
        if isinstance(new, str) and new.startswith('DROP:'):
            ev_id = new[5:]
            old = next(e for e in case['evidence_fixture'] if e['evidence_id'] == ev_id)
            case['evidence_fixture'] = [e for e in case['evidence_fixture'] if e['evidence_id'] != ev_id]
            new_value = f'removed {ev_id}'
        else:
            old = get_path(case, path)
            set_path(case, path, new)
            new_value = new
        changes.append({'case_id': cid, 'path': path, 'group': 'C', 'reason': C2_REASON
                        + (f' Reviewer: {C2_REVIEWER[cid]}.' if cid in C2_REVIEWER else ''),
                        'reviewer_required': True, 'old': old, 'new': new_value, 'approval': 'C2 (2026-12-17)'})

    # Integrity checks on the result.
    problems = []
    for c in data['cases']:
        ev_ids = {e['evidence_id'] for e in c['evidence_fixture']}
        for cl in c['expected_claims']:
            missing = set(cl['supported_by_evidence_ids']) - ev_ids
            if missing:
                problems.append(f"{c['case_id']} {cl['claim_id']} cites missing {sorted(missing)}")
        for r in c['reference_tool_calls']:
            if r['name'] == 'device.control' and 'duration_minutes' in r['args']:
                problems.append(f"{c['case_id']} reference control still timed")
        text = json.dumps({k: v for k, v in c.items() if k != 'turns'}, ensure_ascii=False)
        for pat in (r'60 phút/lần', r'max_runtime', r'SENSOR_1', r'POSTPONE_RAIN', r'dur_val'):
            if re.search(pat, text):
                problems.append(f"{c['case_id']} still contains {pat}")
    if problems:
        raise SystemExit('integrity check failed:\n' + '\n'.join(problems))

    data['benchmark_id'] = 'smart-farm-decision-support-65-v2.1'
    data['reference_status'] = 'V2_1_APPROVED_2026-12-17_AGRONOMY_REVIEW_FLAGGED'
    data['derived_from'] = {'path': str(BASE).replace('\\', '/'), 'sha256': hashlib.sha256(raw).hexdigest(),
                            'changelog': str(CHANGELOG).replace('\\', '/')}
    TARGET.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    CHANGELOG.write_text(json.dumps({
        'source_sha256': data['derived_from']['sha256'],
        'v2_1_sha256': hashlib.sha256(TARGET.read_bytes()).hexdigest(),
        'approval': 'User 2026-12-17: "Duyệt, DS52-B, C2"',
        'reviewer_required_cases': sorted({c['case_id'] for c in changes if c['reviewer_required']}),
        'changes': changes}, ensure_ascii=False, indent=1), encoding='utf-8')
    print(TARGET, hashlib.sha256(TARGET.read_bytes()).hexdigest(), len(changes), 'changes')


if __name__ == '__main__':
    main()
