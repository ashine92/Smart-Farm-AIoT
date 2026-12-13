"""Summarize existing evidence only; no network, model or business execution."""
import json
from pathlib import Path

root=Path('reports')
sources={
    'user_list':'operational_17_qwen_last_verified.json',
    'user_detail':'operational_17_qwen_verified.json',
    'document':'operational_17_qwen_verified.json',
    'report':'operational_17_qwen_report_verified.json',
    'draft':'operational_17_qwen_corrected.json',
    'email':'operational_17_qwen_final.json',
    'notification':'operational_17_qwen_final.json',
}
summary={'scope':'Selected passing real Qwen runs against isolated fixture handlers; not production chat end-to-end. Earlier failures remain in source reports.',
         'real_hardware_rpc_sent':0,'real_emails_sent':0,'scenarios':[]}
for case,filename in sources.items():
    scenario=next(s for s in json.loads((root/filename).read_text())['scenarios'] if s['case']==case)
    spans=[{k:e[k] for k in ('phase','step','step_index','tool','tool_name','tool_call_id','duration_ms','ttft_ms','retrieval_query','query','stop_reason','status') if k in e}
           for e in scenario.get('trace',[]) if e.get('phase') in ('retrieval','model','execution','completion')]
    summary['scenarios'].append({k:scenario[k] for k in ('case','query','request_id','passed','stop_reason','model_calls','execution_count','total_ms')}|
        {'source_report':filename,'calls':scenario.get('calls',[]),'timeline':spans})
(root/'operational_17_evidence_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))
