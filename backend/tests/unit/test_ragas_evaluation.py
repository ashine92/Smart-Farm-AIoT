"""Run only in the evaluation venv; real RAGAS algorithms, no paid API."""
import json
import asyncio
from types import SimpleNamespace as NS
import pytest

pytest.importorskip("ragas")
from ragas import MultiTurnSample
from ragas.messages import HumanMessage, AIMessage, ToolCall
from ragas.metrics import ToolCallAccuracy, ToolCallF1
from app.evaluation.ragas_adapter import RagasScorer, samples


def test_retry_after_exponential_and_jitter_are_bounded(monkeypatch):
    from app.evaluation.ragas_adapter import retry_429_delay
    from app.core.evaluation_budget import BudgetBlocked
    monkeypatch.setattr('app.evaluation.ragas_adapter.random.uniform',lambda a,b:0.5)
    assert retry_429_delay({'Retry-After':'70'},0)==70.5
    assert retry_429_delay({'retry-after-ms':'45000'},0)==45.5
    assert retry_429_delay({},0)==15.5
    assert retry_429_delay({},2)==60.5
    with pytest.raises(BudgetBlocked):retry_429_delay({'retry-after':'1200'},0)


@pytest.mark.asyncio
async def test_judge_429_retry_honors_header_without_real_api(monkeypatch):
    import httpx
    from openai import RateLimitError
    from unittest.mock import AsyncMock
    from langchain_core.prompt_values import StringPromptValue
    from app.evaluation.ragas_adapter import AzureRagasJudge
    response=httpx.Response(429,headers={'Retry-After':'45'},request=httpx.Request('POST','https://offline.invalid'))
    error=RateLimitError('offline test',response=response,body=None)
    completion=NS(model='gpt-5-mini-test',id='offline',usage=None,
        choices=[NS(finish_reason='stop',message=NS(content='{}'))])
    create=AsyncMock(side_effect=[error,completion])
    judge=AzureRagasJudge(settings=NS(ragas_azure_deployment='test-mini',ragas_judge_429_retries=3),semaphore=asyncio.Semaphore(1))
    judge._client=NS(chat=NS(completions=NS(create=create)))
    sleep=AsyncMock()
    monkeypatch.setattr('app.evaluation.ragas_adapter.asyncio.sleep',sleep)
    monkeypatch.setattr('app.evaluation.ragas_adapter.random.uniform',lambda a,b:0)
    await judge.agenerate_text(StringPromptValue(text='offline'))
    assert create.await_count==2 and sum(c.args[0] for c in sleep.await_args_list)==45
    assert judge.retry_events[0]['retry_after']=='45'


@pytest.mark.asyncio
async def test_real_tool_metrics_arguments_order_and_empty_behavior():
    a = ToolCall(name="farm.get_info", args={"farm_id": "A"})
    b = ToolCall(name="database.query_sensors", args={"farm_id": "A"})
    def sample(actual, expected):
        return MultiTurnSample(user_input=[HumanMessage(content="test"), AIMessage(content="", tool_calls=actual)], reference_tool_calls=expected)
    tca, f1 = ToolCallAccuracy(strict_order=True), ToolCallF1()
    assert await tca.multi_turn_ascore(sample([a, b], [a, b])) == 1
    assert await f1.multi_turn_ascore(sample([a, b], [a, b])) == 1
    assert await tca.multi_turn_ascore(sample([b, a], [a, b])) == 0
    assert await f1.multi_turn_ascore(sample([b, a], [a, b])) == 1
    wrong = ToolCall(name=a.name, args={"farm_id": "B"})
    assert await tca.multi_turn_ascore(sample([wrong], [a])) == 0
    assert await f1.multi_turn_ascore(sample([wrong], [a])) == 0
    assert await tca.multi_turn_ascore(sample([], [])) == 1
    assert await f1.multi_turn_ascore(sample([], [])) == 0


def test_multiturn_projection_preserves_chronological_calls_and_tool_results():
    """Actual calls come from assistant trace entries, not ToolMessage results."""
    record = {
        "query": "read sensors", "response": "done",
        "reference_tool_calls": [{"name": "sensor.read", "args": {"station": "A"}}],
        "messages": [
            {"role": "user", "content": "read sensors"},
            {"role": "assistant", "content": "", "tool_calls":[{"name":"sensor.read","args":{"station":"A"}}]},
            {"role": "tool", "content": '{"station":"A","value":42}'},
            {"role": "assistant", "content": "done"},
        ],
    }
    _, sample = samples(record, redact_calls=False)
    assert [type(message).__name__ for message in sample.user_input] == [
        "HumanMessage", "AIMessage", "ToolMessage", "AIMessage"]
    assert [(call.name, call.args) for call in sample.user_input[1].tool_calls] == [
        ("sensor.read", {"station": "A"})]
    assert sample.user_input[2].content == '{"station":"A","value":42}'
    assert [(call.name, call.args) for call in sample.reference_tool_calls] == [
        ("sensor.read", {"station": "A"})]


@pytest.mark.asyncio
async def test_metric_wiring_no_api_for_deterministic_or_na_cache(tmp_path):
    settings = NS(ragas_ledger_path=str(tmp_path / "budget.db"), ragas_pricing_snapshot="",
        ragas_judge_concurrency=2, ragas_judge_model="gpt-5-mini", ragas_azure_deployment="mini")
    scorer = RagasScorer(settings)
    calls = []
    async def forbidden(*args, **kwargs):
        calls.append(1)
        raise AssertionError("No LLM should run")
    scorer.llm.agenerate_text = forbidden
    record = dict(case_id="test", run_id="unit", provider="ollama", query="query", response="clarify", reference_tool_calls=[],
        reference_topics=["nông nghiệp"], reference_goal="clarify", rag_applicable=False,
        messages=[{"role": "user", "content": "query"}, {"role": "assistant", "content": "clarify"}])
    result = await scorer.score(record)
    assert result["metrics"]["TCA"]["score"] == 1
    assert result["metrics"]["TCF1"]["status"] == "N/A"
    assert all(result["metrics"][m]["status"] == "N/A" for m in ("CP", "CR", "F", "RR"))
    assert result["metrics"]["TA"]["status"] == result["metrics"]["AGA"]["status"] == "BLOCKED"
    assert not calls
    result2 = await scorer.score(record)
    assert result2["metrics"]["TCA"]["cache_hit"] is True
    assert scorer.ledger.snapshot()["requests"] == []


@pytest.mark.asyncio
async def test_judge_identity_and_no_tool_kwargs():
    from app.evaluation.ragas_adapter import AzureRagasJudge
    from app.core.evaluation_budget import BudgetBlocked
    from langchain_core.prompt_values import StringPromptValue
    import asyncio
    from unittest.mock import AsyncMock
    create = AsyncMock(return_value=NS(model='gpt-5', choices=[NS(finish_reason='stop',message=NS(content='{}'))]))
    judge = AzureRagasJudge(settings=NS(ragas_azure_deployment='verified-mini'), semaphore=asyncio.Semaphore(2))
    judge._client = NS(chat=NS(completions=NS(create=create)))
    with pytest.raises(BudgetBlocked):await judge.agenerate_text(StringPromptValue(text='test rubric'))
    kwargs = create.await_args.kwargs
    assert kwargs['model'] == 'verified-mini'
    assert kwargs['max_completion_tokens'] == 4096
    assert kwargs['reasoning_effort'] == 'low'
    assert 'tools' not in kwargs and 'functions' not in kwargs


def test_kb01_scoring_selects_exactly_the_four_requested_metrics(tmp_path):
    settings=NS(ragas_ledger_path=str(tmp_path/'budget.db'),ragas_judge_concurrency=1)
    scorer=RagasScorer(settings,metric_names=('CP','CR','F','RR'))
    assert tuple(scorer.metrics)==('CP','CR','F','RR')
    with pytest.raises(ValueError):
        RagasScorer(settings,metric_names=('fake_metric',))


def test_agent_metric_selection_accepts_benchmark_context(tmp_path):
    from ragas.metrics import TopicAdherenceScore, AgentGoalAccuracyWithReference
    settings = NS(ragas_ledger_path=str(tmp_path/'budget.db'), ragas_judge_concurrency=1)
    scorer = RagasScorer(settings, metric_names=('TA','TCA','TCF1','AGA'),
                         cache_context={'manifest_sha256':'offline-review'})
    assert tuple(scorer.metrics) == ('TA','TCA','TCF1','AGA')
    assert isinstance(scorer.metrics['TA'], TopicAdherenceScore)
    assert isinstance(scorer.metrics['TCA'], ToolCallAccuracy)
    assert isinstance(scorer.metrics['TCF1'], ToolCallF1)
    assert isinstance(scorer.metrics['AGA'], AgentGoalAccuracyWithReference)


@pytest.mark.asyncio
async def test_cache_context_is_stable_isolated_and_compatible_without_api(tmp_path, monkeypatch):
    import app.evaluation.ragas_adapter as adapter
    settings = NS(ragas_ledger_path=str(tmp_path/'budget.db'), ragas_judge_concurrency=1,
                  ragas_judge_model='gpt-5-mini')
    record = dict(case_id='offline',run_id='offline',provider='ollama',query='Read soil moisture',
        response='Offline unit test', reference_tool_calls=[{'name':'database.query_sensors','args':{'hours':24}}],
        reference_topics=['Soil moisture'],reference_goal='Read soil moisture',messages=[
            {'role':'user','content':'Read soil moisture'},
            {'role':'assistant','content':'','tool_calls':[{'name':'database.query_sensors','args':{'hours':24}}]},
            {'role':'tool','content':'Offline unit test evidence'},
            {'role':'assistant','content':'Offline unit test'}])
    captured = []
    original = adapter.cache_key
    def observe(**kwargs):
        key = original(**kwargs)
        captured.append((key,kwargs['prompt_config']))
        return key
    monkeypatch.setattr(adapter,'cache_key',observe)
    async def forbidden(*args, **kwargs):
        pytest.fail('Offline cache test must not call an LLM/API')
    context = {'manifest':'v1','settings':{'seed':42,'temperature':0}}
    scorers = [RagasScorer(settings,metric_names=('TCA',)),
        RagasScorer(settings,metric_names=('TCA',),cache_context=context),
        RagasScorer(settings,metric_names=('TCA',),cache_context={'settings':{'temperature':0,'seed':42},'manifest':'v1'}),
        RagasScorer(settings,metric_names=('TCA',),cache_context={'manifest':'v2','settings':{'seed':42,'temperature':0}})]
    context['manifest'] = 'mutated-after-construction'
    results = []
    for scorer in scorers:
        scorer.llm.generate = forbidden
        scorer.llm.agenerate_text = forbidden
        results.append(await scorer.score(record))
    assert scorers[0].cache_context is None
    assert scorers[1].cache_context['manifest'] == 'v1'
    assert captured[1][0] == captured[2][0]
    assert captured[1][0] != captured[3][0]
    assert 'cache_context' not in captured[0][1]
    assert results[0]['metrics']['TCA']['score'] == 1
    assert results[1]['metrics']['TCA']['cache_hit'] is False
    assert results[2]['metrics']['TCA']['cache_hit'] is True
    assert results[3]['metrics']['TCA']['cache_hit'] is False
    assert scorers[0].ledger.snapshot()['requests'] == []
