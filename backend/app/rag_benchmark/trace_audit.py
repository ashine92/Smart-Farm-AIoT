"""Read-only audit of a persisted KB35 run: why is Faithfulness low?

Uses only stored artifacts (results JSON + dataset references). No retrieval,
generation or judge call is made. Signals are deterministic and stated as such:
  * reference_doc_hit      - any reference source document among retrieved chunks
  * all_reference_docs_hit - every reference source document retrieved
  * reference_number_recall- share of numbers in the reference answer present in retrieved contexts
  * response_unsupported_numbers - numbers in the response absent from contexts and query
  * abstains               - response states the information is missing
They indicate retrieval vs generation problems; they do not replace the judge's verdicts.

  python -m app.rag_benchmark.trace_audit --results reports/<run>/KB01-KB35-results.json --out reports/<new>/
  # capture-only rerun (judge off): per-case <root>/KBxx/{capture,preflight}.json
  python -m app.rag_benchmark.trace_audit --capture-root reports/<rerun> --compare reports/<run>/KB01-KB35-results.json --out reports/<new>/
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from statistics import mean

BACKEND = Path(__file__).resolve().parents[2]
NUM = re.compile(r'\d+(?:[.,]\d+)?')
ABSTAIN = re.compile(r'không có thông tin|chưa (có|xác định)|không (đề cập|nêu)|không tìm thấy', re.I)


def numbers(text):
    out = set()
    for raw in NUM.findall(text or ''):
        try:
            out.add(f'{float(raw.replace(",", ".")):g}')
        except ValueError:
            pass
    return out


def audit(results: dict, dataset: dict) -> dict:
    code_to_id = {d['code']: d['document_id'] for d in results['report']['corpus']}
    refs = {c['case_id']: c for c in dataset['cases']}
    rows = []
    for case in results['cases']:
        ref = refs[case['case_id']]
        ref_ids = {code_to_id.get(s['document_id'], s['document_id']) for s in ref['reference_sources']}
        got_ids = [d.get('id') for d in case.get('documents') or []]
        contexts = '\n'.join(case.get('retrieved_contexts') or [])
        ref_nums = numbers(ref['reference_answer'])
        ctx_nums, q_nums = numbers(contexts), numbers(case.get('query'))
        resp_nums = numbers(case.get('response'))
        f = case['metrics'].get('F', {})
        rows.append({
            'case_id': case['case_id'], 'group': ref['group'], 'difficulty': ref['difficulty'],
            'F': f.get('score') if f.get('status') == 'SCORED' else None,
            'CR': case['metrics'].get('CR', {}).get('score'), 'CP': case['metrics'].get('CP', {}).get('score'),
            'retrieved_docs': len(got_ids), 'reference_docs': len(ref_ids),
            'reference_doc_hit': bool(ref_ids & set(got_ids)), 'all_reference_docs_hit': ref_ids <= set(got_ids),
            'reference_number_recall': (len(ref_nums & ctx_nums) / len(ref_nums)) if ref_nums else None,
            'response_unsupported_numbers': sorted(resp_nums - ctx_nums - q_nums),
            'abstains': bool(ABSTAIN.search(case.get('response') or '')),
            'response_chars': len(case.get('response') or ''),
        })
    low = [r for r in rows if r['F'] is not None and r['F'] < 0.8]
    high = [r for r in rows if r['F'] is not None and r['F'] >= 0.8]

    def share(subset, key):
        return round(sum(1 for r in subset if r[key]) / len(subset), 3) if subset else None

    def avg(subset, key):
        vals = [r[key] for r in subset if r[key] is not None]
        return round(mean(vals), 3) if vals else None

    compare = {name: {'n': len(subset), 'F_mean': avg(subset, 'F'), 'CR_mean': avg(subset, 'CR'),
                      'reference_doc_hit': share(subset, 'reference_doc_hit'),
                      'all_reference_docs_hit': share(subset, 'all_reference_docs_hit'),
                      'reference_number_recall_mean': avg(subset, 'reference_number_recall'),
                      'cases_with_unsupported_numbers': sum(1 for r in subset if r['response_unsupported_numbers']),
                      'abstaining_responses': sum(1 for r in subset if r['abstains'])}
               for name, subset in (('F_lt_0.8', low), ('F_ge_0.8', high), ('all', rows))}
    by_group = {}
    for g in sorted({r['group'] for r in rows}):
        subset = [r for r in rows if r['group'] == g]
        by_group[g] = {'n': len(subset), 'F_mean': avg(subset, 'F'), 'all_reference_docs_hit': share(subset, 'all_reference_docs_hit')}
    return {'source_run': results['run'], 'method': __doc__.strip().splitlines()[0], 'comparison': compare,
            'by_group': by_group, 'cases': rows}


def results_from_captures(root: Path) -> dict:
    """Shape a capture-only run like a results file; RAGAS metrics are NOT_RUN, never 0."""
    cases, corpus, run = [], None, None
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith('KB')):
        cap_path = folder / 'capture.json'
        if not cap_path.exists():
            continue
        cap = json.loads(cap_path.read_text(encoding='utf-8'))
        pre = json.loads((folder / 'preflight.json').read_text(encoding='utf-8'))
        corpus = corpus or pre['corpus']
        run = run or {k: pre.get(k) for k in ('model_requested', 'dataset_sha256', 'judge_blockers', 'ragas_version')}
        cases.append({'case_id': cap['case_id'], 'status': cap['status'], 'query': cap['query'],
                      'documents': cap.get('documents') or [], 'retrieved_contexts': cap.get('retrieved_contexts') or [],
                      'response': cap.get('response'), 'retrieval_seconds': cap.get('retrieval_seconds'),
                      'generation_seconds': cap.get('generation_seconds'), 'model_digest': cap.get('model_digest'),
                      'metrics': {m: {'status': 'NOT_RUN', 'score': None} for m in ('CP', 'CR', 'F', 'RR')}})
    return {'run': {**(run or {}), 'capture_root': str(root), 'judge': 'NOT_RUN (capture-only)'},
            'report': {'corpus': corpus or []}, 'cases': cases}


def retrieval_drift(new: dict, old: dict) -> dict:
    """Per-case comparison of retrieved chunk ids/response between two runs of the same dataset."""
    before = {c['case_id']: c for c in old['cases']}
    rows = []
    for case in new['cases']:
        prev = before.get(case['case_id'])
        if not prev:
            continue
        a = [d.get('chunk_id') or d.get('id') for d in case.get('documents') or []]
        b = [d.get('chunk_id') or d.get('id') for d in prev.get('documents') or []]
        rows.append({'case_id': case['case_id'], 'same_chunks_same_order': a == b, 'same_chunk_set': set(a) == set(b),
                     'chunk_overlap': len(set(a) & set(b)), 'same_response': case.get('response') == prev.get('response')})
    n = len(rows)
    return {'cases_compared': n,
            'same_chunks_same_order': sum(r['same_chunks_same_order'] for r in rows),
            'same_chunk_set': sum(r['same_chunk_set'] for r in rows),
            'same_response_text': sum(r['same_response'] for r in rows), 'cases': rows}


def main():
    parser = argparse.ArgumentParser()
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--results')
    source.add_argument('--capture-root')
    parser.add_argument('--compare', help='Earlier results JSON for retrieval/response drift')
    parser.add_argument('--dataset', default=str(BACKEND / 'data/kb35.json'))
    parser.add_argument('--out', required=True)
    args = parser.parse_args()
    out = Path(args.out) / 'kb35-faithfulness-trace-audit.json'
    if out.exists():
        raise SystemExit(f'{out} exists')
    results = (json.loads(Path(args.results).read_text(encoding='utf-8')) if args.results
               else results_from_captures(Path(args.capture_root)))
    result = audit(results, json.loads(Path(args.dataset).read_text(encoding='utf-8')))
    if args.capture_root:
        out = out.with_name('kb35-capture-only-trace-audit.json')
        if out.exists():
            raise SystemExit(f'{out} exists')
        result['capture_status'] = {s: sum(1 for c in results['cases'] if c['status'] == s)
                                    for s in sorted({c['status'] for c in results['cases']})}
    if args.compare:
        result['drift_vs_compare'] = retrieval_drift(results, json.loads(Path(args.compare).read_text(encoding='utf-8')))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'comparison': result['comparison'], 'by_group': result['by_group']}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
