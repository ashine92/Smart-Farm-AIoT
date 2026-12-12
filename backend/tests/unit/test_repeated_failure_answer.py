"""A failed source ends acquisition, not an otherwise useful answer."""
from unittest.mock import AsyncMock
import pytest
from app.mcp.core.types import MCPToolResult
from test_qwen_loop import env,proposal
from test_synthesis_recovery_flow import research,summary


@pytest.mark.asyncio
@pytest.mark.parametrize('synthesis',['validated','missing','invalid','business_missing'])
async def test_failed_web_fingerprint_stops_and_qwen_answers_from_previous_source(env,monkeypatch,synthesis):
    research(env,internal='Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.')
    failed=AsyncMock(return_value=MCPToolResult.error('INVALID_ARGUMENT: test provider rejected query'))
    env.registry._handlers['web.search']=failed
    prose=summary([('Nguồn kiểm thử ghi ngưỡng nhiệt độ là 35°C.',1)])
    turn=env.turn([proposal('knowledge.search',{'query':'temperature'}),
        proposal('web.search',{'query':'same failing source'}),proposal('web.search',{'query':'same failing source'}),
        prose if synthesis in {'validated','business_missing'} else summary([]) if synthesis=='missing' else 'bad JSON','bad JSON'],
        query='Ngưỡng nhiệt độ giới hạn là bao nhiêu?')
    monkeypatch.setattr(turn,'_can_complete_directly_after_structured_lookup',lambda *args:False)
    if synthesis=='business_missing':
        monkeypatch.setattr(turn,'_unsatisfied_parts',lambda:{'r1':turn.state.original,'r2':'Cảnh báo trang trại hiện tại'})
    text=await turn.run()
    failed.assert_awaited_once()
    assert turn.state.decisions==3
    assert turn.state.reason==('ANSWER' if synthesis=='validated' else 'ANSWER_PARTIAL')
    assert turn.state.observations[0]['id']=='e1' and not turn.state.observations[0]['is_error']
    assert not any(t['phase']=='source_recovery' for t in turn.state.trace)
    assert len([t for t in turn.state.trace if t.get('error_code')=='REPEATED_FAILED_CALL'])==1
    terminal=next(t for t in reversed(turn.state.trace) if t['phase']=='response')
    assert terminal['status'] in {'success','partial'} and terminal['acquisition_stop']=='REPEATED_FAILED_CALL'
    assert text and 'Chưa hoàn thành yêu cầu' not in text
    if synthesis in {'validated','business_missing'}:assert '35°C' in text
    else:assert 'chưa' in text.lower()
    if synthesis=='business_missing':
        assert 'Phần chưa xác minh được: Cảnh báo trang trại hiện tại.' in text


@pytest.mark.asyncio
async def test_no_successful_evidence_still_returns_honest_partial_answer_without_retry(env):
    failed=AsyncMock(return_value=MCPToolResult.error('INVALID_ARGUMENT'))
    env.registry._handlers['check.a']=failed
    turn=env.turn([proposal('check.a'),proposal('check.a')])
    text=await turn.run()
    failed.assert_awaited_once()
    assert turn.state.reason=='ANSWER_PARTIAL' and turn.state.model_calls==2
    assert text and 'Phần chưa xác minh được' in text and 'Chưa hoàn thành yêu cầu' not in text
