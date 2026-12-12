"""Source-service recovery without network, models or policy bypasses."""
import asyncio,threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from unittest.mock import MagicMock
import httpx
import pytest

from app.mcp.tools import web_search as web
from app.rag.retrieval import approved_scope as kb


def test_web_provider_does_not_restrict_authoritative_sources_to_query_language(monkeypatch):
    provider=MagicMock();monkeypatch.setattr(web,'DDGS',provider)
    provider.return_value.__enter__.return_value.text.return_value=[]
    web._search_provider('pineapple heat stress',3)
    kwargs=provider.return_value.__enter__.return_value.text.call_args.kwargs
    assert kwargs['region']=='wt-wt' and kwargs['max_results']<=10
    assert set(kwargs['backend'].split(','))=={'duckduckgo','mojeek','yahoo'}


def test_real_ddgs_global_region_never_constructs_wikipedia_language_host():
    # Exercise installed engine resolution, not just the mocked call signature.
    # These builders construct payloads/cookies only, without HTTP requests.
    from ddgs import DDGS
    with DDGS(timeout=1) as provider:
        engines=provider._get_engines('text',','.join(web.WEB_SEARCH_BACKENDS))
        assert {engine.name for engine in engines}==set(web.WEB_SEARCH_BACKENDS)
        for engine in engines:
            engine.build_payload('pineapple temperature site:fao.org','wt-wt','moderate',None)
            assert 'wt.wikipedia.org' not in engine.search_url


def test_real_ddgs_dispatcher_preserves_results_when_one_backend_has_dns_error(monkeypatch):
    from ddgs.engines.duckduckgo import Duckduckgo
    from ddgs.engines.mojeek import Mojeek
    from ddgs.engines.yahoo import Yahoo
    from ddgs.engines.wikipedia import Wikipedia
    from ddgs.exceptions import DDGSException
    from ddgs.results import TextResult
    calls=[]
    def failed(*a,**kw):calls.append('duckduckgo');raise DDGSException('DNSError: no records found')
    def found(*a,**kw):
        calls.append('mojeek')
        return [TextResult(title='Pineapple temperature',href='https://www.fao.org/source',body='Pineapple heat stress guidance.')]
    def empty(*a,**kw):calls.append('yahoo');return []
    monkeypatch.setattr(Duckduckgo,'search',failed)
    monkeypatch.setattr(Mojeek,'search',found)
    monkeypatch.setattr(Yahoo,'search',empty)
    monkeypatch.setattr(Wikipedia,'search',lambda *a,**kw:pytest.fail('Encyclopedia backend must not run'))
    results=web._search_provider('pineapple temperature',3)
    assert results[0]['href']=='https://www.fao.org/source'
    assert sorted(calls)==['duckduckgo','mojeek','yahoo']


@pytest.mark.asyncio
async def test_official_publisher_in_head_survives_large_page_without_reading_body():
    read=[]
    class Body(httpx.AsyncByteStream):
        async def __aiter__(self):
            read.append('head');yield b'<meta property="og:site_name" content="Verified agency">'
            read.append('body');yield b'x'*200000
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r:httpx.Response(200,
        headers={'content-type':'text/html'},stream=Body()))) as client:
        source={'url':'https://example.gov.vn/article','is_trusted_source':True}
        claim=await web.verify_publisher(source,client=client)
        assert claim['name']=='Verified agency' and read==['head']
        assert await web.verify_publisher({**source,'is_trusted_source':False},client=client) is None


@pytest.mark.asyncio
async def test_official_filter_does_not_report_empty_verified_set_as_success(monkeypatch):
    monkeypatch.setattr(web,'_search_provider',lambda *a:[{'href':'https://example.com/market','title':'Commercial','body':'Claim'}])
    result=await web.search_web('pineapple',official_only=True)
    import json
    payload=json.loads(result.content[0]['text'])
    assert payload['status']=='no_results' and payload['results']==[] and payload['warnings']


@pytest.mark.asyncio
@pytest.mark.parametrize('empty',[True,False])
async def test_provider_empty_response_is_distinct_from_provider_failure(monkeypatch,empty):
    from ddgs.exceptions import DDGSException,TimeoutException
    def provider(*a):raise DDGSException('No results found.') if empty else TimeoutException('timed out')
    monkeypatch.setattr(web,'_search_provider',provider)
    import json
    payload=json.loads((await web.search_web('pineapple')).content[0]['text'])
    assert payload['status']==('no_results' if empty else 'error') and not payload['results']


@pytest.mark.asyncio
async def test_lexical_worker_runs_when_default_executor_is_saturated(monkeypatch):
    loop=asyncio.get_running_loop();previous=loop._default_executor
    pool=ThreadPoolExecutor(max_workers=1);loop.set_default_executor(pool)
    gate=threading.Event();started=threading.Event()
    def occupy():started.set();gate.wait(3)
    blocked=loop.run_in_executor(None,occupy)
    monkeypatch.setattr(kb,'_lexical_job',None)
    monkeypatch.setattr(kb,'lexical_evidence',lambda *args:['approved evidence'])
    try:
        while not started.is_set():await asyncio.sleep(0)
        assert await asyncio.wait_for(kb.async_lexical_evidence('query',{}, {},1),.5)==['approved evidence']
        assert not blocked.done()
    finally:
        gate.set();await blocked
        loop.set_default_executor(previous or ThreadPoolExecutor(max_workers=1));pool.shutdown()


@pytest.mark.asyncio
async def test_cancelled_lexical_waiter_shares_one_inflight_job(monkeypatch):
    gate=threading.Event();started=threading.Event();calls=[]
    def work(*args):calls.append(1);started.set();gate.wait(3);return ['same approved evidence']
    monkeypatch.setattr(kb,'_lexical_job',None);monkeypatch.setattr(kb,'lexical_evidence',work)
    docs={};chunks={}
    first=asyncio.create_task(kb.async_lexical_evidence('same',docs,chunks,1))
    while not started.is_set():await asyncio.sleep(0)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):await first
    second=asyncio.create_task(kb.async_lexical_evidence('same',docs,chunks,1))
    await asyncio.sleep(0);gate.set()
    assert await second==['same approved evidence'] and calls==[1]


@pytest.mark.asyncio
async def test_cancelled_web_waiter_cannot_spawn_another_provider_job(monkeypatch):
    gate=threading.Event();started=threading.Event();calls=[]
    def provider(*a):calls.append(a);started.set();gate.wait(3);return []
    monkeypatch.setattr(web,'_provider_job',None);monkeypatch.setattr(web,'_search_provider',provider)
    first=asyncio.create_task(web._query_provider('same',3))
    while not started.is_set():await asyncio.sleep(0)
    first.cancel()
    with pytest.raises(asyncio.CancelledError):await first
    with pytest.raises(RuntimeError,match='WORKER_BUSY'):await web._query_provider('different',3)
    second=asyncio.create_task(web._query_provider('same',3));await asyncio.sleep(0);gate.set()
    assert await second==[] and calls==[('same',3)]
