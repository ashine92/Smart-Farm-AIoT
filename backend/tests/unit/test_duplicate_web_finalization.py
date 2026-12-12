"""A successful web result survives duplicate proposals and synthesis errors."""
from unittest.mock import AsyncMock
import pytest
from test_qwen_loop import env,proposal
from test_synthesis_recovery_flow import research,summary


@pytest.mark.asyncio
@pytest.mark.parametrize('failed_synthesis,business_missing',[(False,False),(True,False),(False,True)])
async def test_web_duplicates_finalize_once_without_tool_reentry(env,monkeypatch,failed_synthesis,business_missing):
    research(env,web='Vật lý là khoa học nghiên cứu vật chất và năng lượng.')
    synth=summary([('Vật lý là khoa học nghiên cứu vật chất và năng lượng.',1)])
    turn=env.turn([proposal('web.search',{'query':'vật lý'}),
        proposal('web.search',{'query':'vật lý'}),
        'invalid' if failed_synthesis else synth,'invalid'],query='Vật lý là gì?')
    generic=AsyncMock()
    monkeypatch.setattr(turn,'finalize_evidence',generic)
    # Simulate an incomplete acquisition ledger, as in the reported trace.
    # The normal direct-completion shortcut is covered by the main loop tests.
    monkeypatch.setattr(turn,'_can_complete_directly_after_structured_lookup',lambda *args:False)
    monkeypatch.setattr(turn,'_try_complete_from_reused_evidence',lambda *args:False)
    if business_missing:
        monkeypatch.setattr(turn,'_unsatisfied_parts',lambda:{'r2':'Liệt kê cảnh báo trang trại hiện tại'})
    text=await turn.run()
    assert [name for name,_ in env.calls]==['web.search']
    assert turn.state.consecutive_duplicates==1
    assert turn.state.decisions==2  # Initial acquisition, then the first duplicate.
    assert len([t for t in turn.state.trace if t.get('error_code')=='DUPLICATE_CALL'])==1
    generic.assert_not_awaited()
    if not failed_synthesis and not business_missing:
        assert 'vật chất' in text.lower() and turn.state.reason=='ANSWER'
    else:
        assert turn.state.reason!='ANSWER' and text
