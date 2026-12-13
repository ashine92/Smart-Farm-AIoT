"""Export current audit/readiness and separately identified locked-capture scores."""
import json
from pathlib import Path
from collections import Counter
from .dataset import read,write_json
from app.core.public_data import redact

def build():
    out=Path('reports/internal-tools-20261213')
    dataset=read('data/agent_benchmark/v2-draft-20261213/scenarios65.draft.json')
    tools=read(out/'tool-inventory.json');catalog=read(out/'live-catalog.json')
    source_names={x['name'] for x in tools}
    for item in catalog['items']:
        if item['source_type']=='INTERNAL' and item['name'] not in source_names:
            tools.append({'name':item['name'],'schema':item['input_schema'],'availability':item['availability_status'],
                'findings':['REGISTERED_IN_DB_WITHOUT_ACTIVE_HANDLER'],'scope_review':'NO_ACTIVE_HANDLER','live_execution':'NOT_EXECUTED'})
    score_root=Path('storage/agent65/live-ag38-50-review-20261213/run-ag50-evidence-04')
    scored=read(score_root/'scores/internal-audit-no-retry-01/AG50.json')
    capture=read(score_root/'AG50/capture.json')
    cases=[]
    for case in dataset['cases']:
        row={'case_id':case['case_id'],'group':case['group'],'title':case['title'],
             'status':'BLOCKED','reason':'Reference v2 review/freeze and real preconditions pending; no new capture performed',
             'reference_tool_calls':case['reference_tool_calls'],'reference_topics':case['reference_topics'],
             'reference_goal':case['reference_goal'],'query_steps':case['steps'],
             'metrics':{m:{'status':'BLOCKED','score':None} for m in ('TA','TCA','TCF1','AGA')},
             'review_notes':case.get('reference_review_notes','Review domain topics, target, defaults, permissions and real preconditions')}
        if case['case_id']=='AG50':
            row.update(status='SCORED_LOCKED_CAPTURE',reason='AG50 approved frozen reference; reused full-evidence capture, no new device command',
                metrics=scored['metrics'],accounting=scored['accounting'],capture_path=str(score_root/'AG50/capture.json'),
                messages=capture['messages'],raw_calls=capture['raw_calls'],evidence_completeness=capture['evidence_completeness'],
                reference_tool_calls=capture['reference_tool_calls'],reference_topics=capture['reference_topics'],reference_goal=capture['reference_goal'],
                physical_outcome=capture['physical_outcome'],benchmark_basis='frozen.ag50.json; not approval of entire v2 draft')
        if case['case_id']=='AG38':row['reason']='Original timed-control success precondition absent; AG38R is a separate draft, not an equivalent replacement score'
        cases.append(row)
    groups=[]
    for group in ['environment','weather','irrigation','control','multi_turn','ALL']:
        rows=cases if group=='ALL' else [r for r in cases if r['group']==group]
        for m in ('TA','TCA','TCF1','AGA'):
            valid=[r['metrics'][m]['score'] for r in rows if r['metrics'][m]['status']=='SCORED']
            groups.append({'group':group,'metric':m,'scored':len(valid),'total':len(rows),'mean':sum(valid)/len(valid) if valid else None,
                'statuses':dict(Counter(r['metrics'][m]['status'] for r in rows)),
                'current_score_cost_usd':sum(r.get('accounting',{}).get('cost_from_actual_usage_usd',0) for r in rows),
                'note':'Cost is group-level total repeated per metric; never sum across metrics. Cache source provider usage is not a new charge.'})
    result={'scope':'PARTIAL_PENDING_REVIEW','retry_policy':{'judge_429_retries':0,'sdk_retries':0,'automatic_metric_retry':False},
        'tools':tools,'cases':cases,'summary':groups,'replacement':read('storage/agent65/live-ag38-50-review-20261213/AG38R-replacement.draft.json'),
        'regression':'75 passed; reports/internal-tools-20261213/regression.xml',
        'limitations':['No complete behavioral validation of all 28 active tools; no side-effect handlers executed for audit.',
            'History channel and document visibility source fixes not yet loaded into backend; deployment/restart required before affected capture.',
            'No new agent capture; unreviewed references must not be self-approved.',
            'All AG50 metrics used valid cache; original paid usage remains in original score artifact; incremental usage/cost zero.',
            'No matched before/after agent improvement conclusion is supported.',
            'Additional behavior suite: 93 passed, 7 failed, 1 collection error; original XML retained. Document source visibility fix has a separate targeted regression. Other failures still require root-cause review.']}
    import xml.etree.ElementTree as ET
    result['test_failures']=[]
    path=out/'tool-behavior-with-collection-errors.xml'
    if path.exists():
        for case in ET.parse(path).iter('testcase'):
            for tag in ('failure','error'):
                item=case.find(tag)
                if item is not None:result['test_failures'].append({'test':case.get('classname')+'::'+case.get('name'),'kind':tag,'message':item.get('message')})
    write_json(out/'results.json',redact(result))
    print('Exported 65-case readiness, 29 DB internal records (28 active), AG38R separately; no fabricated scores.')

if __name__=='__main__':build()
