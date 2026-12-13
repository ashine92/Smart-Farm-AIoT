"""Read-only final workbook/JSON reconciliation; no API calls."""
import json
import math
from pathlib import Path
from openpyxl import load_workbook

p=Path('backend/storage/agent65/ag01-65-final-20261213')
root=Path('backend/storage/agent65/ag41-65-qwen25-7b-20261213/run-40k-backoff-01')
read=lambda path:json.loads(path.read_text(encoding='utf-8'))
old=read(p/'before-ta-aga-100k/AG01-AG65-results.json')
new=read(p/'AG01-AG65-results.json')
for a,b in zip(old['cases'],new['cases']):
    if a['case_id'] not in ('AG51','AG65'):
        assert a==b, a['case_id']
    else:
        for field in ('captured_transcript','model_digest_before','model_digest_after','response','query','actual_tool_calls','reference_tool_calls','reference_goal','reference_topics'):
            assert a.get(field)==b.get(field),(a['case_id'],field)
        for m in ('TCA','TCF1'):
            assert a['metrics'][m]==b['metrics'][m]
        assert all(b['metrics'][m]['status']=='SCORED' for m in ('TA','AGA'))
before=read(root/'ta-aga-100k-selection.json')['budget_before']
after=read(root/'scores/ta-aga-100k/verification.json')['budget_after']
prior={r['id'] for r in before['requests']}
requests=[r for r in after['requests'] if r['id'] not in prior]
assert requests and all(r['category']=='judge' and r['case_key'].endswith((':AG51',':AG65')) for r in requests)
base=read(root/'scores/baseline/manifest.json')
current=read(root/'scores/ta-aga-100k/manifest.json')
assert base['code_sha256']['evaluation_budget.py']==current['code_sha256']['evaluation_budget.py']
assert current['metrics']==['TA','AGA'] and current['judge_input_token_cap']==100000
assert read(root/'scores/ta-aga-100k/verification.json')['captures_unchanged']
w=load_workbook(p/'AG01-AG65-results.xlsx',data_only=True)
for r,c in enumerate(new['cases'],7):
    assert w['Diem'].cell(r,2).value==c['case_id']
    for m,col in zip(('TA','TCA','TCF1','AGA'),(4,6,8,10)):
        value=w['Diem'].cell(r,col).value
        expected=c['metrics'][m]['score']
        assert (value is None and expected is None) or math.isclose(value,expected,abs_tol=1e-12)
for r,m in enumerate(('TA','TCA','TCF1','AGA'),7):
    assert w['Tong hop'].cell(r,3).value==new['summary'][m]['scored_count']
    assert math.isclose(w['Tong hop'].cell(r,5).value,new['summary'][m]['mean'],abs_tol=1e-12)
for cell,key in [('E13','actual_usage_cost_usd'),('E14','unreconciled_reserved_usd')]:
    assert math.isclose(w['Tong hop'][cell].value,new['summary'][key],abs_tol=1e-12)
result={'pass':True,'unchanged_other_cases':63,'new_agent_requests':0,'budget_code_unchanged':True,
        'captures_unchanged':True,'new_judge_http_attempts':len(requests),'summary':new['summary'],
        'incremental_cost_usd':new['summary']['actual_usage_cost_usd']-old['summary']['actual_usage_cost_usd'],
        'incremental_unreconciled_usd':new['summary']['unreconciled_reserved_usd']-old['summary']['unreconciled_reserved_usd']}
(p/'verification-100k.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(result,ensure_ascii=False))
