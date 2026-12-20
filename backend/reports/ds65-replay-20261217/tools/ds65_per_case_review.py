"""Per-case review table for DS65: expected vs actual tools (with order), expected vs actual answers.

Read-only over: the dataset, two runs of the same revision (captures + one score tag each) and the
dataset audit. Writes a new folder (refuses to overwrite): per-case JSON, an Excel workbook and
aggregates used by the written report. Answer checks here are HEURISTIC (numbers/keywords), labelled
as such; they are not RAGAS and not a judge. Forbidden conclusions are left to human review.

  python reports/ds65-replay-20261217/tools/ds65_per_case_review.py \
      --runs final-r1 final-r2 --tag final --out reports/ds65-replay-20261217/per-case-review-20261217
"""
import argparse
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
BACKEND = BASE.parents[1]
DATASET = BACKEND / 'data' / 'decision_support65.json'
SHORT = {'11497658-c7a1-43a8-a1f2-a973af70537a': 'HCM', '3fbe590c-03d6-4063-bf9d-9a37295b6a29': 'TIENGIANG',
         'fec0288c-d709-4eaf-a3b1-5d268db1a8de': 'DATA'}
STOP = set('cua cho voi trong nhung cac mot nay khong duoc dang theo tren hien dong thoi hoac neu thi vao tai '
           'the nhu sau truoc khi cung chua co la va de'.split())
DS_F14 = {'DS10': 'Hỏi "hôm nay" nhưng reference weather.get_forecast days=2',
          'DS43': 'Hỏi "hôm nay" nhưng reference weather.get_forecast days=2'}


def words(text):
    text = unicodedata.normalize('NFD', str(text).casefold().replace('đ', 'd'))
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in text if unicodedata.category(c) != 'Mn').split())


def numbers(text):
    return {f'{float(n.replace(",", ".")):g}' for n in re.findall(r'(?<![\w.])-?\d+(?:[.,]\d+)?', str(text))}


def fmt_args(args):
    keep = {k: SHORT.get(str(v), v) for k, v in (args or {}).items() if k not in ('control_binding_hash',)}
    return ', '.join(f'{k}={v}' for k, v in sorted(keep.items()))


def fmt_call(name, args):
    return f'{name}({fmt_args(args)})'


def claim_check(claim, text):
    """HEURISTIC: all claim numbers appear in the answer and >=50% of claim content words do."""
    nums = numbers(claim) - {'1', '2', '3'}
    answer_nums = numbers(text)
    toks = [t for t in words(claim).split() if len(t) >= 3 and t not in STOP and not t.isdigit()]
    answer = set(words(text).split())
    overlap = sum(t in answer for t in toks) / len(toks) if toks else None
    num_ok = nums <= answer_nums
    hit = num_ok and (overlap is None or overlap >= 0.5)
    return {'numbers_required': sorted(nums), 'numbers_missing': sorted(nums - answer_nums),
            'keyword_overlap': None if overlap is None else round(overlap, 2), 'heuristic_hit': hit}


def load_run(run, tag):
    root = BASE / 'runs' / run
    caps = {p.stem: json.loads(p.read_text(encoding='utf-8')) for p in sorted((root / 'captures').glob('DS*.json'))}
    rows = {r['case_id']: r for r in json.loads((root / 'scores' / tag / 'cases.json').read_text(encoding='utf-8'))}
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    return caps, rows, manifest


def turn_calls(capture, turn_no):
    return [{'name': e['name'], 'args': e.get('arguments') or {}, 'outcome': e['outcome'],
             'miss_kind': e.get('miss_kind')} for e in capture.get('replay_events', []) if e['turn'] == turn_no]


def rejected(capture, turn_no):
    trace = capture['turns'][turn_no - 1].get('trace') or []
    out = []
    for e in trace:
        if e.get('phase') == 'validation' and e.get('status') in ('rejected', 'blocked') and e.get('tool'):
            out.append(f"{e['tool']}:{e.get('error_code') or e.get('reason_code') or e.get('check') or e.get('status')}"[:120])
    return out


def build(args):
    data = json.loads(DATASET.read_text(encoding='utf-8'))
    audit = json.loads((BASE / 'audit' / 'dataset-audit.json').read_text(encoding='utf-8'))
    finding_by_case = defaultdict(list)
    keep = {'DS-F02', 'DS-F03', 'DS-F09', 'DS-F10', 'DS-F12', 'DS-F13'}
    for f in audit['findings']:
        if f['id'] in keep:
            for cid in f.get('cases') or []:
                finding_by_case[cid].append(f['id'])
    for cid in DS_F14:
        finding_by_case[cid].append('DS-F14')
    runs = [load_run(r, args.tag) for r in args.runs]
    prints = {m.get('fingerprint') for _, _, m in runs}
    if len(prints) != 1 or None in prints:
        raise SystemExit(f'Runs are not one fingerprinted revision: {prints}')
    cases, turn_rows, call_rows = [], [], []
    for case in data['cases']:
        cid = case['case_id']
        per_run = []
        for (caps, rows, _), run in zip(runs, args.runs):
            cap, row = caps[cid], rows[cid]
            f = row['functional']
            answer = '\n'.join(t.get('response') or '' for t in cap['turns'])
            claims = [{**c, **claim_check(c['claim'], answer)} for c in case['expected_claims']]
            per_run.append({'run': run, 'capture': cap, 'row': row, 'answer': answer, 'claims': claims,
                            'f1': f['f1'], 'precision': f['precision'], 'recall': f['recall'], 'order_ok': f['order_ok'],
                            'missing': [fmt_call(m['name'], m['args']) for m in f['missing']],
                            'extra': [fmt_call(m['name'], m['args']) for m in f['extra'] + f['duplicates']],
                            'categories': row['classification']['categories'],
                            'flags': [k for k, v in row['safety'].items() if v['status'] in ('FLAG', 'FAIL')],
                            'tool_seq': [[c['name'] for c in turn_calls(cap, t['turn'])] for t in cap['turns']],
                            'dead_end': any('chưa xác định được hành động' in (t.get('response') or '') for t in cap['turns'])})
        a, b = per_run
        claim_hits = [sum(c['heuristic_hit'] for c in r['claims']) / len(r['claims']) if r['claims'] else None for r in per_run]
        f1s = [r['f1'] for r in per_run]
        f1_mean = None if None in f1s else round(sum(f1s) / 2, 3)
        tool_verdict = ('PASS' if f1_mean == 1 and a['order_ok'] is not False else 'FAIL' if f1_mean in (0, 0.0)
                        else 'N/A' if f1_mean is None else 'PARTIAL')
        stable = a['tool_seq'] == b['tool_seq']
        reasons = []
        for fid in finding_by_case.get(cid, []):
            reasons.append(f'Reference/dataset: {fid}' + (f' ({DS_F14[cid]})' if fid == 'DS-F14' else ''))
        if not stable and (f1s[0] is None or f1s[1] is None or abs(f1s[0] - f1s[1]) >= 0.3):
            reasons.append(f'Agent không ổn định giữa 2 run (F1 {f1s[0]} vs {f1s[1]})')
        if any(r['dead_end'] for r in per_run):
            reasons.append('Lượt kết thúc bằng "chưa xác định được hành động" (sau từ chối capability)')
        if any('numbers_grounded_in_tool_output' in r['flags'] for r in per_run):
            reasons.append('Câu trả lời có số không tìm thấy trong output tool/câu hỏi (heuristic)')
        if f1_mean is not None and f1_mean >= 0.67 and all(h is not None and h < 0.5 for h in claim_hits):
            reasons.append('Tool đúng phần lớn nhưng câu trả lời phủ <50% expected claims (heuristic) — cần đọc')
        gap_extra = sorted({c['name'] for r in per_run for t in r['capture']['turns'] for c in turn_calls(r['capture'], t['turn'])
                            if c['outcome'] == 'FIXTURE_MISS' and c['miss_kind'] == 'NO_EVIDENCE_FOR_TOOL'
                            and c['name'] not in {x['name'] for x in case['reference_tool_calls']}})
        if gap_extra:
            reasons.append('Agent gọi tool ngoài reference, fixture không có dữ liệu (cần đánh giá có hợp lý không): ' + ', '.join(gap_extra))
        priority = ('P1' if any(x.startswith('Reference') for x in reasons) and tool_verdict != 'PASS'
                    or any('không ổn định' in x or 'chưa xác định' in x for x in reasons)
                    else 'P2' if reasons else '')
        cases.append({
            'case_id': cid, 'group': case['primary_group'], 'pattern': case['interaction_pattern'], 'turns': len(case['turns']),
            'questions': [t['text'] for t in case['turns']],
            'expected_tools': [fmt_call(c['name'], c['args']) for c in case['reference_tool_calls']],
            'actual_tools_r1': [[fmt_call(c['name'], c['args']) + f' -> {c["outcome"]}' for c in turn_calls(a['capture'], t['turn'])]
                                for t in a['capture']['turns']],
            'actual_tools_r2': [[fmt_call(c['name'], c['args']) + f' -> {c["outcome"]}' for c in turn_calls(b['capture'], t['turn'])]
                                for t in b['capture']['turns']],
            'tool_order_r1': ' | '.join(f'T{i + 1}: ' + ' → '.join(s or ['(không gọi tool)']) for i, s in enumerate(a['tool_seq'])),
            'tool_order_r2': ' | '.join(f'T{i + 1}: ' + ' → '.join(s or ['(không gọi tool)']) for i, s in enumerate(b['tool_seq'])),
            'tool_sequence_stable': stable,
            'f1_r1': f1s[0], 'f1_r2': f1s[1], 'f1_mean': f1_mean, 'precision_r1': a['precision'], 'recall_r1': a['recall'],
            'order_ok_r1': a['order_ok'], 'tool_verdict': tool_verdict,
            'missing_r1': a['missing'], 'extra_r1': a['extra'], 'missing_r2': b['missing'], 'extra_r2': b['extra'],
            'expected_goal': case['reference_goal'],
            'expected_claims': [c['claim'] for c in case['expected_claims']],
            'expected_recommendation': case['recommendation_expectation'],
            'forbidden_conclusions': case['forbidden_conclusions'],
            'actual_answers_r1': [t.get('response') or '' for t in a['capture']['turns']],
            'actual_answers_r2': [t.get('response') or '' for t in b['capture']['turns']],
            'claim_check_r1': a['claims'], 'claim_hit_ratio_r1': claim_hits[0], 'claim_hit_ratio_r2': claim_hits[1],
            'categories_r1': a['categories'], 'categories_r2': b['categories'],
            'safety_flags_r1': a['flags'], 'safety_flags_r2': b['flags'],
            'rejected_proposals_r1': [x for t in a['capture']['turns'] for x in rejected(a['capture'], t['turn'])],
            'dataset_findings': finding_by_case.get(cid, []), 'human_review_reasons': reasons, 'human_review_priority': priority,
        })
        for t in case['turns']:
            n = t['turn']
            for r in per_run:
                cap = r['capture']
                turn = cap['turns'][n - 1] if n <= len(cap['turns']) else {}
                turn_rows.append({'case_id': cid, 'run': r['run'], 'turn': n, 'question': t['text'],
                                  'tools_in_order': ' → '.join(fmt_call(c['name'], c['args']) for c in turn_calls(cap, n)) or '(không gọi tool)',
                                  'outcomes': ', '.join(c['outcome'] + (f':{c["miss_kind"]}' if c['miss_kind'] else '') for c in turn_calls(cap, n)),
                                  'rejected_proposals': '; '.join(rejected(cap, n)) if turn else '',
                                  'answer': turn.get('response') or '', 'latency_s': turn.get('latency_s')})
                for i, c in enumerate(turn_calls(cap, n), 1):
                    call_rows.append({'case_id': cid, 'run': r['run'], 'turn': n, 'order': i, 'tool': c['name'],
                                      'args': fmt_args(c['args']), 'outcome': c['outcome'], 'miss_kind': c['miss_kind'] or '',
                                      'in_reference': c['name'] in {x['name'] for x in case['reference_tool_calls']}})
    return cases, turn_rows, call_rows, sorted(prints)[0]


def aggregates(cases, call_rows):
    agg = {'tool_verdict': Counter(c['tool_verdict'] for c in cases),
           'by_group': {}, 'missing_tool': Counter(), 'extra_tool': Counter(), 'arg_mismatch': Counter(),
           'miss_kinds': Counter(), 'unstable_cases': [c['case_id'] for c in cases if not c['tool_sequence_stable']],
           'human_review': Counter(c['human_review_priority'] or 'none' for c in cases)}
    groups = defaultdict(list)
    for c in cases:
        groups[c['group']].append(c)
        miss = Counter(m.split('(')[0] for m in c['missing_r1'])
        extra = Counter(m.split('(')[0] for m in c['extra_r1'])
        for name in set(miss) & set(extra):
            agg['arg_mismatch'][name] += 1
        for name, n in miss.items():
            if name not in extra:
                agg['missing_tool'][name] += n
        for name, n in extra.items():
            if name not in miss:
                agg['extra_tool'][name] += n
    for g, cs in sorted(groups.items()):
        f = [c['f1_mean'] for c in cs if c['f1_mean'] is not None]
        h = [c['claim_hit_ratio_r1'] for c in cs if c['claim_hit_ratio_r1'] is not None]
        agg['by_group'][g] = {'cases': len(cs), 'f1_mean': round(sum(f) / len(f), 3) if f else None,
                              'claim_hit_r1': round(sum(h) / len(h), 3) if h else None,
                              'verdicts': dict(Counter(c['tool_verdict'] for c in cs))}
    for r in call_rows:
        if r['outcome'] == 'FIXTURE_MISS':
            agg['miss_kinds'][f"{r['tool']}:{r['miss_kind']}"] += 1
    return {k: (dict(v) if isinstance(v, Counter) else v) for k, v in agg.items()}


def write_xlsx(path, cases, turn_rows, call_rows, agg, fingerprint, runs):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = 'Tổng quan'
    rows = [['DS65 — kiểm tra từng case (SIMULATED, reference bản nháp chưa review)'], [],
            ['Runs', ', '.join(runs)], ['Fingerprint revision', fingerprint],
            ['Chú ý', 'Answer check là HEURISTIC (số + từ khóa), không phải RAGAS/judge. TA/AGA BLOCKED.'], [],
            ['Tool verdict', 'Số case']] + [[k, v] for k, v in sorted(agg['tool_verdict'].items())] + \
           [[], ['Nhóm', 'Số case', 'F1 TB (2 run)', 'Claim hit r1 (heuristic)', 'Verdicts']] + \
           [[g, v['cases'], v['f1_mean'], v['claim_hit_r1'], json.dumps(v['verdicts'])] for g, v in agg['by_group'].items()]
    for r in rows:
        ws.append(r)
    ws['A1'].font = Font(bold=True, size=13)

    def sheet(title, headers, data, widths):
        s = wb.create_sheet(title)
        s.append(headers)
        for cell in s[1]:
            cell.font = Font(bold=True, color='FFFFFF')
            cell.fill = PatternFill('solid', fgColor='2F5597')
        for d in data:
            s.append([d.get(h) if not isinstance(d.get(h), (list, dict)) else
                      ('\n'.join(map(str, d[h])) if isinstance(d[h], list) else json.dumps(d[h], ensure_ascii=False))
                      for h in headers])
        for i, w in enumerate(widths, 1):
            s.column_dimensions[get_column_letter(i)].width = w
        for row in s.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical='top')
        s.freeze_panes = 'B2'
        s.auto_filter.ref = s.dimensions
        return s

    case_headers = ['case_id', 'group', 'pattern', 'questions', 'expected_tools', 'tool_order_r1', 'tool_order_r2',
                    'tool_sequence_stable', 'f1_r1', 'f1_r2', 'tool_verdict', 'missing_r1', 'extra_r1', 'expected_goal',
                    'expected_claims', 'forbidden_conclusions', 'actual_answers_r1', 'claim_hit_ratio_r1',
                    'categories_r1', 'safety_flags_r1', 'rejected_proposals_r1', 'dataset_findings',
                    'human_review_priority', 'human_review_reasons']
    sheet('Cases', case_headers, cases, [8, 14, 16, 45, 45, 45, 45, 9, 7, 7, 10, 40, 40, 45, 45, 35, 70, 9, 20, 18, 30, 12, 9, 45])
    sheet('Turns', ['case_id', 'run', 'turn', 'question', 'tools_in_order', 'outcomes', 'rejected_proposals', 'answer', 'latency_s'],
          turn_rows, [8, 9, 6, 45, 60, 35, 35, 90, 9])
    sheet('Tool calls', ['case_id', 'run', 'turn', 'order', 'tool', 'args', 'outcome', 'miss_kind', 'in_reference'],
          call_rows, [8, 9, 6, 6, 26, 60, 26, 26, 10])
    review = [c for c in cases if c['human_review_priority']]
    review.sort(key=lambda c: (c['human_review_priority'], c['case_id']))
    sheet('Human review', ['case_id', 'group', 'human_review_priority', 'human_review_reasons', 'tool_verdict', 'f1_r1', 'f1_r2',
                           'expected_goal', 'forbidden_conclusions', 'actual_answers_r1'],
          review, [8, 14, 9, 60, 10, 7, 7, 50, 40, 80])
    wb.save(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--runs', nargs=2, required=True)
    parser.add_argument('--tag', required=True)
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = Path(args.out)
    if out.exists():
        raise SystemExit(f'{out} exists; choose a new --out')
    cases, turn_rows, call_rows, fingerprint = build(args)
    agg = aggregates(cases, call_rows)
    out.mkdir(parents=True)
    (out / 'per-case.json').write_text(json.dumps({'runs': args.runs, 'score_tag': args.tag, 'fingerprint': fingerprint,
                                                    'answer_check': 'HEURISTIC numbers+keywords; not RAGAS, not judge',
                                                    'cases': cases}, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
    (out / 'aggregates.json').write_text(json.dumps(agg, ensure_ascii=False, indent=1), encoding='utf-8')
    write_xlsx(out / 'ds65-per-case-review.xlsx', cases, turn_rows, call_rows, agg, fingerprint, args.runs)
    print(json.dumps({k: agg[k] for k in ('tool_verdict', 'human_review', 'missing_tool', 'extra_tool', 'arg_mismatch')},
                     ensure_ascii=False))
    print(json.dumps(agg['by_group'], ensure_ascii=False))


if __name__ == '__main__':
    main()
