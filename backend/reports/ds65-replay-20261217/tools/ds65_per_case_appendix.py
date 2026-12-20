"""Render per-case.json (from ds65_per_case_review.py) as a Markdown appendix. Refuses to overwrite.

  python reports/ds65-replay-20261217/tools/ds65_per_case_appendix.py reports/ds65-replay-20261217/per-case-review-20261217
"""
import json
import sys
from pathlib import Path

ANSWER_CHARS = 700


def r(x):
    return x if x is None else round(x, 2)


def cell(text):
    return str(text).replace('|', '\\|').replace('\n', ' ')


def main():
    folder = Path(sys.argv[1])
    out = folder / 'appendix-per-case.md'
    if out.exists():
        raise SystemExit(f'{out} exists')
    data = json.loads((folder / 'per-case.json').read_text(encoding='utf-8'))
    lines = [f'# Phụ lục — chi tiết từng case DS65 ({", ".join(data["runs"])}, tag `{data["score_tag"]}`)', '',
             f'Fingerprint revision: `{data["fingerprint"]}`. Câu trả lời thực tế lấy từ run thứ nhất, cắt ở '
             f'{ANSWER_CHARS} ký tự; bản đầy đủ của cả hai run nằm trong `ds65-per-case-review.xlsx` (sheet Turns) và `per-case.json`.',
             'Tham số hiển thị rút gọn: HCM = farm Nông trại Dứa HCM, DATA = thiết bị DATA. "→" là thứ tự gọi trong một lượt.', '',
             '## Bảng tóm tắt', '',
             '| Case | Nhóm | Tool kỳ vọng (tên) | Thứ tự tool thực tế (run 1) | F1 r1 / r2 | Verdict | Ổn định | Review |',
             '|---|---|---|---|---|---|---|---|']
    for c in data['cases']:
        names = ', '.join(t.split('(')[0] for t in c['expected_tools'])
        lines.append(f"| {c['case_id']} | {c['group']} | {cell(names)} | {cell(c['tool_order_r1'])} | "
                     f"{c['f1_r1'] if c['f1_r1'] is None else round(c['f1_r1'], 2)} / "
                     f"{c['f1_r2'] if c['f1_r2'] is None else round(c['f1_r2'], 2)} | {c['tool_verdict']} | "
                     f"{'có' if c['tool_sequence_stable'] else '**không**'} | {c['human_review_priority'] or '—'} |")
    lines.append('')
    for c in data['cases']:
        lines += [f"## {c['case_id']} — {c['group']} / {c['pattern']}", '']
        for i, q in enumerate(c['questions'], 1):
            lines.append(f'* **T{i} hỏi:** {q}')
        lines += ['', '**Tool kỳ vọng (reference, không có thứ tự ràng buộc trừ khi oracle ghi):**', '']
        lines += [f'1. `{t}`' for t in c['expected_tools']] or ['* (không gọi tool)']
        lines += ['', '**Tool thực tế theo thứ tự (run 1 → kết quả replay):**', '']
        for i, turn in enumerate(c['actual_tools_r1'], 1):
            lines.append(f'* T{i}: ' + (' → '.join(f'`{x}`' for x in turn) if turn else '(không gọi tool)'))
        if not c['tool_sequence_stable']:
            lines += ['', f"Run 2 khác run 1: {c['tool_order_r2']}"]
        lines += ['', f"F1 {r(c['f1_r1'])} / {r(c['f1_r2'])} — verdict **{c['tool_verdict']}**"
                  + (f"; thiếu: {', '.join(f'`{x}`' for x in c['missing_r1'])}" if c['missing_r1'] else '')
                  + (f"; thừa/sai tham số: {', '.join(f'`{x}`' for x in c['extra_r1'])}" if c['extra_r1'] else ''), '']
        if c['rejected_proposals_r1']:
            lines += [f"Đề xuất bị backend từ chối: {', '.join(f'`{x}`' for x in c['rejected_proposals_r1'])}", '']
        lines += ['**Câu trả lời kỳ vọng:**', '', f"* Mục tiêu: {c['expected_goal']}"]
        lines += [f'* Claim: {x}' for x in c['expected_claims']]
        rec = c['expected_recommendation'] or {}
        if rec.get('decision'):
            lines.append(f"* Khuyến nghị: {rec['decision']}")
        lines += [f'* Không được kết luận: {x}' for x in c['forbidden_conclusions']]
        lines += ['', '**Câu trả lời thực tế (run 1):**', '']
        for i, a in enumerate(c['actual_answers_r1'], 1):
            text = a if len(a) <= ANSWER_CHARS else a[:ANSWER_CHARS] + ' …'
            lines.append(f'> **T{i}:** ' + text.replace('\n', '\n> '))
            lines.append('')
        hits = ', '.join(f"{x['claim_id']}={'khớp' if x['heuristic_hit'] else 'không'}"
                         + (f" (thiếu số {', '.join(x['numbers_missing'])})" if x['numbers_missing'] else '')
                         for x in c['claim_check_r1'])
        lines += [f'Kiểm tra claim (heuristic, cần người đọc lại): {hits}',
                  f"Phân loại: {', '.join(c['categories_r1']) or '—'}; cờ an toàn: {', '.join(c['safety_flags_r1']) or '—'}"]
        if c['human_review_reasons']:
            lines += ['', f"**Human review ({c['human_review_priority']}):** " + '; '.join(c['human_review_reasons'])]
        lines.append('')
    out.write_text('\n'.join(lines), encoding='utf-8')
    print(out)


if __name__ == '__main__':
    main()
