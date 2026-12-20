"""Per-case status of a DS65 round: FULL / PARTIAL / ZERO, from already-scored runs (no new scoring, no cost).

usage: python ds65_case_status_report.py <dataset.json> <out_prefix> <run_dir[:tag]> [<run_dir[:tag]> ...]

Classification uses the mean over the given runs of each RAGAS metric (SCORED values only;
ERROR / BLOCKED / N/A are excluded, never counted as 0):
  FULL    every available metric >= 0.80
  ZERO    every available metric == 0
  PARTIAL anything else
A case whose capture failed in any run is reported as CAPTURE_FAILED regardless of scores.
"""
import json
import sys
from pathlib import Path

METRICS = ('TA', 'TCA', 'TCF1', 'AGA')
THRESHOLD = 0.80
LABEL = {'FULL': 'Đạt đủ (mọi chỉ số ≥ 0.80)', 'PARTIAL': 'Đạt một phần',
         'ZERO': 'Không đạt (mọi chỉ số = 0)', 'CAPTURE_FAILED': 'Không chạy được (capture lỗi)'}


def load(spec):
    path, _, tag = spec.partition(':')
    tag = tag or 'v3-judge'
    cases = json.loads((Path(path) / 'scores' / tag / 'cases.json').read_text(encoding='utf-8'))
    return Path(path).name + ('' if tag == 'v3-judge' else f':{tag}'), {c['case_id']: c for c in cases}


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def classify(case_runs):
    if any(c.get('capture_status') != 'CAPTURED' for c in case_runs):
        return 'CAPTURE_FAILED', {}
    means = {}
    for m in METRICS:
        means[m] = mean([c['ragas'][m]['score'] if c['ragas'][m]['status'] == 'SCORED' else None for c in case_runs])
    available = [v for v in means.values() if v is not None]
    if available and all(v >= THRESHOLD for v in available):
        return 'FULL', means
    if available and all(v == 0 for v in available):
        return 'ZERO', means
    return 'PARTIAL', means


def names(calls):
    return [c['name'] for c in calls or []]


def main():
    dataset, prefix, specs = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
    data = json.loads(dataset.read_text(encoding='utf-8'))
    cases = {c['case_id']: c for c in data['cases']}
    runs = [load(s) for s in specs]
    rows = []
    for cid in sorted(cases):
        per_run = [r[cid] for _, r in runs]
        status, means = classify(per_run)
        first = per_run[0]
        failing = sorted({m for m in METRICS if means.get(m) is not None and means[m] < THRESHOLD})
        zeros = sorted({m for m in METRICS if means.get(m) == 0})
        cats = sorted({cat for c in per_run for cat in (c.get('classification') or {}).get('categories', [])})
        fn = first.get('functional') or {}
        rows.append({
            'case_id': cid, 'group': cases[cid].get('primary_group'), 'turns': len(cases[cid]['turns']),
            'status': status, 'status_vi': LABEL[status],
            **{m: (round(means[m], 3) if means.get(m) is not None else None) for m in METRICS},
            'below_0_80': ', '.join(failing), 'zero_metrics': ', '.join(zeros),
            'reference_tools': ' → '.join(names(cases[cid].get('reference_tool_calls'))),
            'actual_tools_run1': ' → '.join(names(first.get('actual_calls'))),
            'missing_run1': ', '.join(m['name'] for m in fn.get('missing') or []),
            'extra_run1': ', '.join(m['name'] for m in fn.get('extra') or []),
            'categories': ', '.join(cats),
            'judge_errors': ', '.join(f"{name}:{m}" for (name, r) in runs for m in ('TA', 'AGA')
                                      if r[cid]['ragas'][m]['status'] not in ('SCORED', 'N/A')),
        })
    counts = {k: sum(r['status'] == k for r in rows) for k in LABEL}
    prefix.parent.mkdir(parents=True, exist_ok=True)
    Path(f'{prefix}.json').write_text(json.dumps({'dataset': str(dataset), 'runs': [n for n, _ in runs],
                                                  'threshold': THRESHOLD, 'counts': counts, 'cases': rows},
                                                 ensure_ascii=False, indent=1), encoding='utf-8')
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
        wb = Workbook()
        ws = wb.active
        ws.title = 'cases'
        header = list(rows[0])
        ws.append(header)
        fills = {'FULL': 'C6EFCE', 'PARTIAL': 'FFEB9C', 'ZERO': 'FFC7CE', 'CAPTURE_FAILED': 'D9D9D9'}
        for r in rows:
            ws.append([r[h] for h in header])
            ws.cell(ws.max_row, header.index('status_vi') + 1).fill = PatternFill('solid', fgColor=fills[r['status']])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        ws.freeze_panes = 'B2'
        for col, width in zip('ABCDEFGHIJKLMNOPQR', (8, 22, 6, 14, 26, 7, 7, 7, 7, 18, 16, 45, 60, 30, 30, 40, 22)):
            ws.column_dimensions[col].width = width
        s = wb.create_sheet('summary')
        s.append(['Nhóm', 'Số case'])
        for k, v in counts.items():
            s.append([LABEL[k], v])
        s.append([])
        s.append(['Runs', ', '.join(n for n, _ in runs)])
        s.append(['Ngưỡng', THRESHOLD])
        wb.save(f'{prefix}.xlsx')
    except ImportError:
        print('openpyxl not installed: xlsx skipped')
    print(json.dumps(counts, ensure_ascii=False))


if __name__ == '__main__':
    main()
