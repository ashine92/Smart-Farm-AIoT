"""Rescore existing AG01-AG08 captures at 40k. Never calls the farm agent."""
import asyncio
import argparse
from pathlib import Path

from app.agent_benchmark.dataset import checked_manifest, read, write_json
from app.agent_benchmark.scoring import score
from app.core.config import get_settings

ROOT=Path('storage/agent65/ag01-20-qwen25-7b-20261213/run-20k-01')
CASES=[f'AG{i:02}' for i in range(1,9)]
TAG='input40k'


async def main():
    global TAG,CASES
    parser=argparse.ArgumentParser()
    parser.add_argument('--tag',default=TAG)
    parser.add_argument('--cases',nargs='+',default=CASES)
    parser.add_argument('--429-retries',dest='retries',type=int,choices=range(4),default=0)
    args=parser.parse_args()
    TAG,CASES=args.tag,args.cases
    if any(c not in [f'AG{i:02}' for i in range(1,9)] for c in CASES):raise ValueError('Only AG01-AG08 captures allowed')
    if (ROOT/'scores'/TAG).exists():raise ValueError('Refuse to repeat a scoring attempt')
    manifest=checked_manifest(ROOT/'frozen.json')
    settings=get_settings().model_copy(update={'ragas_judge_enabled':True,'ragas_judge_input_token_cap':40000,'ragas_judge_429_retries':args.retries})
    await score(manifest,ROOT,settings,CASES,TAG)
    previous=read(ROOT/'AG01-AG20-results.json')
    rows=[]
    for cid in CASES:
        result=read(ROOT/'scores'/TAG/(cid+'.json'))
        old=next(c for c in previous['cases'] if c['case_id']==cid)
        if any(result['metrics'][m]['score']!=old['metrics'][m]['score'] for m in ('TCA','TCF1')):
            raise ValueError('Deterministic metric changed unexpectedly: '+cid)
        rows.append({'case_id':cid,'query':old['query'],'response':old.get('response'),
            'actual_tool_calls':old['actual_tool_calls'],'reference_tool_calls':old['reference_tool_calls'],
            'metrics':result['metrics'],'accounting':result['accounting'],'judge_receipts':result['judge_receipts'],
            'capture_reused':True,'artifact_dir':str(ROOT/cid)})
    summary={'cases':len(rows),'new_agent_requests':0,
        'fully_scored':sum(all(v['status']=='SCORED' for v in r['metrics'].values()) for r in rows),
        'cost_from_actual_usage_usd':sum(r['accounting']['cost_from_actual_usage_usd'] for r in rows),
        'unreconciled_reserved_usd':sum(r['accounting']['unreconciled_reserved_usd'] for r in rows)}
    write_json(ROOT/'scores'/TAG/'AG01-AG08-results.json',{'judge_input_token_cap':40000,'summary':summary,'cases':rows})
    print(summary,flush=True)


if __name__=='__main__':asyncio.run(main())
