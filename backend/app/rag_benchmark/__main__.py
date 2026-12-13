"""Run from backend: python -m app.rag_benchmark --help."""
import argparse
import asyncio
import json
from pathlib import Path
import re

from .dataset import DEFAULT_DATASET, ROOT, GROUPS, load_dataset, digest, write_json


def parser():
    root = argparse.ArgumentParser(description='KB35: knowledge.search -> Qwen2.5:1.5b -> four RAGAS metrics')
    root.add_argument('--dataset', type=Path, default=DEFAULT_DATASET)
    root.add_argument('--source-root', type=Path, default=ROOT)
    commands = root.add_subparsers(dest='command', required=True)
    commands.add_parser('validate', help='Offline source hashes, quotes, group counts; no services/model calls')
    for command in ('preflight', 'capture'):
        sub = commands.add_parser(command)
        sub.add_argument('--username', required=True, help='Existing active user with kb.view')
        sub.add_argument('--ollama-url', default=None)
        sub.add_argument('--top-k', type=int, default=3)
        sub.add_argument('--num-ctx', type=int, default=16384)
        sub.add_argument('--num-predict', type=int, default=1024)
        sub.add_argument('--timeout', type=float, default=180)
        sub.add_argument('--seed', type=int, default=42)
        if command == 'capture':
            sub.add_argument('--run-dir', required=True, type=Path)
            sub.add_argument('--cases', nargs='+', help='Optional explicit case IDs for a smoke run; same run can resume all cases')
    for command in ('score', 'report'):
        sub = commands.add_parser(command)
        sub.add_argument('--run-dir', required=True, type=Path)
        sub.add_argument('--score-tag', default='baseline')
        if command == 'score':
            sub.add_argument('--cases', nargs='+')
    return root


async def live(args, data):
    from app.core.config import get_settings
    from app.core.database import close_db
    from .runtime import approved_snapshot, LiveRuntime
    from .pipeline import capture
    settings = get_settings()
    if not (1 <= args.top_k <= 10 and args.num_ctx > args.num_predict > 0 and args.timeout > 0):
        raise ValueError('Invalid retrieval/generation limits')
    config = {'model': 'qwen2.5:1.5b', 'ollama_url': args.ollama_url or settings.ollama_host,
              'top_k': args.top_k, 'num_ctx': args.num_ctx, 'num_predict': args.num_predict,
              'timeout': args.timeout, 'seed': args.seed, 'temperature': 0}
    runtime = None
    try:
        snapshot = await approved_snapshot(data, args.username)
        runtime = LiveRuntime(settings, snapshot, config)
        snapshot.update(await runtime.model_snapshot())
        if args.command == 'preflight':
            print(json.dumps(snapshot, ensure_ascii=False, indent=2))
        else:
            manifest = await capture(data, config, snapshot, args.run_dir, runtime.search, runtime.generate,
                                     case_ids=set(args.cases) if args.cases else None)
            try:
                after = await approved_snapshot(data, args.username)
                after.update(await runtime.model_snapshot())
                stable = digest(after) == digest(snapshot)
            except Exception:
                stable = False
            write_json(args.run_dir / 'postflight.json', {'capture_identity': manifest['identity'], 'stable': stable})
            if not stable:
                raise ValueError('Corpus/model changed or postflight failed; inspect captures and use a new run directory')
    finally:
        if runtime:
            await runtime.close()
        await close_db()


def main(argv=None):
    args = parser().parse_args(argv)
    data = load_dataset(args.dataset, source_root=args.source_root)
    if getattr(args, 'cases', None) and set(args.cases) - {c['case_id'] for c in data['cases']}:
        raise ValueError('Unknown case ID')
    if hasattr(args, 'score_tag') and not re.fullmatch(r'[A-Za-z0-9_-]+', args.score_tag):
        raise ValueError('score-tag must contain only letters, digits, _ or -')
    if args.command == 'validate':
        print(json.dumps({'cases': len(data['cases']), 'groups': GROUPS, 'source_integrity': 'OK',
                          'reference_status': data['reference_status']}, ensure_ascii=False, indent=2))
    elif args.command in {'preflight', 'capture'}:
        asyncio.run(live(args, data))
    elif args.command == 'score':
        from app.core.config import get_settings
        from .scoring import score_run
        asyncio.run(score_run(data, args.run_dir, get_settings(), tag=args.score_tag,
                              case_ids=set(args.cases) if args.cases else None))
    elif args.command == 'report':
        from .scoring import report
        result = report(data, args.run_dir, tag=args.score_tag)
        print(json.dumps(result['overall'], ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, FileNotFoundError) as error:
        raise SystemExit(str(error)) from None
