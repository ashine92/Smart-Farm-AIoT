"""Continue the frozen KB35 benchmark with exactly KB02 through KB35.

One capture and one four-metric scoring pass per case, no automatic reruns.
Two judge workflows may overlap; local retrieval/generation stays serialized.
"""
import argparse
import asyncio
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace as NS

from scripts.ragas_kb35 import METRICS,capture,preflight,read,save,score,verify

CASES = tuple(f'KB{i:02}' for i in range(2,36))


def aggregate(root):
    manifest=read(root/'run.json')
    rows=[]
    for cid in CASES:
        folder=root/cid
        cap=read(folder/'capture.json') if (folder/'capture.json').exists() else {}
        scored=read(folder/'scores.json') if (folder/'scores.json').exists() else {}
        state=read(folder/'state.json') if (folder/'state.json').exists() else {'status':'PENDING'}
        row={'case_id':cid,'status':state['status'],'query':cap.get('query'),
             'retrieved_contexts':cap.get('retrieved_contexts',[]),'documents':cap.get('documents',[]),
             'response':cap.get('response'),'model_requested':cap.get('model_requested',manifest['model']),
             'model_returned':cap.get('model_returned'),'model_digest':cap.get('model_digest'),
             'model_digest_after':cap.get('model_digest_after'),'qwen_usage':cap.get('usage'),
             'metrics':scored.get('metrics',{m:{'status':state['status'],'score':None} for m in METRICS}),
             'judge_receipts':scored.get('judge_receipts',[]),'accounting':scored.get('accounting'),
             'errors':[*cap.get('errors',[]),*scored.get('errors',[]),*state.get('errors',[])],
             'artifact_dir':str(folder)}
        rows.append(row)
    completed=[r for r in rows if r['status'] not in {'PENDING','CAPTURING','SCORING'}]
    summary={'requested':34,'finished':len(completed),'fully_scored':sum(
        all(r['metrics'][m].get('status')=='SCORED' for m in METRICS) for r in completed),
        'cost_from_actual_usage_usd':sum((r.get('accounting') or {}).get('cost_from_actual_usage_usd',0) for r in rows),
        'unreconciled_reserved_usd':sum((r.get('accounting') or {}).get('unreconciled_reserved_usd',0) for r in rows)}
    for metric in METRICS:
        vals=[r['metrics'][metric]['score'] for r in rows if r['metrics'][metric].get('status')=='SCORED']
        summary[metric]={'scored_count':len(vals),'mean':sum(vals)/len(vals) if vals else None}
    result={'run':manifest,'summary':summary,'cases':rows}
    save(root/'results.json',result)
    return result


async def main(args):
    from app.core.config import get_settings
    from app.core.database import engine
    settings=get_settings().model_copy(update={'ragas_judge_enabled':True})
    args.run_dir.mkdir(parents=True,exist_ok=False)
    save(args.run_dir/'run.json',{'case_ids':list(CASES),'model':args.model,'judge_model':'gpt-5-mini',
        'created_at':datetime.now(timezone.utc).isoformat(),'dataset':str(args.dataset),
        'top_k':args.top_k,'web_fallback':False,'capture_retries':0,'judge_workflows':2,
        'reference_in_generation_prompt':False,'previous_KB01_run':'reports/ragas-kb01-qwen25-7b-20261213-0123'})
    def case_args(cid):
        return NS(dataset=args.dataset,run_dir=args.run_dir/cid,case_id=cid,model=args.model,
                  top_k=args.top_k,enable_judge=True)
    first=case_args('KB02')
    base=await preflight(first,settings)
    if base['capture_blockers'] or base['judge_blockers']:
        for cid in CASES:
            folder=args.run_dir/cid;folder.mkdir(exist_ok=True)
            save(folder/'state.json',{'status':'BLOCKED','errors':[
                {'reason':reason} for reason in [*base['capture_blockers'],*base['judge_blockers']]]})
        aggregate(args.run_dir)
        await engine.dispose()
        return
    semaphore=asyncio.Semaphore(2)
    capture_lock=asyncio.Lock()
    async def run_case(cid):
        cfg=case_args(cid)
        cfg.run_dir.mkdir(exist_ok=True)
        info={**base,'case_ids':[cid],'run_id':args.run_dir.name+'-'+cid}
        save(cfg.run_dir/'preflight.json',info)
        async with semaphore:
            try:
                async with capture_lock:
                    save(cfg.run_dir/'state.json',{'status':'CAPTURING'})
                    cap=await capture(cfg,settings)
                if cap['status']!='CAPTURED':
                    save(cfg.run_dir/'state.json',{'status':'CAPTURE_ERROR'})
                    return
                save(cfg.run_dir/'state.json',{'status':'SCORING'})
                scored=await score(cfg,settings)
                await verify(cfg,settings)
                good=all(scored['metrics'][m]['status']=='SCORED' for m in METRICS)
                save(cfg.run_dir/'state.json',{'status':'SCORED' if good else 'PARTIAL_OR_ERROR'})
            except Exception as exc:
                save(cfg.run_dir/'state.json',{'status':'ERROR','errors':[{'type':type(exc).__name__,
                    'reason':str(exc) if isinstance(exc,ValueError) else 'See case artifacts; no score invented'}]})
            finally:
                result=aggregate(args.run_dir)
                print('BATCH_PROGRESS '+str(result['summary']),flush=True)
    try:
        await asyncio.gather(*(run_case(cid) for cid in CASES))
    finally:
        aggregate(args.run_dir)
        await engine.dispose()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',required=True)
    parser.add_argument('--run-dir',type=Path,required=True)
    parser.add_argument('--dataset',type=Path,default=Path('data/kb35.json'))
    parser.add_argument('--top-k',type=int,choices=range(1,11),default=3)
    asyncio.run(main(parser.parse_args()))
