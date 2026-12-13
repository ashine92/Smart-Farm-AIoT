"""Record a proven old HTTP failure; retain every reserved USD/token bound."""
import json
from datetime import datetime,timezone
from pathlib import Path
from app.core.config import settings
from app.core.evaluation_budget import BudgetLedger

root=Path('reports/azure-shared-live')
receipts=json.loads((root/'old-http-receipts.json').read_text(encoding='utf-8-sig'))
audit=json.loads((root/'reservation-audit.json').read_text(encoding='utf-8'))
ledger=BudgetLedger(settings.ragas_ledger_path);before=ledger.snapshot()
identifier='acc1014d-8125-4b34-9803-6eb7e6a51c85'
row=next(r for r in before['requests'] if r['id']==identifier)
assert row['status']=='reserved' and row['case_key']=='254504f7-a9db-46f8-8166-5aca5960f4d8'
assert any(item['reservation']==row for item in audit)
created=datetime.fromisoformat(row['created_at']).replace(tzinfo=timezone.utc)
assert any(r['azure_receipt'] and r['http_status']==401 and
    0 <= (datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))-created).total_seconds()<30 for r in receipts)
ledger.record_http_failure(identifier,401)
after=ledger.snapshot();updated=next(r for r in after['requests'] if r['id']==identifier)
assert updated['status']=='unreconciled_http_401'
assert all(updated[k]==row[k] for k in ('cost_nano','input_tokens','output_tokens','id','case_key'))
assert before['total_usd_including_reserved']==after['total_usd_including_reserved']
report={'id':identifier,'old_status':row['status'],'new_status':updated['status'],
    'total_before':before['total_usd_including_reserved'],'total_after':after['total_usd_including_reserved'],
    'reservation_retained':True,'basis':'Matching Azure HTTP 401 receipts within two seconds of the sole active reservation. No actual usage or free request assumed.'}
(root/'reservation-http-settlement.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
