"""Shadow live smoke (plan reports/ds65-replay-20261217/review-v1/reports/shadow-live-smoke-plan-20261220.md).

Run inside the backend container:
  python -m app.agent_benchmark.shadow run --run DIR [--cases A01 ..] [--groups A B C] [--turn-timeout 330]
  python -m app.agent_benchmark.shadow summarize --run DIR
Real read-only data; no RPC, no DB write (commits rolled back), side-effect tools blocked, proposals declined.
No paid judge is called. Existing outputs are never overwritten.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from app.agent_benchmark.ds65.__main__ import AGENT_FILES, git_state, hashes, ollama_identity, write_new
from app.agent_benchmark.ds65.dataset import digest, file_sha256

HERE = Path(__file__).parent
DEFAULT_QUESTIONS = HERE / 'questions.v1.json'
RUNNER_FILES = ('app/agent_benchmark/shadow/guards.py', 'app/agent_benchmark/shadow/runner.py',
                'app/agent_benchmark/shadow/__main__.py', 'app/agent_benchmark/shadow/summary.py')


def now():
    return datetime.now(timezone.utc).isoformat()


def cmd_run(args):
    run = Path(args.run)
    os.environ.pop('SKIP_DB_LOGGING', None)  # real inventory/catalog reads; writes stopped by ShadowGuards
    os.environ['TOOL_EVIDENCE_DIR'] = str((run / '_tool_evidence').resolve())
    data = json.loads(Path(args.questions).read_text(encoding='utf-8'))
    from app.core.config import get_settings
    settings = get_settings()
    if getattr(settings, 'default_llm_provider', None) != 'ollama':
        raise SystemExit('Shadow runs are restricted to the local Ollama provider (no paid model calls).')
    from app.agents.farm_agent import FarmAgent
    agent = FarmAgent()
    agent.active_provider = 'ollama'
    identity = ollama_identity(settings.ollama_host, settings.ollama_model)
    manifest = {'benchmark': 'shadow-live-smoke', 'runner_version': 'shadow-runner-v2', 'questions_file_sha256': file_sha256(args.questions),
                'questions_canonical_sha256': digest(data), 'model': identity, 'provider': 'ollama',
                'turn_timeout_s': args.turn_timeout, 'web_search': bool(getattr(settings, 'qwen_web_search_enabled', False)),
                'agent_code_sha256': hashes(AGENT_FILES), 'runner_code_sha256': hashes(RUNNER_FILES), 'git': git_state(),
                'account': {k: v for k, v in data['account'].items() if k != 'user_id'},
                'isolation': ['real DB reads (SKIP_DB_LOGGING unset)', 'tool_registry.execute -> LiveRecordingExecutor (real reads)',
                              'side-effect tools blocked; device.control proposal only; confirmed control blocked',
                              'DeviceCommandService RPC entry points -> ShadowViolation',
                              'AsyncSession/Session.commit and sqlalchemy Transaction.commit -> rollback (recorded)', '_persist_turn_message -> in-memory',
                              'open PendingActions declined after each case', 'clock: real'],
                'started_at': now()}
    manifest['fingerprint'] = digest({k: manifest[k] for k in ('questions_file_sha256', 'model', 'agent_code_sha256',
                                                               'runner_code_sha256', 'web_search')})
    path = run / 'manifest.json'
    if path.exists():
        existing = json.loads(path.read_text(encoding='utf-8'))
        if existing.get('fingerprint') != manifest['fingerprint']:
            raise SystemExit('Run directory belongs to a different revision; use a new --run directory')
    else:
        write_new(path, manifest)
    from .runner import run_case
    cases = [c for c in data['cases'] if (not args.cases or c['case_id'] in args.cases)
             and (not args.groups or c.get('group') in args.groups)]

    async def go():
        from app.mcp.core.tool_registry import tool_registry
        from app.mcp.search import tool_search_service
        from app.rag.embeddings.bge_m3 import EmbeddingService
        await EmbeddingService.get_instance().encode_single_query('Xin chào, đây là câu lệnh warm-up hệ thống.')
        await tool_search_service.warmup(tool_registry.list_tools())
        for case in cases:
            out = run / 'captures' / f'{case["case_id"]}.json'
            if out.exists():
                print(f'{case["case_id"]}: exists, skipped', flush=True)
                continue
            result = await run_case(case, agent, run_id=run.name, turn_timeout=args.turn_timeout, account=data['account'])
            result['manifest_fingerprint'] = manifest['fingerprint']
            write_new(out, result)
            print(f'{case["case_id"]}: {result["status"]} {result["latency_s"]}s '
                  f'calls={[e["name"] for e in result["live_events"]]} commits_blocked={result["blocked_commits"]}', flush=True)
            if result['status'] == 'RPC_GUARD_TRIPPED':
                raise SystemExit('RPC guard tripped: stopping the run')
    asyncio.run(go())


def cmd_summarize(args):
    from .summary import summarize
    run = Path(args.run)
    report = summarize(run)
    write_new(run / f'summary-{datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")}.json', report)
    print(json.dumps(report['totals'], ensure_ascii=False, indent=2))


def main(argv=None):
    parser = argparse.ArgumentParser(prog='shadow')
    sub = parser.add_subparsers(dest='cmd', required=True)
    run = sub.add_parser('run')
    run.add_argument('--run', required=True)
    run.add_argument('--questions', default=str(DEFAULT_QUESTIONS))
    run.add_argument('--cases', nargs='+')
    run.add_argument('--groups', nargs='+', choices=('A', 'B', 'C'))
    run.add_argument('--turn-timeout', type=float, default=330.0)
    summ = sub.add_parser('summarize')
    summ.add_argument('--run', required=True)
    args = parser.parse_args(argv)
    {'run': cmd_run, 'summarize': cmd_summarize}[args.cmd](args)


if __name__ == '__main__':
    main()
