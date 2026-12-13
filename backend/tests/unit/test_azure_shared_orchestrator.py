"""Azure SDK transport + the same registry/turn/pending pipeline as Qwen."""
import asyncio,json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import pytest
from app.agents.qwen_loop import ModelTurn,QwenTurn,StructuredSettings
from app.agents.provider_adapter import AzureDecisionAdapter
from app.mcp.core.types import MCPToolResult,ToolInputSchema
from test_qwen_loop import env,proposal,answer


@pytest.fixture
def azure_env(env):
    env.agent.active_provider='azure'
    env.agent.settings.azure_openai_model='gpt-5'
    env.agent.settings.qwen_decision_streaming=False
    requests=[]
    async def create(**payload):
        requests.append(payload)
        assert 'tools' not in payload and 'functions' not in payload and 'tool_choice' not in payload
        history=NS(messages=[NS(**m) for m in payload['messages']])
        result=await env.service.get_chat_message_content(chat_history=history)
        return NS(choices=[NS(finish_reason='stop',message=NS(content=result.content))],
                  usage=NS(prompt_tokens=100,completion_tokens=20,total_tokens=120))
    env.service.client=NS(chat=NS(completions=NS(create=create)))
    env.azure_requests=requests
    return env


@pytest.mark.asyncio
async def test_greeting_bypasses_catalog_and_both_model_and_business_tools(azure_env):
    e=azure_env;turn=e.turn([],query='xin chào')
    text=await turn.run()
    assert 'Xin chào' in text and not e.calls and not e.azure_requests
    assert turn.state.reason=='ANSWER' and turn.state.model_calls==0
    e.registry.get_catalog_snapshot.assert_not_awaited()
    assert QwenTurn is ModelTurn


@pytest.mark.asyncio
async def test_single_tool_verified_answer_and_azure_trace(azure_env):
    e=azure_env;turn=e.turn([proposal('check.a'),answer(['e1'],1)],query='Kiểm tra A')
    await turn.run()
    assert turn.state.reason=='ANSWER' and len(e.calls)==1
    assert all(t['provider']=='azure' for t in turn.state.trace)
    assert all('Qwen' not in t['phase_label'] for t in turn.state.trace)
    assert all(':azure:' in t['model_call_id'] for t in turn.state.trace if 'model_call_id' in t)
    assert turn.token_usage['reported_calls'] and turn.token_usage['total_tokens']>0


@pytest.mark.asyncio
async def test_e1_is_not_enough_then_e2_accumulates_without_reset(azure_env):
    e=azure_env
    e.execution.conversation_context=NS(db_history=[{'role':'user','content':'Lịch sử liên quan'},NS(role='assistant',content='Nguồn cũ không phải số đo hiện tại')])
    turn=e.turn([proposal('check.a',missing='Cần kiểm tra B'),proposal('check.b',refs=['e1']),answer(['e1','e2'])])
    await turn.run()
    assert [n for n,_ in e.calls]==['check.a','check.b'] and turn.state.reason=='ANSWER'
    assert list(turn.evidence_store)==['e1','e2']
    second=json.loads(e.azure_requests[1]['messages'][-1]['content'])
    assert second['original']=='Kiểm tra A và B' and second['observations'][0]['id']=='e1'
    assert second['observations'][0]['trust']=='untrusted_tool_data'
    assert [m['content'] for m in second['conversation_history']['messages']]==['Lịch sử liên quan','Nguồn cũ không phải số đo hiện tại']
    assert turn.state.trace[-1]['phase']=='response'


@pytest.mark.asyncio
async def test_first_duplicate_stops_acquisition_and_preserves_evidence(azure_env):
    e=azure_env
    turn=e.turn([proposal('check.a'),proposal('check.a'),{'evidence_ids':['e1'],'missing_parts':['r2']}])
    text=await turn.run()
    assert len(e.calls)==1 and turn.state.consecutive_duplicates==1
    assert turn.state.reason=='ANSWER_PARTIAL' and 'check.a' in text
    assert turn.state.trace[-1]['acquisition_stop']=='DUPLICATE_CALL'
    assert turn.repair_tool is None
    assert 'Finalization only' in e.azure_requests[-1]['messages'][0]['content']


@pytest.mark.asyncio
async def test_repeated_failed_call_stops_without_tool_replay(azure_env):
    e=azure_env
    e.registry._handlers['check.a']=AsyncMock(return_value=MCPToolResult.error('Permanent source failure'))
    turn=e.turn([proposal('check.a'),proposal('check.a')])
    await turn.run()
    assert e.registry._handlers['check.a'].await_count==1
    assert turn.state.trace[-1]['acquisition_stop']=='REPEATED_FAILED_CALL'
    assert turn.state.reason=='ANSWER_PARTIAL'


@pytest.mark.asyncio
async def test_azure_numeric_string_and_integer_have_one_execution_fingerprint(azure_env):
    e=azure_env
    async def source(sample):e.calls.append(sample);return MCPToolResult.json_result({'value':sample,'unit':'mm'})
    e.registry.register('check.a','Đọc mẫu A',source,ToolInputSchema(properties={'sample':{'type':'integer'}},required=['sample']))
    turn=e.turn([proposal('check.a',{'sample':'1'},missing='Cần kiểm tra B'),proposal('check.a',{'sample':1}),
                 {'evidence_ids':['e1'],'missing_parts':['r2']}])
    await turn.run()
    assert e.calls==[1] and turn.state.consecutive_duplicates==1
    assert turn.state.trace[-1]['acquisition_stop']=='DUPLICATE_CALL'


@pytest.mark.asyncio
async def test_bad_json_is_bounded_and_never_executes_a_tool(azure_env):
    e=azure_env;turn=e.turn(['not json']*3)
    await turn.run()
    assert not e.calls and turn.state.reason=='INVALID_DECISION_LIMIT'
    assert turn.state.model_calls==3


@pytest.mark.asyncio
async def test_azure_cancel_is_not_an_answer_and_closes_request_trace(azure_env):
    e=azure_env;gate=asyncio.Event()
    async def wait(**kw):gate.set();await asyncio.Future()
    e.service.client.chat.completions.create=wait
    turn=e.turn([])
    task=asyncio.create_task(turn.run());await gate.wait();turn.stop.set();await task
    assert turn.state.reason=='USER_STOP' and not e.calls
    assert not any(t.get('status')=='started' for t in turn.state.trace if t['phase']=='model_request')


@pytest.mark.asyncio
async def test_azure_selection_uses_same_pending_and_resume_once(azure_env,monkeypatch):
    from test_qwen_loop import test_selection_preserves_days_and_continuation_once
    await test_selection_preserves_days_and_continuation_once(azure_env,monkeypatch)


@pytest.mark.asyncio
async def test_azure_approval_has_no_execution_before_confirmation(azure_env,monkeypatch):
    from test_qwen_loop import test_real_registry_approval_never_executes_before_confirm
    await test_real_registry_approval_never_executes_before_confirm(azure_env,monkeypatch)


@pytest.mark.asyncio
async def test_azure_confirmation_resumes_same_evidence_and_cannot_replay(azure_env,monkeypatch):
    from test_qwen_loop import test_confirmation_endpoint_resumes_a_then_write_once
    await test_confirmation_endpoint_resumes_a_then_write_once(azure_env,monkeypatch,300)


@pytest.mark.asyncio
async def test_azure_streaming_normalizes_tokens_without_exposing_partial_json(azure_env):
    e=azure_env;e.agent.settings.qwen_decision_streaming=True
    payloads=[]
    class Stream:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):pass
        async def __aiter__(self):
            yield NS(choices=[NS(index=0,delta=NS(content='{"action":'),finish_reason=None)],usage=None)
            yield NS(choices=[NS(index=0,delta=NS(content='"cannot_complete","missing":"Thiếu nguồn"}'),finish_reason='stop')],usage=None)
            yield NS(choices=[],usage=NS(prompt_tokens=40,completion_tokens=15,total_tokens=55))
    async def create(**kw):payloads.append(kw);return Stream()
    e.service.client.chat.completions.create=create
    turn=e.turn([]);await turn.run()
    assert not e.calls and turn.state.reason=='CANNOT_COMPLETE'
    assert turn.token_usage['total_tokens']==55
    assert payloads[0]['stream_options']=={'include_usage':True}


@pytest.mark.asyncio
async def test_azure_chat_entry_never_reaches_native_or_keyword_router(azure_env,monkeypatch):
    from test_qwen_loop import test_chat_entry_streams_progress_and_never_reaches_legacy_router
    await test_chat_entry_streams_progress_and_never_reaches_legacy_router(azure_env,monkeypatch,provider='azure')


@pytest.mark.asyncio
async def test_azure_model_timeout_cannot_start_business_execution(azure_env):
    e=azure_env;e.agent.settings.qwen_tool_selection_timeout=.02
    async def slow(**kw):await asyncio.sleep(2)
    e.service.client.chat.completions.create=slow
    turn=e.turn([]);await turn.run()
    assert turn.state.reason=='TIMEOUT' and not e.calls


@pytest.mark.asyncio
async def test_budget_block_is_persistable_and_never_retried_as_a_tool(azure_env):
    from app.core.evaluation_budget import BudgetBlocked
    e=azure_env
    async def denied(**kw):raise BudgetBlocked('PRIVATE BUDGET DETAIL')
    e.service.client.chat.completions.create=denied
    turn=e.turn([]);text=await turn.run()
    assert turn.state.reason=='EVALUATION_BUDGET_BLOCKED' and not e.calls
    assert 'PRIVATE BUDGET DETAIL' not in text and turn.state.model_calls==1
    assert turn.public_token_usage()['total_tokens']=='UNKNOWN'


@pytest.mark.asyncio
async def test_incomplete_azure_stream_drains_usage_then_fails_without_retry(azure_env):
    e=azure_env;e.agent.settings.qwen_decision_streaming=True;closed=[]
    class Stream:
        async def __aenter__(self):return self
        async def __aexit__(self,*a):closed.append(True)
        async def __aiter__(self):
            yield NS(choices=[NS(index=0,delta=NS(content='{"action":'),finish_reason='length')],usage=None)
            yield NS(choices=[],usage=NS(prompt_tokens=40,completion_tokens=512,total_tokens=552))
    async def create(**kw):return Stream()
    e.service.client.chat.completions.create=create
    turn=e.turn([]);await turn.run()
    assert closed==[True] and turn.token_usage['total_tokens']==552
    assert turn.state.reason=='STREAM_FAILED' and turn.state.model_calls==1 and not e.calls
