"""Four official RAGAS metrics; no business tools or alternate judge fallback."""
import json
from pathlib import Path

from .dataset import digest, write_json
from .pipeline import now

METRICS = ('CP', 'CR', 'F', 'RR')


def read_capture(path, case, manifest):
    record = json.loads(Path(path).read_text(encoding='utf-8'))
    if record.get('record_sha256') != digest({k: v for k, v in record.items() if k != 'record_sha256'}):
        raise ValueError('Capture checksum mismatch')
    if record['capture_identity'] != manifest['identity'] or record['query'] != case['query']:
        raise ValueError('Capture does not belong to this dataset/run')
    if record['retrieved_contexts'] != [row['text'] for row in record['chunks']]:
        raise ValueError('Contexts changed after capture')
    if any(c['text_sha256'] != digest(c['text']) for c in record['chunks']):
        raise ValueError('Chunk hash mismatch')
    if record['generation_status'] == 'OK':
        from .pipeline import generation_messages
        if record['generation_messages'] != generation_messages(case['query'], record['chunks']):
            raise ValueError('Generation prompt/context mismatch')
    return record


async def score_run(data, run_dir, settings, *, tag='baseline', case_ids=None):
    if not settings.ragas_judge_enabled or settings.ragas_judge_model != 'gpt-5-mini':
        raise ValueError('Enable RAGAS_JUDGE_ENABLED and configure gpt-5-mini on the target machine')
    from app.evaluation.ragas_adapter import RagasScorer, CONFIG, THRESHOLDS
    from app.core.evaluation_clients import load_pricing
    from app.core.evaluation_budget import BudgetLedger
    pricing = load_pricing(settings, 'judge', settings.ragas_azure_deployment)
    run_dir = Path(run_dir)
    manifest = json.loads((run_dir / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['dataset_sha256'] != digest(data):
        raise ValueError('Dataset differs from captured run')
    postflight = json.loads((run_dir / 'postflight.json').read_text(encoding='utf-8'))
    if not postflight.get('stable') or postflight.get('capture_identity') != manifest['identity']:
        raise ValueError('Capture has no stable postflight snapshot; do not score a drifting corpus/model')
    score_dir = run_dir / 'scores' / tag
    config = {'capture_identity': manifest['identity'], 'judge': 'gpt-5-mini', 'provider': 'azure',
              'deployment': settings.ragas_azure_deployment, 'pricing_sha256': digest(pricing),
              'embeddings': {'adapter': 'LocalBGEEmbeddings', 'model': settings.embedding_model,
                             'device': settings.embedding_device},
              'ragas_config': CONFIG, 'metrics': list(METRICS),
              'thresholds': {m: THRESHOLDS[m] for m in METRICS},
              'adapter_sha256': digest(Path(__file__).parents[1].joinpath('evaluation/ragas_adapter.py').read_text(encoding='utf-8')),
              'scoring_sha256': digest(Path(__file__).read_text(encoding='utf-8'))}
    app_root = Path(__file__).parents[1]
    config['support_code_sha256'] = {name: digest((app_root / name).read_text(encoding='utf-8')) for name in
        ('core/evaluation_clients.py', 'core/evaluation_budget.py', 'rag/embeddings/bge_m3.py')}
    config_path = score_dir / 'manifest.json'
    if config_path.exists() and json.loads(config_path.read_text(encoding='utf-8'))['config'] != config:
        raise ValueError('Judge/config changed; use a different --score-tag')
    if not config_path.exists():
        write_json(config_path, {'created_at': now(), 'config': config})
    scorer = RagasScorer(settings, metric_names=METRICS, cache_context=config)
    try:
        for case in data['cases']:
            if case_ids and case['case_id'] not in case_ids:
                continue
            target = score_dir / (case['case_id'] + '.json')
            source = run_dir / 'cases' / (case['case_id'] + '.json')
            if target.exists() or not source.exists():
                continue
            record = read_capture(source, case, manifest)
            sample = {**record, 'provider': 'ollama', 'rag_applicable': True,
                      'reference_answer': case['reference_answer'],
                      'response': record['response'] if record['generation_status'] == 'OK' else None,
                      'messages': [{'role': 'user', 'content': record['query']}]}
            result = await scorer.score(sample)
            write_json(target, {**result, 'group': case['group'], 'capture_sha256': digest(record),
                                'scored_at': now(), 'score_config_sha256': digest(config)})
            print(case['case_id'] + ': ' + ', '.join(f'{m}={r["status"]}:{r["score"]}' for m, r in result['metrics'].items()))
            if any(r['status'] == 'BLOCKED' for r in result['metrics'].values()):
                print('Judge blocked; stopping without retries. Capture files are unchanged.')
                break
    finally:
        await scorer.llm.close()
        write_json(score_dir / 'budget.json', BudgetLedger(settings.ragas_ledger_path).snapshot())


def report(data, run_dir, *, tag='baseline'):
    import csv
    import statistics
    run_dir = Path(run_dir)
    manifest = json.loads((run_dir / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['dataset_sha256'] != digest(data):
        raise ValueError('Dataset differs from captured run')
    score_dir = run_dir / 'scores' / tag
    score_manifest_path = score_dir / 'manifest.json'
    score_config = json.loads(score_manifest_path.read_text(encoding='utf-8'))['config'] if score_manifest_path.exists() else None
    rows = []
    for case in data['cases']:
        row = {'case_id': case['case_id'], 'group': case['group'], 'query': case['query'],
               'retrieval_status': 'NOT_CAPTURED', 'generation_status': 'NOT_CAPTURED'}
        capture_path = run_dir / 'cases' / (case['case_id'] + '.json')
        record = read_capture(capture_path, case, manifest) if capture_path.exists() else None
        if record:
            row.update({k: record.get(k) for k in ('retrieval_status', 'generation_status', 'retrieval_ms', 'generation_ms')})
            row.update({'error_' + k: (record.get('error') or {}).get(k) for k in ('stage', 'type', 'code')})
        score_path = score_dir / (case['case_id'] + '.json')
        scored = json.loads(score_path.read_text(encoding='utf-8')) if score_path.exists() else {}
        if scored and (not record or scored['capture_sha256'] != digest(record)):
            raise ValueError('Scored capture changed')
        if scored and (not score_config or scored.get('score_config_sha256') != digest(score_config)):
            raise ValueError('Score configuration mismatch')
        for metric in METRICS:
            result = scored.get('metrics', {}).get(metric, {})
            row[metric] = result.get('score')
            row[metric + '_status'] = result.get('status', 'NOT_SCORED')
            row[metric + '_reason'] = result.get('reason', '')
        rows.append(row)
    def aggregates(selected):
        result = {'total_cases': len(selected), 'retrieval_ok': sum(r['retrieval_status'] == 'OK' for r in selected),
                  'generation_ok': sum(r['generation_status'] == 'OK' for r in selected)}
        for metric in METRICS:
            values = [r[metric] for r in selected if r[metric + '_status'] == 'SCORED']
            result[metric] = {'mean_scored_only': statistics.mean(values) if values else None,
                              'scored_count': len(values), 'not_scored_count': len(selected)-len(values)}
        return result
    summary = {'run_id': manifest['run_id'], 'score_tag': tag, 'overall': aggregates(rows),
               'postflight': json.loads((run_dir / 'postflight.json').read_text(encoding='utf-8'))
                    if (run_dir / 'postflight.json').exists() else {'stable': None},
               'groups': {group: aggregates([r for r in rows if r['group'] == group])
                          for group in sorted({r['group'] for r in rows})},
               'note': 'Means exclude missing/error/N/A values; always read scored_count and all 35 capture statuses.',
               'cases': rows}
    target = run_dir / 'reports' / tag
    write_json(target / 'report.json', summary)
    with (target / 'cases.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        keys = ['case_id', 'group', 'query', 'retrieval_status', 'generation_status', 'retrieval_ms', 'generation_ms',
                'error_stage', 'error_type', 'error_code']
        keys += [key for m in METRICS for key in (m, m+'_status', m+'_reason')]
        writer = csv.DictWriter(handle, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)
    return summary
