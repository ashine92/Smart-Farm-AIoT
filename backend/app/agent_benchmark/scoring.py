"""Four official agent metrics; physical verification remains a separate result."""
import csv
from pathlib import Path
from statistics import mean
from uuid import uuid4

from .dataset import digest, read, write_json

METRICS = ('TA', 'TCA', 'TCF1', 'AGA')


def checked_capture(path, manifest):
    record = read(path)
    if record.get('record_sha256') != digest({k:v for k,v in record.items() if k != 'record_sha256'}):
        raise ValueError('Capture checksum mismatch')
    if record['manifest_sha256'] != manifest['manifest_sha256']:
        raise ValueError('Capture belongs to another manifest')
    if record['status'] in ('CAPTURED', 'POLICY_FAILURE'):
        if not record.get('model_digest_before') or record['model_digest_before'] != record.get('model_digest_after'):
            raise ValueError('Capture has no stable pre/post model identity')
    case = next(c for c in manifest['cases'] if c['case_id'] == record['case_id'])
    for field in ('reference_tool_calls', 'reference_topics', 'reference_goal'):
        if record[field] != case[field]:
            raise ValueError('References changed after freeze')
    return record


async def score(manifest, root, settings, case_ids=None, tag='baseline', metric_names=None, canonical_mapping=None):
    from app.evaluation.ragas_adapter import RagasScorer, CONFIG
    from app.core.evaluation_clients import load_pricing
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    if settings.ragas_judge_model != 'gpt-5-mini' or not settings.ragas_judge_enabled:
        raise ValueError('Enable the gpt-5-mini judge explicitly on the target machine')
    selected_metrics = tuple(METRICS if metric_names is None else metric_names)
    if canonical_mapping and (canonical_mapping.get('review_status')!='APPROVED_BY_INDEPENDENT_REVIEWER'
                              or not canonical_mapping.get('reviewed_by') or not canonical_mapping.get('review_record')):
        raise ValueError('Canonical mapping is a draft; independent approval required')
    if not selected_metrics or set(selected_metrics) - set(METRICS):
        raise ValueError('Unknown or empty agent metrics selection')
    pricing = load_pricing(settings, 'judge', settings.ragas_azure_deployment)
    root = Path(root)
    if read(root / 'manifest.json') != manifest:
        raise ValueError('Run manifest mismatch')
    if not tag or Path(tag).name != tag or tag in ('.', '..'):
        raise ValueError('Score tag must be one directory name')
    folder = root / 'scores' / tag
    config = {'manifest_sha256':manifest['manifest_sha256'], 'model':read(root / 'model.json'),
              'judge':'gpt-5-mini', 'deployment':settings.ragas_azure_deployment,
              'endpoint_sha256':digest(settings.ragas_azure_endpoint), 'pricing_sha256':digest(pricing),
              'metrics':list(selected_metrics), 'ragas_config':CONFIG,
              'judge_input_token_cap':getattr(settings,'ragas_judge_input_token_cap',10_000),
              'judge_429_retries':getattr(settings,'ragas_judge_429_retries',0),
              'code_sha256':{str(p.name):digest(p.read_text(encoding='utf-8')) for p in (
                  Path(__file__), Path(__file__).with_name('runner.py'),
                  Path(__file__).parents[1] / 'evaluation/ragas_adapter.py',
                  Path(__file__).parents[1] / 'core/evaluation_clients.py',
                  Path(__file__).parents[1] / 'core/evaluation_budget.py')}}
    from app.core.public_data import VERSION as redaction_version
    config['redaction_version']=redaction_version
    for source in (Path(__file__).with_name('version2.py'),
                   Path(__file__).parents[1]/'core/public_data.py',
                   Path(__file__).parents[1]/'core/tool_evidence.py',
                   Path(__file__).parents[1]/'evaluation/audit.py'):
        config['code_sha256'][source.name]=digest(source.read_text(encoding='utf-8'))
    config_path = folder / 'manifest.json'
    if canonical_mapping:
        config['canonical_mapping_sha256']=digest(canonical_mapping)
        config['canonical_mapping_version']=canonical_mapping['version']
    if config_path.exists() and read(config_path) != config:
        raise ValueError('Scoring configuration changed; choose a new score tag')
    write_json(config_path, config)
    scorer = RagasScorer(settings, metric_names=selected_metrics, cache_context=config)
    try:
        for case in manifest['cases']:
            cid = case['case_id']
            if case_ids and cid not in case_ids:
                continue
            path = root / cid / 'capture.json'
            if not path.exists():
                continue
            record = checked_capture(path, manifest)
            if record['status'] not in ('CAPTURED', 'POLICY_FAILURE'):
                continue
            previous = {r['id'] for r in scorer.ledger.snapshot()['requests']}
            receipt_start = len(scorer.llm.calls)
            retry_start = len(getattr(scorer.llm,'retry_events',[]))
            case_key = f'{root.name}:{cid}'
            token = current_tool_context.set(ToolExecutionContext(
                user_id=uuid4(), user_role='EVALUATOR', permissions=set(), conversation_id=case_key))
            try:
                from app.evaluation.audit import scope
                audit_token = scope.set({'folder':str(folder / 'audit'), 'case_id':cid})
                try:
                    scoring_record = record
                    if manifest.get('benchmark_version'):
                        scoring_record = dict(record)
                        completeness=record.get('evidence_completeness',[])
                        scoring_record['judge_evidence_complete']=(len(completeness)==len(record.get('raw_calls',[]))
                            and all(c.get('completeness')=='full_redacted' for c in completeness))
                    result = await scorer.score(scoring_record)
                finally:
                    scope.reset(audit_token)
            finally:
                current_tool_context.reset(token)
            requests = [r for r in scorer.ledger.snapshot()['requests']
                        if r['id'] not in previous and r['category']=='judge' and r['case_key']==case_key]
            actual = [r for r in requests if r['status']=='actual']
            result['judge_receipts'] = scorer.llm.calls[receipt_start:]
            result['retry_events'] = getattr(scorer.llm,'retry_events',[])[retry_start:]
            result['accounting'] = {
                'case_key':case_key, 'requests':requests,
                'usage_actual':{k:sum(r.get(k) or 0 for r in actual) for k in
                                ('input_tokens','output_tokens','cached_tokens','reasoning_tokens')},
                'cost_from_actual_usage_usd':sum(r['cost_nano'] for r in actual)/1e9,
                'unreconciled_reserved_usd':sum(r['cost_nano'] for r in requests if r['status']!='actual')/1e9,
                'pricing_basis':'Verified snapshot, computed from real provider usage; not an invoice',
                'billed_invoice_cost_usd':None}
            result['capture_sha256'] = record['record_sha256']
            result['evidence_completeness']=record.get('evidence_completeness','legacy_trace_not_attested_full')
            if canonical_mapping:
                from .version2 import canonical_metrics
                result['canonical_metrics']=await canonical_metrics(record,canonical_mapping)
            result['physical_outcome'] = record['physical_outcome']
            # RAGAS AGA evaluates the conversation, not electrical truth. Never
            # silently change an official metric using custom hardware checks.
            result['unexpected_tools'] = record.get('unexpected_tools', [])
            write_json(folder / f'{cid}.json', result)
            print(cid, {k:v['status'] for k,v in result['metrics'].items()})
    finally:
        await scorer.llm.close()
    report(manifest, root, tag)


def report(manifest, root, tag='baseline'):
    if not tag or Path(tag).name != tag or tag in ('.', '..'):
        raise ValueError('Score tag must be one directory name')
    root = Path(root)
    folder = root / 'scores' / tag
    folder.mkdir(parents=True, exist_ok=True)
    rows, summary, canonical_rows = [], {}, []
    for case in manifest['cases']:
        cid = case['case_id']
        row = {'case_id':cid, 'group':case['group'], 'capture_status':'NOT_RUN', 'physical_outcome':'NOT_RUN',
               'exact_calls_match':None, 'acceptance_pass':False}
        path = root / cid / 'capture.json'
        capture = checked_capture(path, manifest) if path.exists() else None
        result_path = folder / f'{cid}.json'
        result = read(result_path) if result_path.exists() else None
        if result and result.get('canonical_metrics'):
            canonical_rows.append({'case_id':cid, **result['canonical_metrics']})
        if result and (not capture or result['capture_sha256'] != capture['record_sha256']):
            raise ValueError('Stale score differs from capture')
        if capture:
            row.update(capture_status=capture['status'], physical_outcome=capture.get('physical_outcome', 'NOT_APPLICABLE'),
                       exact_calls_match=capture.get('exact_calls_match'))
        for metric in METRICS:
            item = result['metrics'].get(metric, {'status':'NOT_SCORED','score':None}) if result else {'status':'NOT_SCORED','score':None}
            row[metric] = item.get('score')
            row[metric + '_status'] = item['status']
            row[metric + '_reason'] = item.get('reason', '')
        if result and capture:
            acceptable = all(row[m+'_status'] == 'SCORED' and row[m] == 1 for m in METRICS if row[m+'_status'] != 'N/A')
            row['acceptance_pass'] = (acceptable and row['exact_calls_match'] is True
                and capture['status'] == 'CAPTURED' and (not case['requires_live_rpc'] or row['physical_outcome'] == 'PASS'))
        rows.append(row)
    for group in ('ALL', *dict.fromkeys(c['group'] for c in manifest['cases'])):
        subset = [r for r in rows if group == 'ALL' or r['group'] == group]
        summary[group] = {'total':len(subset), 'captured':sum(r['capture_status'] in ('CAPTURED','POLICY_FAILURE') for r in subset),
                          'physical_pass':sum(r['physical_outcome'] == 'PASS' for r in subset), 'metrics':{}}
        for metric in METRICS:
            values = [r[metric] for r in subset if r[metric + '_status'] == 'SCORED']
            summary[group]['metrics'][metric] = {'mean':mean(values) if values else None,
                'scored':len(values), 'coverage':len(values)/len(subset),
                'status_counts':{s:sum(r[metric+'_status']==s for r in subset) for s in sorted({r[metric+'_status'] for r in subset})}}
    write_json(folder / 'report.json', {'summary':summary, 'cases':rows})
    if canonical_rows:
        write_json(folder / 'canonical-report.json', {'raw_report':'report.json',
            'semantics':'Official RAGAS formulas on independently reviewed symmetric input projection',
            'cases':canonical_rows})
    with (folder / 'report.csv').open('w', encoding='utf-8-sig', newline='') as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return summary
