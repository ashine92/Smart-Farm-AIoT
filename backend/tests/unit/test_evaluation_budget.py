import asyncio
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS

import httpx
import pytest

from app.core.evaluation_budget import BudgetBlocked, BudgetLedger, cache_key
from app.core.evaluation_clients import BudgetTransport, IncompleteOutput, azure_judge_client
from app.services.email_test_guard import EmailTestBlocked, finish_email, reserve_email


def price(model="gpt-5-mini", **overrides):
    return dict(model=model, version="2025-08-07", deployment="mini" if model.endswith("mini") else "gpt-5", type="GlobalStandard", region="japaneast", verified_at="2026-12-10", source="TEST-ONLY-NOT-AUTHORIZED-FOR-LIVE", subscription="TEST", verification="subscription_verified", input_per_million=1, output_per_million=2, **overrides)


def test_usage_reasoning_is_subset_and_resume_does_not_reset(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    identifier = ledger.reserve("judge", 100, 100, price())
    ledger.reconcile(identifier, dict(prompt_tokens=20, completion_tokens=30, prompt_tokens_details={"cached_tokens": 10}, completion_tokens_details={"reasoning_tokens": 25}), price())
    row = BudgetLedger(ledger.path).snapshot()["requests"][0]
    assert row["output_tokens"] == 30 and row["reasoning_tokens"] == 25
    assert row["cost_nano"] == 80_000
    with pytest.raises(BudgetBlocked):
        ledger.reconcile(identifier, dict(prompt_tokens=20, completion_tokens=30), price())


def test_atomic_reservations_race_and_group_token_caps(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    def attempt(_):
        try:
            return ledger.reserve("judge", 1_000_000, 1_000_000, price())
        except BudgetBlocked:
            return None
    with ThreadPoolExecutor(max_workers=12) as pool:
        ids = list(pool.map(attempt, range(12)))
    assert len([i for i in ids if i]) == 2
    assert ledger.snapshot()["total_usd_including_reserved"] == 6
    with pytest.raises(BudgetBlocked):
        ledger.reserve("task", 2_000_001, 0, price("gpt-5"))
    with pytest.raises(BudgetBlocked):
        ledger.reserve("audit", 0, 100_001, price("gpt-5"))


def test_unverified_pricing_and_unknown_categories_fail_closed(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    p = price(); p["verification"] = "retail_only"
    with pytest.raises(BudgetBlocked): ledger.reserve("task", 1, 1, p)
    with pytest.raises(BudgetBlocked): ledger.reserve("reserve", 1, 1, price())
    assert ledger.snapshot()["requests"] == []


def test_completed_http_failure_keeps_cost_and_allows_next_inflight(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    identifier = ledger.reserve("task", 100, 100, price("gpt-5"))
    before = ledger.snapshot()["total_usd_including_reserved"]
    ledger.record_http_failure(identifier, 401)
    assert ledger.snapshot()["total_usd_including_reserved"] == before
    assert ledger.snapshot()["requests"][0]["status"] == "unreconciled_http_401"
    assert ledger.reserve("task", 100, 100, price("gpt-5"))
    with pytest.raises(BudgetBlocked): ledger.reserve("task", 100, 100, price("gpt-5"))


def test_total_cap_includes_other_service_and_notices(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    with ledger.transaction() as db:
        db.execute("INSERT INTO requests(id,category,input_tokens,output_tokens,cost_nano,status,model,pricing_hash) VALUES('existing','other',0,0,19000000000,'actual','service','snapshot')")
    with pytest.raises(BudgetBlocked):
        ledger.reserve("judge", 1_000_000, 100_000, price())
    assert len(ledger.snapshot()["requests"]) == 1


def test_tool_case_cap_is_atomic_and_survives_resume(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    def call(_):
        try:return ledger.consume_business_tool("conversation")
        except BudgetBlocked:return None
    with ThreadPoolExecutor(max_workers=10) as pool:
        values = list(pool.map(call, range(10)))
    assert sorted(v for v in values if v) == [1,2,3,4,5]
    with pytest.raises(BudgetBlocked):BudgetLedger(ledger.path).consume_business_tool("conversation")
    assert ledger.consume_business_tool("other-conversation") == 1


def test_retry_and_case_limit_persist_across_resume(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    for _ in range(6):
        identifier = ledger.reserve("task", 20, 20, price("gpt-5"), "case")
        ledger.reconcile(identifier, dict(prompt_tokens=10, completion_tokens=10), price("gpt-5"))
    with pytest.raises(BudgetBlocked):
        BudgetLedger(ledger.path).reserve("task", 20, 20, price("gpt-5"), "case")
    assert len(ledger.snapshot()["requests"]) == 6


def test_cache_invalidation_and_invalid_scores(tmp_path):
    ledger = BudgetLedger(tmp_path / "ledger.db")
    args = dict(sample={"provider": "ollama", "response": "a"}, reference="ref", metric="f", model="gpt-5-mini", version="2025", prompt_config="v1", implementation="hash")
    key = cache_key(**args)
    ledger.cache_put(key, {"score": 0.9})
    assert ledger.cache_get(key)["score"] == 0.9
    for changed in ({"reference": "ref2"}, {"prompt_config": "v2"}, {"sample": {"provider": "azure", "response": "a"}}, {"implementation": "new"}):
        assert ledger.cache_get(cache_key(**(args | changed))) is None
    for invalid in (None, float("nan"), -1, 2):
        with pytest.raises(ValueError): ledger.cache_put(key, {"score": invalid})


def test_missing_judge_never_falls_back():
    with pytest.raises(BudgetBlocked):
        azure_judge_client(NS(ragas_judge_provider="azure", ragas_judge_model="gpt-5-mini", ragas_azure_deployment="", ragas_azure_endpoint=""))


@pytest.mark.asyncio
async def test_transport_timeout_retains_reserve_and_sdk_retry_is_not_free(tmp_path):
    import json
    path = tmp_path / "prices.json"; path.write_text(json.dumps({"judge": price()}))
    settings = NS(ragas_pricing_snapshot=str(path), ragas_ledger_path=str(tmp_path / "ledger.db"))
    calls = []
    async def fail(req):
        calls.append(1)
        raise httpx.ReadTimeout("test")
    async with httpx.AsyncClient(transport=BudgetTransport(settings, "judge", "mini", httpx.MockTransport(fail))) as client:
        for _ in range(2):
            with pytest.raises(httpx.ReadTimeout):
                await client.post("https://test.invalid/", json={"messages": [{"role": "user", "content": "test"}]})
        with pytest.raises(BudgetBlocked):
            await client.post("https://test.invalid/", json={"messages": []})
    rows = BudgetLedger(settings.ragas_ledger_path).snapshot()["requests"]
    assert len(calls) == len(rows) == 2 and all(r["status"] == "reserved" for r in rows)


@pytest.mark.asyncio
async def test_judge_tools_blocked_before_api_and_incomplete_billed(tmp_path):
    import json
    path = tmp_path / "prices.json"; path.write_text(json.dumps({"judge": price()}))
    settings = NS(ragas_pricing_snapshot=str(path), ragas_ledger_path=str(tmp_path / "ledger.db"))
    calls = []
    def response(req):
        calls.append(json.loads(req.content))
        return httpx.Response(200, json={"choices": [{"finish_reason": "length"}], "usage": {"prompt_tokens": 10, "completion_tokens": 20}})
    async with httpx.AsyncClient(transport=BudgetTransport(settings, "judge", "mini", httpx.MockTransport(response))) as client:
        with pytest.raises(BudgetBlocked):
            await client.post("https://test.invalid/", json={"tools": [{"name": "device.control"}]})
        with pytest.raises(IncompleteOutput):
            await client.post("https://test.invalid/", json={"messages": [], "max_tokens": 9000})
    assert len(calls) == 1 and calls[0]["max_completion_tokens"] == 4096
    assert calls[0]["reasoning_effort"] == "low"
    assert BudgetLedger(settings.ragas_ledger_path).snapshot()["requests"][0]["status"] == "actual"


@pytest.mark.asyncio
async def test_split_sse_incomplete_bills_usage_including_reasoning_once(tmp_path):
    import json
    path = tmp_path / "prices.json"; path.write_text(json.dumps({"judge": price()}))
    settings = NS(ragas_pricing_snapshot=str(path), ragas_ledger_path=str(tmp_path / "ledger.db"))
    class Stream(httpx.AsyncByteStream):
        async def __aiter__(self):
            raw = b'data: {"choices":[{"finish_reason":"length"}]}\n\n' + b'data: {"choices":[],"usage":{"prompt_tokens":10,"completion_tokens":20,"completion_tokens_details":{"reasoning_tokens":12}}}\n\ndata: [DONE]\n\n'
            for index in range(0, len(raw), 7):yield raw[index:index+7]
        async def aclose(self):pass
    def response(req):return httpx.Response(200, headers={"content-type":"text/event-stream"}, stream=Stream())
    async with httpx.AsyncClient(transport=BudgetTransport(settings, "judge", "mini", httpx.MockTransport(response))) as client:
        with pytest.raises(IncompleteOutput):
            await client.post("https://test.invalid/", json={"messages":[], "stream":True})
    row = BudgetLedger(settings.ragas_ledger_path).snapshot()["requests"][0]
    assert row["status"] == "actual"
    assert row["output_tokens"] == 20 and row["reasoning_tokens"] == 12
    assert row["cost_nano"] == 50_000


def test_email_allowlist_dedup_cap_and_no_delivery_claim(tmp_path):
    settings = NS(email_test_mode=True, email_test_allowed_recipients="allowed@example.test", email_test_max_messages=1, email_test_ledger_path=str(tmp_path / "email.db"))
    for recipient in ("other@example.test", "allowed@example.test,other@example.test", "Name <allowed@example.test>", "allowed@example.test\r\nBcc:other@example.test"):
        with pytest.raises(EmailTestBlocked): reserve_email(recipient, "subject", "body", settings)
    receipt = reserve_email("allowed@example.test", "subject", "body", settings)
    with pytest.raises(ValueError): finish_email(receipt, "delivered")
    finish_email(receipt, "smtp_accepted")
    with pytest.raises(EmailTestBlocked): reserve_email("allowed@example.test", "subject", "body", settings)
    with pytest.raises(EmailTestBlocked): reserve_email("allowed@example.test", "new", "body", settings)


@pytest.mark.asyncio
@pytest.mark.parametrize('category,cap,words,allowed',[
    ('judge',10000,12000,False),('judge',20000,12000,True),
    ('judge',20000,21000,False),('task',20000,12000,False),
    ('judge',40000,21000,True),('judge',40000,41000,False),
    ('task',40000,12000,False),
])
async def test_configurable_judge_cap_preserves_other_limits(tmp_path,category,cap,words,allowed):
    import json
    pytest.importorskip('tiktoken')
    pricing=price() if category=='judge' else price('gpt-5')
    path=tmp_path/'prices.json'
    path.write_text(json.dumps({category:pricing}))
    settings=NS(ragas_pricing_snapshot=str(path),ragas_ledger_path=str(tmp_path/'ledger.db'),
                ragas_judge_input_token_cap=cap)
    seen=[]
    def response(req):
        seen.append(json.loads(req.content))
        return httpx.Response(200,json={'choices':[{'finish_reason':'stop'}],
            'usage':{'prompt_tokens':words,'completion_tokens':20}})
    transport=BudgetTransport(settings,category,pricing['deployment'],httpx.MockTransport(response))
    async with httpx.AsyncClient(transport=transport) as client:
        request=lambda:client.post('https://offline.invalid/',json={
            'messages':[{'role':'user','content':'token '*words}],'max_completion_tokens':9000})
        if allowed:
            await request()
            assert seen[0]['max_completion_tokens']==4096
            assert seen[0]['reasoning_effort']=='low'
            assert BudgetLedger(settings.ragas_ledger_path).snapshot()['requests'][0]['status']=='actual'
        else:
            with pytest.raises(BudgetBlocked,match='token cap'):
                await request()
            assert not seen
            assert BudgetLedger(settings.ragas_ledger_path).snapshot()['requests']==[]
