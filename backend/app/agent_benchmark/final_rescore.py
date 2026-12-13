"""One-pass rescore of locked captures; no capture, RPC, or evidence reconstruction."""
import asyncio,json,hashlib,importlib.metadata
from collections import Counter
from pathlib import Path
from uuid import uuid4
from .dataset import read,write_json,checked_manifest
from .scoring import checked_capture,METRICS
from app.core.public_data import redact

ROOT=Path('reports/agent65-final-rescore-20261213')

async def main():
    from app.core.config import settings
    from app.evaluation.ragas_adapter import RagasScorer
    from app.core.evaluation_clients import load_pricing
    from app.mcp.core.context import ToolExecutionContext,current_tool_context
    from app.core.tool_evidence import load_result
    from app.evaluation.audit import scope
    if (ROOT/'results.json').exists():raise ValueError('Refuse to retry/overwrite final rescore')
    ROOT.mkdir(exist_ok=True,parents=True)
    dataset=read('data/agent_benchmark/v2-draft-20261213/scenarios65.draft.json')
    old={x['case_id']:x for x in read('storage/agent65/ag01-65-final-20261213/AG01-AG65-results.json')['cases']}
    items=read(ROOT/'capture-inventory.json')
    config={'run_id':'agent65-final-rescore-20261213','model':'qwen2.5:7b','judge':settings.ragas_judge_model,
        'deployment':settings.ragas_azure_deployment,'ragas':importlib.metadata.version('ragas'),
        'ledger':settings.ragas_ledger_path,'pricing':settings.ragas_pricing_snapshot,
        'input_cap':settings.ragas_judge_input_token_cap,'429_retries':settings.ragas_judge_429_retries,
        'concurrency':settings.ragas_judge_concurrency,'sdk_retries':0,'automatic_metric_retry':False,
        'gate':'Full validated receipts AND approved v2 reference required for TA/AGA',
        'source_sha256':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [Path(__file__),Path('app/evaluation/ragas_adapter.py'),Path('app/core/evaluation_budget.py')]}}
    assert config['ragas']=='0.4.3' and config['judge']=='gpt-5-mini' and config['429_retries']==0
    load_pricing(settings,'judge',settings.ragas_azure_deployment)
    write_json(ROOT/'manifest.json',config)
    scorer=RagasScorer(settings,metric_names=METRICS,cache_context=config)
    rows=[]
    try:
      for case in dataset['cases']:
        cid=case['case_id'];previous=old.get(cid,{})
        row={'case_id':cid,'group':case['group'],'title':case['title'],'status':'BLOCKED',
             'reason':'No complete locked capture; previous status: '+str(previous.get('capture_status',previous.get('status','NOT_RUN'))),
             'reference_basis':None,'metrics':{m:{'status':'BLOCKED','score':None,'reason':'No complete locked capture'} for m in METRICS}}
        candidates=[x for x in items if x.get('case')==cid and x.get('status')=='CAPTURED']
        candidates.sort(key=lambda x:(x.get('full',False),Path(x['path']).stat().st_mtime),reverse=True)
        if candidates:
          path=Path(candidates[0]['path'])
          try:
            manifest=checked_manifest(path.parent.parent/'manifest.json')
            record=checked_capture(path,manifest)
            receipts=record.get('evidence_completeness',[])
            verified=manifest.get('benchmark_version') and len(receipts)==len(record.get('raw_calls',[]))
            for receipt,call in zip(receipts,record.get('raw_calls',[])):
                full=load_result(receipt)
                verified=verified and receipt.get('completeness')=='full_redacted' and full['tool']==call['event']['tool'] and full['arguments']==call['event']['arguments']
            record['judge_evidence_complete']=bool(verified)
            token=current_tool_context.set(ToolExecutionContext(user_id=uuid4(),user_role='EVALUATOR',permissions=set(),conversation_id='final-rescore:'+cid))
            audit=scope.set({'folder':str(ROOT/'audit'),'case_id':cid})
            prior={r['id'] for r in scorer.ledger.snapshot()['requests']}
            try:result=await scorer.score(record)
            finally:scope.reset(audit);current_tool_context.reset(token)
            requests=[r for r in scorer.ledger.snapshot()['requests'] if r['id'] not in prior and r['category']=='judge']
            actual=[r for r in requests if r['status']=='actual']
            row.update(status='PROCESSED',reason=None,metrics=result['metrics'],capture_path=str(path),
                reference_basis='approved v2 frozen' if manifest.get('benchmark_version') else 'legacy frozen structural metrics only; not revalidated v2 reference',
                query=record['query'],messages=record['messages'],response=record.get('response'),
                raw_calls=record.get('raw_calls'),reference_tool_calls=record['reference_tool_calls'],
                reference_topics=record['reference_topics'],reference_goal=record['reference_goal'],
                evidence_completeness=receipts,judge_evidence_complete=bool(verified),
                physical_outcome=record.get('physical_outcome'),model_digest=record.get('model_digest_after'),
                accounting={'requests':requests,'usage_actual':{k:sum(r.get(k) or 0 for r in actual) for k in ('input_tokens','output_tokens','cached_tokens','reasoning_tokens')},
                    'cost_from_actual_usage_usd':sum(r['cost_nano'] for r in actual)/1e9,
                    'unreconciled_reserved_usd':sum(r['cost_nano'] for r in requests if r['status']!='actual')/1e9})
          except Exception as exc:
            row.update(status='ERROR',reason=type(exc).__name__,metrics={m:{'status':'ERROR','score':None,'reason':type(exc).__name__} for m in METRICS})
        rows.append(redact(row));write_json(ROOT/'cases'/f'{cid}.json',redact(row))
        print(cid,{m:v['status'] for m,v in row['metrics'].items()},flush=True)
    finally:await scorer.llm.close()
    summary=[]
    for group in ('environment','weather','irrigation','control','multi_turn','ALL'):
      selected=rows if group=='ALL' else [r for r in rows if r['group']==group]
      for metric in METRICS:
        scores=[r['metrics'][metric]['score'] for r in selected if r['metrics'][metric]['status']=='SCORED']
        summary.append({'group':group,'metric':metric,'scored':len(scores),'total':len(selected),'mean':sum(scores)/len(scores) if scores else None,
          'statuses':dict(Counter(r['metrics'][metric]['status'] for r in selected)),
          'current_score_cost_usd':sum(r.get('accounting',{}).get('cost_from_actual_usage_usd',0) for r in selected),
          'note':'Group cost repeated per metric; do not sum across metric rows. Legacy and approved-v2 references are separate bases.'})
    write_json(ROOT/'results.json',{'scope':'FINAL_LOCKED_CAPTURE_RESCORE_NOT_NEW_AGENT_EVALUATION','manifest':config,'cases':rows,'summary':summary,
      'replacement':read('storage/agent65/live-ag38-50-review-20261213/AG38R-replacement.draft.json'),'tools':[],
      'limitations':['No new capture or RPC; missing full output not reconstructed.','Only approved v2/full-evidence cases have judge metrics; legacy references only support separately labelled structural scores.','Metric failures retain null; no automatic retry.','Costs use actual provider usage and existing pricing, not invoice.','AG38R remains separate and unscored.']})

if __name__=='__main__':asyncio.run(main())
