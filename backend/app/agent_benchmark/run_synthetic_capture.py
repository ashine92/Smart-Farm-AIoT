"""One attempt per case for the user-authorized exploratory read-only suite.

No implicit retry. A failed case remains inspectable and the next case starts.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import httpx

from .dataset import checked_manifest, write_json
from .runner import capture


def main(manifest_path: Path, run: Path, token_path: Path):
    manifest=checked_manifest(manifest_path)
    if manifest.get('evaluation_scope')!='exploratory_read_only_synthetic_inputs':
        raise ValueError('This runner only accepts the synthetic read-only scope')
    if any(c['requires_live_rpc'] or any(x['name']=='device.control' for x in c['reference_tool_calls'])
           or any(step['kind']=='interaction' for step in c['steps']) for c in manifest['cases']):
        raise ValueError('Read-only suite must have no control tool or UI interaction')
    token=token_path.read_text(encoding='utf-8').strip()
    if not token:
        raise ValueError('Missing token in RAM transfer')
    with httpx.Client(base_url=manifest['api_base']+'/',timeout=10,trust_env=False,follow_redirects=False,
                      headers={'Authorization':'Bearer '+token}) as client:
        response=client.get('farms')
        if response.status_code!=200:
            raise ValueError(f'Capture credential preflight returned HTTP {response.status_code}')
    os.environ['AGENT_BENCH_TOKEN']=token
    token_path.unlink()
    run.mkdir(parents=True,exist_ok=False)
    write_json(run/'capture-plan.json',{'scope':'exploratory_read_only_synthetic_inputs',
        'manifest_sha256':manifest['manifest_sha256'],
        'attempt_policy':'exactly one new API attempt per case; no automatic retries',
        'case_ids':[c['case_id'] for c in manifest['cases']]})
    statuses=[]
    try:
        for case in manifest['cases']:
            cid=case['case_id']
            print(f'{cid}: starting read-only API capture',flush=True)
            try:
                capture(manifest,run,[cid],live_rpc=False)
                status=json.loads((run/cid/'capture.json').read_text(encoding='utf-8'))['status']
                statuses.append({'case_id':cid,'status':status})
            except Exception as exc:
                status='CAPTURE_ERROR'
                path=run/cid/'capture.json'
                if path.exists():
                    status=json.loads(path.read_text(encoding='utf-8')).get('status',status)
                statuses.append({'case_id':cid,'status':status,'error_type':type(exc).__name__})
                print(f'{cid}: {status} ({type(exc).__name__})',flush=True)
            write_json(run/'capture-progress.json',{'cases':statuses})
    finally:
        os.environ.pop('AGENT_BENCH_TOKEN',None)
    return statuses


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--manifest',type=Path,required=True)
    parser.add_argument('--run',type=Path,required=True)
    parser.add_argument('--token-file',type=Path,default=Path('/dev/shm/ag01-bench-token'))
    args=parser.parse_args();main(args.manifest,args.run,args.token_file)
