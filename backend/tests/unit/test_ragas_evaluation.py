"""Run only in the evaluation venv; real RAGAS algorithms, no paid API."""
import json
from types import SimpleNamespace as NS
import pytest

pytest.importorskip("ragas")
from ragas import MultiTurnSample
from ragas.messages import HumanMessage, AIMessage, ToolCall
from ragas.metrics import ToolCallAccuracy, ToolCallF1
from app.evaluation.ragas_adapter import RagasScorer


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
