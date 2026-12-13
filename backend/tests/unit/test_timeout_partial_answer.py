"""Timeout finalizes existing evidence, never resumes acquisition or extends budget."""
import asyncio,json
from unittest.mock import AsyncMock
import pytest
from app.mcp.core.types import MCPToolResult
from test_qwen_loop import env
from test_azure_shared_orchestrator import azure_env
from test_synthesis_recovery_flow import research,summary


def source(e,monkeypatch,answers):
    research(e,internal='Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.')
    turn=e.turn(answers,query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    turn.observe('knowledge.search',{'query':'temperature'},MCPToolResult.json_result({'status':'success',
        'documents':[{'id':'already-retrieved','source':'Fixture','content':'Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.'}]}))
    monkeypatch.setattr(turn,'catalog',AsyncMock(side_effect=TimeoutError('simulated acquisition timeout')))
    return turn


@pytest.mark.asyncio
@pytest.mark.parametrize('complete',[True,False])
async def test_timeout_uses_reserved_model_pass_with_tools_disabled(env,monkeypatch,complete):
    answer=summary([('Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.',1)]) if complete else summary([])
    turn=source(env,monkeypatch,[answer] if complete else [answer,answer])
    text=await turn.run()
    assert turn.state.reason==('ANSWER' if complete else 'ANSWER_PARTIAL')
    assert ('35°C' in text) is complete and not env.calls
    assert turn.state.model_calls==(1 if complete else 2)
    assert turn.evidence_store['e1']
    assert not any(t['phase']=='source_recovery' for t in turn.state.trace)
    terminal=next(t for t in reversed(turn.state.trace) if t['phase']=='response')
    assert terminal['acquisition_stop']=='TIMEOUT' and terminal['status'] in {'success','partial'}
    assert any(t['phase']=='timeout' for t in turn.state.trace)
    payload=json.loads(env.service.get_chat_message_content.call_args.kwargs['chat_history'].messages[-1].content)
    assert 'tools' not in payload
    if complete:assert payload['sources']
    if not complete:assert 'Đã dừng truy xuất vì hết thời gian' in text


@pytest.mark.asyncio
async def test_timeout_and_final_model_timeout_keep_cited_sources_and_close_turn(env,monkeypatch):
    turn=source(env,monkeypatch,[])
    env.agent.settings.qwen_finalization_timeout=.01
    async def slow(**kwargs):await asyncio.sleep(1)
    env.service.get_chat_message_content.side_effect=slow
    text=await turn.run()
    assert turn.state.reason=='ANSWER_PARTIAL' and 'lỗi tổng hợp' in text
    assert turn.state.model_calls==1 and not env.calls
    assert not turn.knowledge_summary_citations and not turn.knowledge_excerpt_fallback
    assert '35°C' in str(turn.evidence_store['e1'])
    assert turn.state.remaining<=300 and turn._finalized


@pytest.mark.asyncio
async def test_hard_deadline_exhausted_does_not_start_another_model_or_tool(env,monkeypatch):
    turn=source(env,monkeypatch,[])
    turn.state.remaining=0
    text=await turn.run()
    assert turn.state.reason=='ANSWER_PARTIAL' and 'lỗi tổng hợp' in text
    assert '35°C' in str(turn.evidence_store['e1'])
    env.service.get_chat_message_content.assert_not_awaited()
    turn.catalog.assert_not_awaited()
    assert turn.state.remaining==0 and not env.calls


@pytest.mark.asyncio
async def test_user_cancel_still_stops_instead_of_starting_timeout_synthesis(env,monkeypatch):
    turn=source(env,monkeypatch,[]);turn.stop.set()
    await turn.run()
    assert turn.state.reason=='USER_STOP'
    env.service.get_chat_message_content.assert_not_awaited()


@pytest.mark.asyncio
async def test_structured_a_b_are_preserved_when_c_times_out(env,monkeypatch):
    turn=env.turn([{'evidence_ids':['e1','e2'],'missing_parts':['r3']}],query='Kiểm tra A; Kiểm tra B; Kiểm tra C')
    turn.observe('check.a',{},MCPToolResult.json_result({'value':17,'unit':'mm'}))
    turn.observe('check.b',{},MCPToolResult.json_result({'value':34,'unit':'mm'}))
    monkeypatch.setattr(turn,'catalog',AsyncMock(side_effect=TimeoutError()))
    text=await turn.run()
    assert '17' in text and '34' in text and turn.state.reason=='ANSWER_PARTIAL'
    assert len(turn.evidence_store)==2 and not env.calls
    assert turn.state.model_calls==1
    payload=json.loads(env.service.get_chat_message_content.call_args.kwargs['chat_history'].messages[-1].content)
    assert {o['id'] for o in payload['observations']}=={'e1','e2'} and 'tools' not in payload


@pytest.mark.asyncio
async def test_azure_timeout_uses_same_partial_answer_path(azure_env,monkeypatch):
    turn=source(azure_env,monkeypatch,[summary([]),summary([])])
    text=await turn.run()
    assert turn.state.reason=='ANSWER_PARTIAL' and '35°C' not in text
    assert len(azure_env.azure_requests)==2
    assert all('tools' not in request for request in azure_env.azure_requests)


@pytest.mark.asyncio
async def test_used_acquisition_model_budget_cannot_block_answer_from_retrieved_chunks(env,monkeypatch):
    turn=source(env,monkeypatch,[summary([('Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.',1)])])
    turn.state.model_calls=turn.cfg('qwen_max_decisions',9)
    text=await turn.run()
    assert turn.state.reason=='ANSWER' and '35°C' in text
    assert turn.state.model_calls==turn.cfg('qwen_max_decisions',9)+1
    assert not env.calls
