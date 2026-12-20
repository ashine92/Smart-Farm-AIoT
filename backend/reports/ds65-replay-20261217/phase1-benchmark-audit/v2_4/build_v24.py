"""Build DS65 v2.4 from v2.3: approved group-1 review decisions (2026-12-19). Never overwrites."""
import copy, hashlib, json
from pathlib import Path
SRC, DST = Path('data/decision_support65_v2_3.json'), Path('data/decision_support65_v2_4.json')
LOG = Path('reports/ds65-replay-20261217/phase1-benchmark-audit/v2.4-approved-changes.json')
assert not DST.exists() and not LOG.exists(), 'refusing to overwrite'
base_sha = hashlib.sha256(SRC.read_bytes()).hexdigest()
data = json.loads(SRC.read_text(encoding='utf-8'))
old = copy.deepcopy(data)
cases = {c['case_id']: c for c in data['cases']}
REVIEWER = 'Chủ dự án — duyệt nhóm 1 (B1, B3, E3, E4, R-1), 2026-12-19'
changes = []

def change(cid, idx, key, reason, group, reviewer_required):
    call = cases[cid]['reference_tool_calls'][idx]
    before = copy.deepcopy(call['args'])
    call['args'].pop(key)
    changes.append({'case_id': cid, 'field': f'reference_tool_calls[{idx}].args', 'old': before, 'new': copy.deepcopy(call['args']),
                    'group': group, 'approval': 'Nhóm 1, 2026-12-19', 'reviewer': REVIEWER,
                    'reviewer_required': reviewer_required, 'reason': reason})

B1 = ('B1: nông trại Dứa HCM có hai trạm cảm biến (DATA, SENSOR_2). Không lượt nào của case nêu tên trạm, nên trạm '
      'chưa xác định duy nhất; agent không được đoán và gọi query_sensors không có device_id (handler trả mọi trạm, fixture '
      'vẫn phục vụ dữ liệu DATA). Các case mà người dùng nêu trạm giữ nguyên device_id.')
for cid in ('DS22', 'DS36'):
    idx = next(i for i, r in enumerate(cases[cid]['reference_tool_calls']) if r['name'] == 'database.query_sensors')
    assert cases[cid]['reference_tool_calls'][idx]['args'].get('device_id') == 'DATA'
    change(cid, idx, 'device_id', B1, 'B1', False)
idx = next(i for i, r in enumerate(cases['DS43']['reference_tool_calls']) if r['name'] == 'device.control')
change('DS43', idx, 'forecast_rain_mm',
       'B3: forecast_rain_mm là tham số backend sở hữu (MODEL_HIDDEN_ARGS trong qwen_loop: model không thấy và không được gửi; '
       'khóa mưa do backend tính từ dự báo). Đã xác minh điểm so sánh: oracle không bỏ khóa này nên TCF1/TCA của DS43 luôn lệch '
       '(missing chỉ khác extra ở forecast_rain_mm). channel_id ở DS40/41/45 được oracle điền mặc định hai phía nên không đổi.',
       'B3', False)

data['benchmark_id'] = 'smart-farm-decision-support-65-v2.4'
data['reference_status'] = 'V2_4_APPROVED_2026-12-19_GROUP1_REVIEW_FLAGGED'
data['derived_from'] = {'benchmark': old['benchmark_id'], 'sha256': base_sha, 'changelog': str(LOG).replace('\\', '/')}
DST.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
new_sha = hashlib.sha256(DST.read_bytes()).hexdigest()
notes = [
    {'item': 'E3', 'decision': 'Reviewer nghiệp vụ chốt; chưa đổi reference. Chuỗi thay thế và lý do nằm trong báo cáo 13.', 'cases': ['DS40', 'DS46']},
    {'item': 'E4', 'decision': 'Không đổi: reference DS07 và DS54 đã nhất quán với 4 điều kiện A2.2 (xét từng lượt trong báo cáo 13).', 'cases': ['DS07', 'DS54']},
    {'item': 'R-1', 'decision': 'Không đổi dataset. Replay tắt web search (capture --web-search off, mặc định; ghi vào manifest.replay_policy và fingerprint). Không reference nào có web.search.', 'cases': []},
]
LOG.write_text(json.dumps({'target': str(DST).replace('\\', '/'), 'sha256': new_sha, 'base': base_sha, 'reviewer': REVIEWER,
                           'changes': changes, 'no_change_decisions': notes}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
# Only the logged fields differ.
diff = [c['case_id'] for c, o in zip(data['cases'], old['cases']) if c != o]
assert sorted(set(diff)) == sorted({x['case_id'] for x in changes}), diff
print('v2.4', new_sha, 'changes', len(changes), diff)
