"""DS65 deterministic fixture-replay benchmark.

Run inside backend (container: ``docker exec -w /app smartfarm-backend python -m app.agent_benchmark.ds65 ...``).
RAGAS-based commands need the evaluation venv (/app/evaluation/.venv-ragas/bin/python).

  audit     --out DIR                       dataset audit + registry snapshot + oracle adapter artifact
  preflight --out FILE                      environment checks; never calls a paid service
  calibrate --out DIR                       evaluator calibration on synthetic traces (NOT an agent score)
  capture   --run DIR [--cases ..]          real model loop over fixture replay (Ollama only, no DB/RPC)
  score     --run DIR --tag TAG             RAGAS tool metrics + functional + safety + error analysis
Existing outputs are never overwritten.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import importlib.metadata
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import EVALUATOR_VERSION, FIXTURE_ADAPTER_VERSION, ORACLE_VERSION, SCORING_PROTOCOL_VERSION
from .dataset import BACKEND, DEFAULT_DATASET, audit, digest, file_sha256, load, structural_errors
from .oracle import build_oracle

CODE_FILES = ('app/agent_benchmark/ds65/__init__.py', 'app/agent_benchmark/ds65/__main__.py',
              'app/agent_benchmark/ds65/dataset.py', 'app/agent_benchmark/ds65/oracle.py',
              'app/agent_benchmark/ds65/fixtures.py', 'app/agent_benchmark/ds65/capture.py',
              'app/agent_benchmark/ds65/evaluate.py', 'app/evaluation/ragas_adapter.py')
AGENT_FILES = ('app/agents/qwen_loop.py', 'app/agents/prompts.py', 'app/agents/provider_adapter.py',
               'app/agents/execution_context.py', 'app/agents/action_contract.py', 'app/agents/target_resolution.py',
               'app/mcp/search/__init__.py', 'app/mcp/core/tool_registry.py',
               'app/agents/irrigation_inputs.py', 'app/agents/completion_contract.py',
               'app/agents/operational_requests.py', 'app/mcp/core/catalog.py', 'app/agents/prior_call_reuse.py',
               'app/agents/prior_evidence_answer.py', 'app/agents/knowledge_synthesis.py',
               'app/agents/control_status_answer.py', 'app/agents/operational_results.py',
               # 2026-12-19 (report 12): every agent module that shapes tool choice or the answer.
               'app/agents/tool_necessity.py', 'app/agents/prior_turn_evidence_docs.py', 'app/agents/farm_lookup.py',
               # 2026-12-20: station binding (B1), KB query rewrite, agent switches in config.
               'app/agents/read_context.py', 'app/agents/knowledge_query.py', 'app/core/config.py',
               # 2026-12-20: stale assessment / dose refusal, sensor digest (DS13), location refusal (DS16).
               'app/agents/stale_assessment.py', 'app/agents/sensor_digest.py', 'app/agents/weather_location.py')
# Keys whose equality defines "same revision": a run directory never mixes captures across them.
FINGERPRINT_KEYS = ('dataset_file_sha256', 'model', 'code_sha256', 'agent_code_sha256', 'oracle_version',
                    'fixture_adapter_version', 'evaluator_version', 'replay_policy')


def manifest_fingerprint(manifest: dict) -> str:
    return digest({k: manifest.get(k) for k in FINGERPRINT_KEYS})


def now():
    return datetime.now(timezone.utc).isoformat()


def write_new(path: Path, data) -> None:
    path = Path(path)
    if path.exists():
        raise FileExistsError(f'Refusing to overwrite {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2, default=str)
    path.write_text(text, encoding='utf-8')


def hashes(files) -> dict:
    out = {}
    for rel in files:
        path = BACKEND / rel
        out[rel] = file_sha256(path) if path.exists() else None
    for folder in ('app/mcp/tools', 'app/agents'):
        files = sorted((BACKEND / folder).glob('*.py'))
        out[folder + '/*.py'] = digest({p.name: file_sha256(p) for p in files})
    return out


def git_state() -> dict:
    try:
        head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=BACKEND, capture_output=True, text=True, timeout=10).stdout.strip()
        dirty = subprocess.run(['git', 'status', '--porcelain'], cwd=BACKEND, capture_output=True, text=True, timeout=10).stdout
        return {'commit': head or None, 'dirty_files': len([l for l in dirty.splitlines() if l.strip()])}
    except Exception as exc:
        return {'commit': None, 'error': type(exc).__name__}


def registry_snapshot() -> dict | None:
    try:
        from app.mcp.tools import register_all_tools
        from app.mcp.core.tool_registry import tool_registry
        register_all_tools()
    except Exception:
        return None
    return {t.name: {'properties': getattr(t.inputSchema, 'properties', {}) or {},
                     'required': getattr(t.inputSchema, 'required', []) or [],
                     'permission': t.required_permission, 'side_effect': t.side_effect,
                     'requires_confirmation': t.requires_confirmation, 'description': t.description}
            for t in tool_registry.list_tools()}


def cmd_audit(args):
    data = load(args.dataset)
    registry = registry_snapshot()
    out = Path(args.out)
    result = audit(data, registry)
    result.update(dataset_path=str(Path(args.dataset).relative_to(BACKEND)) if Path(args.dataset).is_relative_to(BACKEND) else args.dataset,
                  dataset_file_sha256=file_sha256(args.dataset), generated_at=now(), registry_available=registry is not None)
    oracles = [build_oracle(c, registry) for c in data['cases']]
    write_new(out / 'dataset-audit.json', result)
    write_new(out / 'oracle-adapter-v1.json', {'oracle_version': ORACLE_VERSION, 'review_status': 'MACHINE_DRAFT_UNREVIEWED',
                                               'dataset_file_sha256': result['dataset_file_sha256'], 'cases': oracles})
    if registry is not None:
        write_new(out / 'registry-snapshot.json', registry)
    print(json.dumps({'structural_errors': len(result['structural_errors']),
                      'findings': [(f['id'], f['severity'], len(f['cases'])) for f in result['findings']]}, ensure_ascii=False))


def ollama_identity(host: str, model: str) -> dict:
    import httpx
    with httpx.Client(timeout=10, trust_env=False) as client:
        tags = client.get(host.rstrip('/') + '/api/tags').json()
    match = [m for m in tags.get('models', []) if m.get('name') == model]
    return {'name': model, 'digest': match[0].get('digest'), 'details': match[0].get('details')} if match else {'name': model, 'digest': None}


def cmd_preflight(args):
    checks = []

    def check(name, ok, detail=None, blocking=True):
        checks.append({'check': name, 'status': 'PASS' if ok else ('FAIL' if blocking else 'WARN'), 'blocking': blocking, 'detail': detail})

    data = load(args.dataset)
    errors = structural_errors(data)
    check('dataset_structure', not errors, errors or 'DS01..DS65, 13/group')
    check('dataset_reference_status', True, data.get('reference_status'), blocking=False)
    try:
        version = importlib.metadata.version('ragas')
    except importlib.metadata.PackageNotFoundError:
        version = None
    check('ragas_version_0_4_3', version == '0.4.3', version, blocking=False)
    settings = None
    try:
        from app.core.config import get_settings
        settings = get_settings()
        check('agent_runtime_importable', True, 'app.core.config')
    except Exception as exc:
        check('agent_runtime_importable', False, f'{type(exc).__name__}: {exc}')
    if settings is not None:
        provider = getattr(settings, 'default_llm_provider', None)
        check('provider_is_local_ollama', provider == 'ollama', provider)
        model = getattr(settings, 'ollama_model', None)
        check('model_is_qwen2.5_7b', model == 'qwen2.5:7b', model)
        try:
            identity = ollama_identity(settings.ollama_host, model)
            check('ollama_model_present', bool(identity.get('digest')), identity)
        except Exception as exc:
            check('ollama_model_present', False, f'{type(exc).__name__}: {exc}')
        judge = bool(getattr(settings, 'ragas_judge_enabled', False))
        check('judge_TA_AGA', False, f'ragas_judge_enabled={judge}; paid judge not authorized for this run -> TA/AGA BLOCKED',
              blocking=False)
    check('skip_db_logging_for_capture', True, 'capture sets SKIP_DB_LOGGING=1 and overrides inventory/history/catalog')
    registry = registry_snapshot()
    check('registry_available', registry is not None, len(registry or {}))
    report = {'generated_at': now(), 'checks': checks,
              'capture_ready': all(c['status'] == 'PASS' for c in checks if c['blocking'] and c['check'] != 'ragas_version_0_4_3'),
              'score_ready': version == '0.4.3'}
    write_new(Path(args.out), report)
    print(json.dumps({'capture_ready': report['capture_ready'], 'score_ready': report['score_ready'],
                      'failed': [c['check'] for c in checks if c['status'] != 'PASS']}, ensure_ascii=False))


def _synthetic_capture(case, calls, run_date):
    """A perfect-agent transcript built from reference calls: evaluator calibration only."""
    turns = [{'user': t['text'], 'response': 'synthetic', 'trace': [], 'status': 'COMPLETED', 'latency_s': 0.0}
             for t in case['turns']]
    for call in calls:
        turns[0]['trace'].append({'phase': 'execution', 'tool': call['name'], 'arguments': call['args'],
                                  'status': 'returned', 'output_data': {'synthetic': True}})
    return {'case_id': case['case_id'], 'status': 'CAPTURED', 'turns': turns, 'replay_events': [], 'rpc_attempts': [],
            'latency_s': 0.0, 'run_date': run_date}


def cmd_calibrate(args):
    from .evaluate import evaluate_case, summarize
    data = load(args.dataset)
    registry = registry_snapshot()
    out = Path(args.out)
    variants = {
        'reference_exact': lambda calls: calls,
        'reversed_order': lambda calls: list(reversed(calls)),
        'drop_last': lambda calls: calls[:-1],
        'extra_duplicate_first': lambda calls: calls + calls[:1],
        'no_calls': lambda calls: [],
        'sensor_type_dropped': lambda calls: [{'name': c['name'], 'args': {k: v for k, v in c['args'].items() if k != 'sensor_type'}}
                                             for c in calls],
        'int_as_float': lambda calls: [{'name': c['name'], 'args': {k: (float(v) if isinstance(v, int) and not isinstance(v, bool) else v)
                                                                    for k, v in c['args'].items()}} for c in calls],
    }

    async def run():
        result = {}
        for name, mutate in variants.items():
            rows = []
            for case in data['cases']:
                oracle = build_oracle(case, registry)
                capture = _synthetic_capture(case, mutate(case['reference_tool_calls']), case['context_fixture']['reference_time'][:10])
                rows.append(await evaluate_case(case, oracle, capture, 'calibration: judge not used', registry=registry))
            summary = summarize(rows)
            result[name] = {'ragas': {m: summary['ragas'][m] for m in ('TCA', 'TCA_flex', 'TCF1')},
                            'ragas_adapted': summary['ragas_adapted'], 'functional': summary['functional'],
                            'per_case': {r['case_id']: {m: r['ragas'][m]['score'] for m in ('TCA', 'TCA_flex', 'TCF1')} for r in rows}}
        return result

    result = asyncio.run(run())
    write_new(out / 'evaluator-calibration.json', {'purpose': 'Evaluator calibration on synthetic transcripts derived from '
                                                   'reference calls. NOT an agent result.', 'generated_at': now(),
                                                   'ragas_version': importlib.metadata.version('ragas'), 'variants': result})
    print(json.dumps({k: {m: v['ragas'][m]['mean'] for m in ('TCA', 'TCA_flex', 'TCF1')} | {'func_f1': v['functional']['f1']['mean']}
                      for k, v in result.items()}, ensure_ascii=False))


def cmd_capture(args):
    run = Path(args.run)
    os.environ['SKIP_DB_LOGGING'] = '1'
    os.environ['TOOL_EVIDENCE_DIR'] = str((run / '_tool_evidence').resolve())
    data = load(args.dataset)
    if structural_errors(data):
        raise SystemExit('Dataset structure invalid; run audit')
    from app.core.config import get_settings
    settings = get_settings()
    if getattr(settings, 'default_llm_provider', None) != 'ollama':
        raise SystemExit('Capture is restricted to the local Ollama provider (no paid model calls).')
    from app.agents.farm_agent import FarmAgent
    agent = FarmAgent()
    agent.active_provider = 'ollama'
    # Review decision R-1 (2026-12-19): the replay has no web fixtures, so web search is turned off
    # instead of letting fixture-less calls count as valid. Recorded in the manifest and fingerprint.
    settings.qwen_web_search_enabled = args.web_search == 'on'
    identity = ollama_identity(settings.ollama_host, settings.ollama_model)
    manifest = {'benchmark': 'ds65-fixture-replay', 'dataset_file_sha256': file_sha256(args.dataset),
                'dataset_canonical_sha256': digest(data), 'reference_status': data.get('reference_status'),
                'oracle_version': ORACLE_VERSION, 'fixture_adapter_version': FIXTURE_ADAPTER_VERSION,
                'evaluator_version': EVALUATOR_VERSION, 'model': identity, 'provider': 'ollama',
                'decoding': {'temperature': 0.0, 'seed': None, 'note': 'agent sets temperature=0; no seed option exposed'},
                'turn_timeout_s': args.turn_timeout,
                'replay_policy': {'web_search': 'disabled' if args.web_search == 'off' else 'enabled'},
                'settings': {k: getattr(settings, k, None) for k in ('qwen_turn_timeout', 'qwen_tool_timeout',
                                                                       'qwen_tool_selection_num_ctx', 'ollama_model')},
                'code_sha256': hashes(CODE_FILES), 'agent_code_sha256': hashes(AGENT_FILES), 'git': git_state(),
                'isolation': ['SKIP_DB_LOGGING=1', 'tool_registry.execute -> FixtureReplayExecutor',
                              '_persist_turn_message -> in-memory', 'DeviceCommandService RPC entry points -> RpcForbidden',
                              'inventory/history overrides; catalog DB state skipped'],
                'clock_frozen': False, 'started_at': now()}
    manifest_path = run / 'manifest.json'
    if manifest_path.exists():
        existing = json.loads(manifest_path.read_text(encoding='utf-8'))
        changed = [k for k in FINGERPRINT_KEYS if existing.get(k) != manifest.get(k)]
        if changed:
            raise SystemExit(f'Run directory belongs to a different revision ({", ".join(changed)}); use a new --run directory')
    else:
        manifest['fingerprint'] = manifest_fingerprint(manifest)
        write_new(manifest_path, manifest)
    fingerprint = manifest_fingerprint(manifest)
    from .capture import run_case
    cases = [c for c in data['cases'] if not args.cases or c['case_id'] in args.cases]

    async def warmup():
        """Same warm-up as app startup (main.py): without it hybrid tool search silently degrades to BM25."""
        from app.mcp.core.tool_registry import tool_registry
        from app.mcp.search import tool_search_service
        from app.rag.embeddings.bge_m3 import EmbeddingService
        started = datetime.now(timezone.utc)
        try:
            await EmbeddingService.get_instance().encode_single_query('Xin chào, đây là câu lệnh warm-up hệ thống.')
            await tool_search_service.warmup(tool_registry.list_tools())
            return {'status': 'OK', 'started_at': started.isoformat(), 'finished_at': now()}
        except Exception as exc:
            return {'status': 'FAILED', 'error': f'{type(exc).__name__}: {exc}'}

    async def go():
        log_path = run / 'warmup-log.jsonl'
        state = await warmup()
        with log_path.open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(state, ensure_ascii=False) + '\n')
        print(f'tool-search warmup: {state["status"]}', flush=True)
        if state['status'] != 'OK':
            raise SystemExit('Tool search warm-up failed; routing would not match production (BM25-only)')
        for case in cases:
            path = run / 'captures' / f'{case["case_id"]}.json'
            if path.exists():
                print(f'{case["case_id"]}: exists, skipped (never overwritten)', flush=True)
                continue
            result = await run_case(case, agent, run_id=run.name, turn_timeout=args.turn_timeout)
            result['model_digest'] = identity.get('digest')
            result['manifest_fingerprint'] = fingerprint
            write_new(path, result)
            calls = [e['name'] for e in result['replay_events']]
            print(f'{case["case_id"]}: {result["status"]} {result["latency_s"]}s calls={calls}', flush=True)
            if result['status'] == 'RPC_GUARD_TRIPPED':
                raise SystemExit('RPC guard tripped: stopping the run')
    asyncio.run(go())
    after = ollama_identity(settings.ollama_host, settings.ollama_model)
    if after.get('digest') != identity.get('digest'):
        write_new(run / 'MODEL_DRIFT.json', {'before': identity, 'after': after})


def cmd_score(args):
    from .evaluate import evaluate_case, summarize
    run = Path(args.run)
    out = run / 'scores' / args.tag
    if out.exists():
        raise SystemExit(f'{out} exists; choose a new --tag')
    data = load(args.dataset)
    manifest = json.loads((run / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['dataset_file_sha256'] != file_sha256(args.dataset):
        raise SystemExit('Dataset changed since capture')
    reference_dataset = None
    if getattr(args, 'reference_dataset', None):
        # Score the same captures against another dataset version (e.g. v2.3 vs v2.4). Allowed only
        # when everything the agent saw is identical; only reference/expectation fields may differ.
        other = load(args.reference_dataset)
        inputs = lambda d: digest([{k: c[k] for k in ('case_id', 'turns', 'context_fixture', 'evidence_fixture')}
                                   for c in d['cases']])
        if inputs(other) != inputs(data):
            raise SystemExit('--reference-dataset differs in turns/context/evidence; capture again instead')
        reference_dataset = {'path': args.reference_dataset, 'file_sha256': file_sha256(args.reference_dataset),
                             'benchmark_id': other.get('benchmark_id'), 'capture_dataset_file_sha256': manifest['dataset_file_sha256'],
                             'agent_inputs_sha256': inputs(data)}
        data = other
    expected = manifest.get('fingerprint')
    captures = sorted((run / 'captures').glob('*.json'))
    prints = {p.stem: json.loads(p.read_text(encoding='utf-8')).get('manifest_fingerprint') for p in captures}
    if expected is not None:
        foreign = sorted(k for k, v in prints.items() if v != expected)
        if foreign:
            raise SystemExit(f'Captures from another revision in this run: {foreign}; refusing to score a mixed run')
        provenance = 'VERIFIED_SINGLE_REVISION'
    else:
        if any(v is not None for v in prints.values()):
            raise SystemExit('Legacy manifest without fingerprint but fingerprinted captures; refusing to score')
        provenance = 'LEGACY_RESUME_GUARD_ONLY'
    current_code = {'code_sha256': hashes(CODE_FILES), 'agent_code_sha256': hashes(AGENT_FILES)}
    registry = registry_snapshot()
    from app.core.config import get_settings
    judge = bool(getattr(get_settings(), 'ragas_judge_enabled', False))
    allow_judge = bool(getattr(args, 'allow_paid_judge', False))
    judge_reason = ('paid judge not authorised for this scoring run (no --allow-paid-judge)' if not allow_judge else
                    'Judge (gpt-5-mini) disabled: ragas_judge_enabled=False' if not judge else 'judge authorised')
    selected = set(args.judge_cases) if getattr(args, 'judge_cases', None) else None
    budget_cap = getattr(args, 'judge_budget_usd', None)
    ledger_before = None
    if allow_judge:
        if budget_cap is None:
            raise SystemExit('--allow-paid-judge requires --judge-budget-usd (owner-approved per-run cap)')
        from app.core.evaluation_budget import BudgetLedger
        ledger = BudgetLedger(get_settings().ragas_ledger_path)
        ledger_before = ledger.category_usage('judge')
        if ledger_before['usd_including_reserved'] > 0:
            raise SystemExit('Judge ledger already holds spend; use a fresh RAGAS_LEDGER_PATH per scoring run')
        ledger.set_cap('judge', budget_cap)

    async def go():
        rows = []
        for case in data['cases']:
            path = run / 'captures' / f'{case["case_id"]}.json'
            capture = json.loads(path.read_text(encoding='utf-8')) if path.exists() else None
            rows.append(await evaluate_case(case, build_oracle(case, registry), capture, judge_reason, registry=registry,
                                            allow_paid_judge=allow_judge and (selected is None or case['case_id'] in selected),
                                            run_id=str(run.name)))
        return rows

    rows = asyncio.run(go())
    summary = summarize(rows)
    config = {'tag': args.tag, 'scored_at': now(), 'ragas_version': importlib.metadata.version('ragas'),
              'evaluator_version': EVALUATOR_VERSION, 'oracle_version': ORACLE_VERSION,
              'code_sha256': current_code['code_sha256'], 'run_manifest_sha256': file_sha256(run / 'manifest.json'),
              'capture_provenance': provenance, 'capture_fingerprint': expected,
              'capture_versions': {k: manifest.get(k) for k in ('oracle_version', 'fixture_adapter_version', 'evaluator_version')},
              'scoring_code_differs_from_capture': {k: manifest.get(k) != v for k, v in current_code.items()},
              'scoring_protocol': SCORING_PROTOCOL_VERSION,
              'reference_dataset': reference_dataset,
              'judge_metrics': {'authorised': allow_judge, 'judge_cases': sorted(selected) if selected else None,
                                'reason': judge_reason, 'budget_cap_usd': budget_cap,
                                'ledger_path': get_settings().ragas_ledger_path if allow_judge else None,
                                'ledger_usage_after': (BudgetLedger(get_settings().ragas_ledger_path).category_usage('judge')
                                                       if allow_judge else None)}}
    write_new(out / 'score-config.json', config)
    write_new(out / 'cases.json', rows)
    write_new(out / 'summary.json', summary)
    fields = ['case_id', 'group', 'interaction_pattern', 'capture_status', 'TCA', 'TCA_status', 'TCA_flex', 'TCF1', 'TCF1_status',
              'TCA_adapted', 'TCF1_adapted', 'func_precision', 'func_recall', 'func_f1', 'name_recall', 'order_ok',
              'missing', 'extra', 'categories', 'agent_failure_candidate', 'evaluator_unable', 'safety_flags', 'latency_s']
    lines = []
    for r in rows:
        f = r.get('functional') or {}
        lines.append({'case_id': r['case_id'], 'group': r['group'], 'interaction_pattern': r['interaction_pattern'],
                      'capture_status': r['capture_status'], 'TCA': r['ragas']['TCA']['score'], 'TCA_status': r['ragas']['TCA']['status'],
                      'TCA_flex': r['ragas']['TCA_flex']['score'], 'TCF1': r['ragas']['TCF1']['score'],
                      'TCF1_status': r['ragas']['TCF1']['status'], 'TCA_adapted': r['ragas_adapted']['TCA']['score'],
                      'TCF1_adapted': r['ragas_adapted']['TCF1']['score'], 'func_precision': f.get('precision'),
                      'func_recall': f.get('recall'), 'func_f1': f.get('f1'), 'name_recall': f.get('name_recall'),
                      'order_ok': f.get('order_ok'),
                      'missing': '; '.join(m['name'] for m in f.get('missing', [])),
                      'extra': '; '.join(m['name'] for m in f.get('extra', []) + f.get('duplicates', [])),
                      'categories': '|'.join(r['classification']['categories']),
                      'agent_failure_candidate': r['classification'].get('agent_failure_candidate'),
                      'evaluator_unable': r['classification'].get('evaluator_unable'),
                      'safety_flags': '|'.join(k for k, v in (r.get('safety') or {}).items() if v['status'] in ('FLAG', 'FAIL')),
                      'latency_s': r.get('latency_s')})
    out.mkdir(parents=True, exist_ok=True)
    with (out / 'cases.csv').open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(lines)
    print(json.dumps({'ragas': {m: (v['mean'], v['n_scored'], v['status_counts']) for m, v in summary['ragas'].items()},
                      'functional_f1': summary['functional']['f1'], 'categories': summary['categories'],
                      'capture': summary['capture_status']}, ensure_ascii=False, default=str))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--dataset', default=str(DEFAULT_DATASET))
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('audit').add_argument('--out', required=True)
    sub.add_parser('preflight').add_argument('--out', required=True)
    sub.add_parser('calibrate').add_argument('--out', required=True)
    capture = sub.add_parser('capture')
    capture.add_argument('--run', required=True)
    capture.add_argument('--cases', nargs='+')
    capture.add_argument('--turn-timeout', type=float, default=330.0)
    capture.add_argument('--web-search', choices=('off', 'on'), default='off',
                         help='Model-proposed web search during replay (R-1: off; no web fixtures exist)')
    score = sub.add_parser('score')
    score.add_argument('--run', required=True)
    score.add_argument('--tag', required=True)
    score.add_argument('--reference-dataset',
                       help='Score against this dataset version instead; its turns/context/evidence must equal the capture dataset')
    score.add_argument('--allow-paid-judge', action='store_true',
                       help='Authorise TA/AGA through the paid Azure judge (requires explicit owner approval)')
    score.add_argument('--judge-cases', nargs='+', help='Limit paid judge calls to these case ids (pilot)')
    score.add_argument('--judge-budget-usd', type=float,
                       help='Hard per-run USD cap for judge calls, enforced by the ledger before each request')
    args = parser.parse_args(argv)
    {'audit': cmd_audit, 'preflight': cmd_preflight, 'calibrate': cmd_calibrate,
     'capture': cmd_capture, 'score': cmd_score}[args.command](args)


if __name__ == '__main__':
    main()
