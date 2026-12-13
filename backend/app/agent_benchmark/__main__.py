"""python -m app.agent_benchmark --help (run inside backend)."""
import argparse
import asyncio
import re
from pathlib import Path

from .dataset import DEFAULT_DATASET, checked_manifest, freeze, freeze_exploratory, read, validate, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', default=str(DEFAULT_DATASET))
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('validate')
    draft = commands.add_parser('draft-v2')
    draft.add_argument('--inventory', required=True)
    draft.add_argument('--out', required=True)
    template = commands.add_parser('profile-template')
    template.add_argument('--out', required=True)
    frozen = commands.add_parser('freeze')
    frozen.add_argument('--profile', required=True)
    frozen.add_argument('--out', required=True)
    exploratory = commands.add_parser('freeze-exploratory')
    exploratory.add_argument('--profile', required=True)
    exploratory.add_argument('--out', required=True)
    for name in ('capture', 'score', 'report'):
        sub = commands.add_parser(name)
        sub.add_argument('--manifest', required=True)
        sub.add_argument('--run', required=True)
        if name != 'report':
            sub.add_argument('--cases', nargs='+')
        if name == 'capture':
            sub.add_argument('--live-rpc', action='store_true')
        else:
            sub.add_argument('--tag', default='baseline')
            if name == 'score':sub.add_argument('--canonical-mapping')
    args = parser.parse_args()
    data = validate(read(args.dataset))
    if args.command == 'draft-v2':
        from .version2 import draft as make_draft
        target=Path(args.out)
        if target.exists():raise ValueError('Refuse to overwrite a draft or baseline')
        dataset,mapping=make_draft(data,read(args.inventory))
        write_json(target/'scenarios65.draft.json',dataset)
        write_json(target/'canonicalization.draft.json',mapping)
        print('Draft only: independent review required before freeze; no API/LLM/RPC called.')
        return
    if args.command == 'validate':
        print('65 scenarios valid; draft references require review against target tool schemas/inventory.')
        return
    if args.command == 'profile-template':
        keys = sorted(set(re.findall(r'\{\{(\w+)\}\}', __import__('json').dumps(data))))
        profile = {'api_base':'http://127.0.0.1:8000/api/v1', 'ollama_base':'http://127.0.0.1:11434',
                   'model':'qwen2.5:7b', 'reviewed_by':'', 'reviewed_at':'',
                   'bindings':{k:None for k in keys},
                   'cases':{c['case_id']:{'available':False, 'condition_evidence':'Chưa kiểm tra điều kiện thật.',
                                        'token_env':'AGENT_BENCH_TOKEN', 'before_probes':[], 'outcome_probes':[]} for c in data['cases']}}
        if data.get('benchmark_version'):
            profile.update(reference_review_status='DRAFT',review_record='')
        if Path(args.out).exists():
            raise ValueError('Refuse to overwrite an existing profile')
        write_json(args.out, profile)
        return
    if args.command == 'freeze':
        if Path(args.out).exists():
            raise ValueError('Refuse to overwrite frozen references')
        write_json(args.out, freeze(data, read(args.profile)))
        print('Frozen references; no API/LLM/RPC called.')
        return
    if args.command == 'freeze-exploratory':
        if Path(args.out).exists():
            raise ValueError('Refuse to overwrite a frozen exploratory manifest')
        write_json(args.out, freeze_exploratory(data, read(args.profile)))
        print('Frozen unreviewed synthetic read-only references; not an approved v2 benchmark.')
        return
    manifest = checked_manifest(args.manifest)
    if getattr(args, 'cases', None) and set(args.cases) - {c['case_id'] for c in manifest['cases']}:
        raise ValueError('Unknown case ID')
    if args.command == 'capture':
        from .runner import capture
        capture(manifest, args.run, args.cases, live_rpc=args.live_rpc)
    elif args.command == 'score':
        from app.core.config import settings
        from .scoring import score
        asyncio.run(score(manifest, args.run, settings, args.cases, args.tag,
                          canonical_mapping=read(args.canonical_mapping) if args.canonical_mapping else None))
    else:
        from .scoring import report
        print(report(manifest, args.run, args.tag))


if __name__ == '__main__':
    main()
