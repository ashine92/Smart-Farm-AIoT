"""Offline accounting plumbing only. Fake metric values are never benchmark data."""
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import pytest

pytest.importorskip('ragas')


@pytest.mark.asyncio
@pytest.mark.parametrize('selected', [None, ['TA', 'AGA']])
async def test_score_accounts_only_current_case_and_preserves_receipts(tmp_path, monkeypatch, selected):
    import app.evaluation.ragas_adapter as adapter
    import app.core.evaluation_clients as clients
    from app.agent_benchmark.dataset import digest, read, write_json
    from app.agent_benchmark.scoring import METRICS, score
    from app.core.evaluation_budget import BudgetLedger
    from app.mcp.core.context import current_tool_context

    pricing={'verification':'retail_ceiling_user_approved','subscription':'offline-test',
        'model':'gpt-5-mini','version':'test','deployment':'test-mini','type':'test',
        'region':'test','verified_at':'2026-12-13T00:00:00Z','source':'offline unit test',
        'input_per_million':0.25,'output_per_million':2}
    settings=NS(ragas_judge_model='gpt-5-mini',ragas_judge_enabled=True,
        ragas_azure_deployment='test-mini',ragas_azure_endpoint='https://offline.invalid',
        ragas_ledger_path=str(tmp_path/'budget.sqlite3'))
    references={'reference_tool_calls':[],'reference_topics':['offline'],'reference_goal':'offline'}
    case={'case_id':'AG01','group':'environment','requires_live_rpc':False,**references}
    manifest={'manifest_sha256':'offline','cases':[case]}
    root=tmp_path/'run'
    write_json(root/'manifest.json',manifest)
    write_json(root/'model.json',{'name':'qwen2.5:7b','digest':'offline'})
    capture={'case_id':'AG01','run_id':'run','provider':'ollama','status':'CAPTURED',
        'manifest_sha256':'offline','model_digest_before':'offline','model_digest_after':'offline',
        'physical_outcome':'NOT_APPLICABLE','exact_calls_match':True,**references}
    capture['record_sha256']=digest(capture)
    write_json(root/'AG01/capture.json',capture)

    class OfflineScorer:
        def __init__(self, settings, *, metric_names, cache_context):
            assert tuple(metric_names)==tuple(selected or METRICS) and cache_context['manifest_sha256']=='offline'
            self.metric_names=metric_names
            self.ledger=BudgetLedger(settings.ragas_ledger_path)
            self.llm=NS(calls=[],close=AsyncMock())

        async def score(self, record):
            assert current_tool_context.get().conversation_id=='run:AG01'
            usage={'prompt_tokens':100,'completion_tokens':20,
                   'prompt_tokens_details':{'cached_tokens':0},
                   'completion_tokens_details':{'reasoning_tokens':5}}
            for key in ('run:AG01','foreign-case'):
                request=self.ledger.reserve('judge',100,20,pricing,case_key=key)
                self.ledger.reconcile(request,usage,pricing)
            self.llm.calls.append({'model':'gpt-5-mini-test','usage':usage})
            return {'metrics':{m:{'status':'SCORED','score':1.0} for m in self.metric_names}}

    monkeypatch.setattr(adapter,'RagasScorer',OfflineScorer)
    monkeypatch.setattr(clients,'load_pricing',lambda *args:pricing)
    await score(manifest,root,settings,['AG01'],metric_names=selected)
    result=read(root/'scores/baseline/AG01.json')
    assert set(result['metrics'])==set(selected or METRICS)
    assert current_tool_context.get() is None
    assert len(result['accounting']['requests'])==1
    assert result['accounting']['requests'][0]['case_key']=='run:AG01'
    assert result['accounting']['usage_actual']=={'input_tokens':100,'output_tokens':20,'cached_tokens':0,'reasoning_tokens':5}
    assert result['accounting']['cost_from_actual_usage_usd']==pytest.approx(0.000065)
    assert result['accounting']['unreconciled_reserved_usd']==0
    assert result['judge_receipts'][0]['model']=='gpt-5-mini-test'
