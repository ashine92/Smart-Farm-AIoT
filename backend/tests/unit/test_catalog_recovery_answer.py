"""Reproduce the reported Web source -> echo -> empty repair -> catalog outage."""
import pytest
pytest.skip('D2 (2026-12-19): giữ nhánh hiện tại. Nhánh không công bố đoạn trích thô khi tổng hợp lỗi nên không có source_excerpt_answer.', allow_module_level=True)
from unittest.mock import AsyncMock
import pytest
from app.mcp.core.catalog import CatalogUnavailableError
from app.agents.knowledge_synthesis import collect_candidates,source_excerpt_answer
from test_qwen_loop import env,proposal
from test_synthesis_recovery_flow import research,summary
from test_knowledge_synthesis import make_turn,HEAT_QUESTION

GENERAL_HEAT='Khi nhiệt độ tăng cao, cây tăng bốc thoát hơi nước, giảm quang hợp.'


@pytest.mark.asyncio
async def test_reported_catalog_failure_preserves_source_excerpt_and_answers_with_limits(env,monkeypatch):
    research(env,web=GENERAL_HEAT)
    turn=env.turn([proposal('web.search',{'query':HEAT_QUESTION}),summary([(HEAT_QUESTION,1)]),summary([])],query=HEAT_QUESTION)
    catalog=AsyncMock(side_effect=[env.registry.list_tools(),CatalogUnavailableError('CATALOG_UNAVAILABLE')])
    monkeypatch.setattr(turn,'catalog',catalog)
    text=await turn.run()
    assert [name for name,_ in env.calls]==['web.search']
    assert turn.state.reason=='ANSWER_PARTIAL'
    assert catalog.await_count==2 and turn.state.model_calls==3
    assert 'Trích nguồn đã lấy' in text and 'giảm quang hợp' in text
    assert '35' not in text and '°C' not in text
    assert turn.knowledge_excerpt_fallback and turn.knowledge_summary_citations
    assert turn.knowledge_missing_parts and turn.knowledge_synthesis_outcome['kind']=='missing_sources'
    assert any(t.get('error_type')=='CatalogUnavailableError' for t in turn.state.trace)
    terminal=next(t for t in reversed(turn.state.trace) if t['phase']=='response')
    assert terminal['status']=='partial' and terminal['answer_from_evidence'] is True
    coverage=next(t for t in turn.state.trace if t['phase']=='synthesis_coverage')
    assert coverage['source_indices_by_part']=={'r1':[]} and coverage['missing_parts']==['r1']


def test_excerpt_fallback_does_not_publish_question_titles_or_unrelated_source():
    turn=make_turn(HEAT_QUESTION)
    assert source_excerpt_answer(collect_candidates(turn),{'r1':HEAT_QUESTION}) is None
    turn=make_turn('Máy chủ mạng và cấu hình ổ cứng.')
    assert source_excerpt_answer(collect_candidates(turn),{'r1':HEAT_QUESTION}) is None


def test_excerpt_fallback_is_limited_and_cited_without_coverage_claims():
    turn=make_turn(GENERAL_HEAT+' '+('Nguồn còn một số nội dung khác. '*10))
    text,citations=source_excerpt_answer(collect_candidates(turn),{'r1':HEAT_QUESTION})
    assert citations and 'chưa chứng minh đầy đủ' in text
    quote=text.split('“',1)[1].split('”',1)[0]
    assert len(quote.split())<=25
