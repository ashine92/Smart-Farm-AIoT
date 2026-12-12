"""One explicitly authorized, accounted Azure greeting probe; no business tools."""
import asyncio,json,time
from pathlib import Path
from types import SimpleNamespace
from semantic_kernel.contents.chat_history import ChatHistory
from app.core.config import settings
from app.core.evaluation_budget import BudgetLedger
from app.core.evaluation_clients import azure_task_client
from app.agents.provider_adapter import AzureDecisionAdapter
from app.agents.qwen_loop import StructuredSettings

async def main():
    if not settings.evaluation_budget_enabled:raise RuntimeError('EXISTING_LEDGER_REQUIRED')
    ledger=BudgetLedger(settings.ragas_ledger_path);before=ledger.snapshot()
    if before['total_usd_including_reserved']>=9.9:raise RuntimeError('TARGET_BUDGET_RESERVE_REQUIRED')
    history=ChatHistory(system_message='Reply to the greeting in Vietnamese as JSON {"greeting":"..."}. No farm status, business data, tools or reasoning.')
    history.add_user_message('xin chào')
    schema={'type':'object','properties':{'greeting':{'type':'string'}},'required':['greeting'],'additionalProperties':False}
    client=azure_task_client(settings);started=time.monotonic();result=None;response=None;error=None
    try:
        response=await asyncio.wait_for(AzureDecisionAdapter(SimpleNamespace(client=client),settings).complete(history,
            StructuredSettings(format=schema,options={'num_predict':512,'num_ctx':8192})),settings.qwen_tool_selection_timeout)
        result=json.loads(response.content)
        assert set(result)=={'greeting'} and isinstance(result['greeting'],str) and result['greeting'].strip()
    except Exception as exc:
        error={'type':type(exc).__name__,'http_status':getattr(exc,'status_code',None)}
        body=getattr(exc,'body',None)
        if isinstance(body,dict):error['vendor_code']=body.get('code') or (body.get('error') or {}).get('code')
    finally:await client.close()
    after=ledger.snapshot()
    report={'provider':'azure','model':settings.azure_openai_model,'query':'xin chào','result':result,'error':error,
        'status':'success' if result else 'blocked',
        'seconds':round(time.monotonic()-started,3),'token_usage':response.inner_content if response else None,
        'ledger_before':before['total_usd_including_reserved'],'ledger_after':after['total_usd_including_reserved'],
        'request_delta':len(after['requests'])-len(before['requests']),
        'scope':'Separate real Azure adapter probe. Shared Chat greeting remains direct with zero tool/model calls. No global provider switch.'}
    root=Path('reports/azure-shared-live');root.mkdir(exist_ok=True)
    (root/'greeting-probe.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True))

if __name__=='__main__':asyncio.run(main())
