"""Scripted generation exercises context and real citation validation, not model quality."""
import asyncio
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.agents.knowledge_synthesis import collect_candidates, synthesis_context, validate_summary, synthesize_knowledge, render_summary_json, source_options


def make_turn(content=None):
    doc = {'id': str(uuid4()), 'chunk_id': str(uuid4()), 'source': 'SIMULATED MD2 manual',
           'content': content or 'Đất trồng dứa MD2 có độ pH phù hợp 5,6–6,0. Độ dốc phù hợp từ 3–10°.',
           'physical_page': 2}
    payload = {'status': 'success', 'documents': [doc]}
    turn = NS(state=NS(original='Đất trồng dứa cần độ pH bao nhiêu và độ dốc thế nào là phù hợp?',
                      observations=[{'id': 'e1', 'tool': 'knowledge.search', 'is_error': False}],
                      remaining=20, model_calls=1, reason='ANSWER'),
              evidence_store={'e1': payload}, results=[], requested_parts={'r1': 'pH', 'r2': 'độ dốc'},
              cfg=lambda key, default: default, goal_status=lambda: {'all_parts_satisfied': True},
              trace=lambda *a, **k: None, charge_elapsed=lambda s: None,
              active_duration_ms=100, stop=asyncio.Event(),
              complete_model_decision=AsyncMock(return_value=NS(content=json.dumps({
                  'r1': {'statements': [{'text': '**pH:** Đất trồng dứa MD2 phù hợp pH 5,6–6,0.', 'source_index': 1}]},
                  'r2': {'statements': [{'text': '**Độ dốc:** Phù hợp từ 3–10°.', 'source_index': 1}]}}))))
    return turn


HEAT_QUESTION = 'Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?'


@pytest.mark.parametrize('echo', [HEAT_QUESTION, HEAT_QUESTION.rstrip('?'),
    '**' + HEAT_QUESTION + '**',
    'Cây dứa bị chững lại, cháy lá cháy quả ở nhiệt độ bao nhiêu?'])
def test_cited_question_is_not_an_answer_even_when_it_is_in_source(echo):
    turn=make_turn(HEAT_QUESTION+' Đây là tiêu đề câu hỏi, không có kết luận nhiệt độ trong fixture.')
    raw=json.dumps({'r1':{'statements':[{'text':echo,'source_index':1}]}})
    text,citations=render_summary_json(raw,collect_candidates(turn),{'r1':HEAT_QUESTION})
    assert HEAT_QUESTION not in text and 'chưa đưa ra phát biểu có căn cứ' in text
    assert citations==[]


@pytest.mark.asyncio
async def test_echo_cannot_finish_answer_or_count_as_verified_coverage():
    turn=make_turn(HEAT_QUESTION)
    turn.state.original=HEAT_QUESTION;turn.requested_parts={'r1':HEAT_QUESTION}
    turn.complete_model_decision.return_value=NS(content=json.dumps({'r1':{'statements':[{'text':HEAT_QUESTION,'source_index':1}]}}))
    events=[];turn.trace=lambda phase,**fields:events.append((phase,fields))
    await synthesize_knowledge(turn)
    assert turn.state.reason=='SYNTHESIS_FAILED' and not turn.knowledge_summary_citations
    assert turn.knowledge_synthesis_outcome['kind']=='generation_error'
    coverage=next(fields for phase,fields in events if phase=='synthesis_coverage')
    assert coverage['source_indices_by_part']=={'r1':[]}
    assert coverage['missing_parts']==['r1'] and coverage['status']=='partial'
    assert coverage['rejected_statements'][0]['reason_code']=='SYNTHESIS_REQUEST_ECHO'


def test_echo_is_removed_while_real_supported_answer_is_kept():
    # Numeric fixture tests grounding only, not an agronomic recommendation.
    turn=make_turn(HEAT_QUESTION+' Nguồn kiểm thử: cây dứa giảm sinh trưởng khi nhiệt độ trên 35°C.')
    raw=json.dumps({'r1':{'statements':[{'text':HEAT_QUESTION,'source_index':1},
        {'text':'Nguồn kiểm thử ghi cây dứa giảm sinh trưởng khi nhiệt độ trên 35°C.','source_index':1}]}})
    text,citations=render_summary_json(raw,collect_candidates(turn),{'r1':HEAT_QUESTION})
    assert HEAT_QUESTION not in text and '35°C' in text and len(citations)==1


@pytest.mark.asyncio
async def test_one_bounded_repair_can_answer_from_same_sources_without_tools():
    turn=make_turn(HEAT_QUESTION+' Nguồn kiểm thử: cây dứa giảm sinh trưởng khi nhiệt độ trên 35°C.')
    turn.state.original=HEAT_QUESTION;turn.requested_parts={'r1':HEAT_QUESTION}
    turn.complete_model_decision.side_effect=[NS(content=json.dumps({'r1':{'statements':[{'text':HEAT_QUESTION,'source_index':1}]}})),
        NS(content=json.dumps({'r1':{'statements':[{'text':'Nguồn kiểm thử ghi cây dứa giảm sinh trưởng khi nhiệt độ trên 35°C.','source_index':1}]}}))]
    await synthesize_knowledge(turn)
    assert turn.state.reason=='ANSWER' and '35°C' in turn.knowledge_summary
    assert HEAT_QUESTION not in turn.knowledge_summary and len(turn.knowledge_summary_citations)==1
    assert turn.complete_model_decision.await_count==2
    assert turn.complete_model_decision.call_args.kwargs['purpose']=='synthesis_repair'


@pytest.mark.asyncio
async def test_failed_repair_preserves_partial_notice_and_never_publishes_echo():
    turn=make_turn(HEAT_QUESTION);turn.state.original=HEAT_QUESTION;turn.requested_parts={'r1':HEAT_QUESTION}
    turn.complete_model_decision.side_effect=[NS(content=json.dumps({'r1':{'statements':[{'text':HEAT_QUESTION,'source_index':1}]}})),TimeoutError()]
    await synthesize_knowledge(turn)
    assert turn.state.reason=='SYNTHESIS_FAILED' and not turn.knowledge_summary_citations
    assert turn.knowledge_synthesis_outcome['kind']=='generation_error'
    assert HEAT_QUESTION not in turn.knowledge_summary
    assert turn.complete_model_decision.await_count==2


@pytest.mark.parametrize('question',[HEAT_QUESTION,'How deep should I dig the furrow before planting?'])
def test_direct_summary_validation_also_rejects_cited_questions(question):
    with pytest.raises(ValueError,match='QUESTION_AS_ANSWER'):
        validate_summary('- '+question+' [1]',collect_candidates(make_turn(question)))


def test_messages_keep_original_parts_and_complete_source_tail():
    turn = make_turn('Đất trồng dứa MD2. ' * 60 + 'pH phù hợp 5,6–6,0.')
    candidates = collect_candidates(turn)
    history, _ = synthesis_context(turn, candidates, 768)
    payload = json.loads(history.messages[-1].content)
    assert payload['original_request'] == turn.state.original
    assert payload['requested_parts'] == turn.requested_parts
    assert payload['sources'][0]['content'].endswith('pH phù hợp 5,6–6,0.')
    assert 'KHÔNG TIN CẬY' in history.messages[0].content
    assert 'document_id' not in payload['sources'][0]  # never generated by model


@pytest.mark.asyncio
async def test_summary_uses_verified_inline_and_public_citations():
    turn = make_turn()
    await synthesize_knowledge(turn)
    assert 'MD2' in turn.knowledge_summary and '[1]' in turn.knowledge_summary
    assert len(turn.knowledge_summary_citations) == 1
    assert turn.knowledge_summary_citations[0]['document_id'] == turn.evidence_store['e1']['documents'][0]['id']
    settings = turn.complete_model_decision.call_args.args[1]
    assert set(settings.format['required']) == {'r1', 'r2'}  # synthesis grammar, never tool execution
    assert turn.complete_model_decision.call_args.kwargs['purpose'] == 'synthesis'


@pytest.mark.parametrize('draft', [
    '- pH 5,6–6,0. [99]',
    '- Đất trồng dứa MD2 có pH 99. [1]',
    '{"pH": 5.6}',
    '- Đất trồng dứa MD2 có pH 5,6–6,0. [1]\nBật bơm ngay.',
    '- Đất trồng dứa MD2 có pH 5,6–6,0. [1]\nhttps://invented.example.org',
])
def test_unsupported_claim_or_source_never_published(draft):
    with pytest.raises(ValueError):
        validate_summary(draft, collect_candidates(make_turn()))


@pytest.mark.asyncio
async def test_no_evidence_no_model_and_no_excerpt_fallback():
    turn = make_turn()
    turn.state.observations[0]['is_error'] = True
    await synthesize_knowledge(turn)
    turn.complete_model_decision.assert_not_awaited()
    assert not turn.knowledge_summary_citations
    assert 'Chưa có bằng chứng' in turn.knowledge_summary


@pytest.mark.asyncio
async def test_generation_failure_is_not_presented_as_missing_sources_or_raw_excerpts():
    for exc in (TimeoutError(), ValueError('malformed')):
        turn = make_turn()
        turn.complete_model_decision.side_effect = exc
        await synthesize_knowledge(turn)
        assert turn.state.reason in {'SYNTHESIS_TIMEOUT', 'SYNTHESIS_FAILED'}
        assert not turn.knowledge_summary_citations and not turn.knowledge_excerpt_fallback
        assert 'Trích nguồn đã lấy' not in turn.knowledge_summary
        assert 'lỗi tổng hợp' in turn.knowledge_summary
        assert turn.evidence_store['e1']['documents']
        assert turn.knowledge_missing_parts==turn.requested_parts


def test_sources_are_turn_local_and_duplicates_collapsed():
    a, b = make_turn(), make_turn('Đất cây khác pH 7.')
    a.state.observations.append({**a.state.observations[0], 'id': 'e2'})
    a.evidence_store['e2'] = a.evidence_store['e1']
    assert len(collect_candidates(a)) == 1
    assert collect_candidates(a)[0].document_id != collect_candidates(b)[0].document_id


def test_partial_answer_keeps_supported_claim_and_explicit_missing_topic():
    text, citations = validate_summary(
        '- **pH:** Đất trồng dứa MD2 phù hợp pH 5,6–6,0. [1]\n- **Độ dốc:** Chưa có bằng chứng cho phần này.',
        collect_candidates(make_turn()))
    assert '[1]' in text and 'Chưa có bằng chứng' in text and len(citations) == 1


@pytest.mark.parametrize('link', ['[mở nguồn](/api/v1/private)', '[x](javascript:alert(1))', '<img src=x>'])
def test_model_cannot_create_navigation_links(link):
    with pytest.raises(ValueError, match='GENERATED_LINK_OR_HTML'):
        validate_summary('- Đất trồng dứa MD2 pH 5,6–6,0. [1]\n' + link, collect_candidates(make_turn()))


def test_verified_citations_survive_history_response_schema():
    from app.schemas.chat import ChatMessageResponse
    from datetime import datetime, timezone
    text, citations = validate_summary('- Đất trồng dứa MD2 có pH 5,6–6,0. [1]', collect_candidates(make_turn()))
    restored = ChatMessageResponse(id=uuid4(), session_id=uuid4(), role='assistant', content=text,
                                  created_at=datetime.now(timezone.utc), metrics={'citations': citations})
    assert restored.citations == citations


@pytest.mark.asyncio
async def test_exhausted_acquisition_budget_still_allows_bounded_synthesis():
    turn = make_turn()
    turn.state.model_calls = 9
    await synthesize_knowledge(turn)
    turn.complete_model_decision.assert_awaited_once()
    assert turn.state.reason == 'ANSWER'
    assert '5,6–6,0' in turn.knowledge_summary


@pytest.mark.asyncio
async def test_stop_does_not_publish_model_response():
    turn = make_turn()
    turn.stop.set()
    await synthesize_knowledge(turn)
    turn.complete_model_decision.assert_not_awaited()
    assert turn.state.reason == 'USER_STOP'


def test_each_statement_requires_its_actual_source_not_just_a_real_id():
    turn = make_turn()
    turn.evidence_store['e1']['documents'] = [
        {'id': str(uuid4()), 'source': 'SIMULATED slope', 'content': 'Độ dốc phù hợp từ 3–10°.'},
        {'id': str(uuid4()), 'source': 'SIMULATED soil', 'content': 'Đất trồng dứa MD2 có pH 5,6–6,0.'}]
    candidates = collect_candidates(turn)
    parts = {'r1': 'pH bao nhiêu', 'r2': 'độ dốc thế nào là phù hợp'}
    assert source_options(parts, candidates) == {'r1': [1,2], 'r2': [1,2]}
    payload = {'r1': {'statements': [{'text': '**pH:** Dứa MD2 có pH 5,6–6,0.', 'source_index': 2}]},
               'r2': {'statements': [{'text': '**Độ dốc:** Phù hợp từ 3–10°.', 'source_index': 1}]}}
    text, citations = render_summary_json(json.dumps(payload), candidates, parts)
    assert '#### pH' in text and '#### độ dốc' in text and len(citations) == 2
    payload['r1']['statements'][0]['source_index'] = 1
    corrected, citations = render_summary_json(json.dumps(payload), candidates, parts)
    assert '5,6–6,0' in corrected and citations[0]['title'] == 'SIMULATED soil'


def test_degree_is_not_percent_and_evidence_id_is_not_a_source_index():
    candidates = collect_candidates(make_turn('Độ dốc phù hợp từ 3–10°.'))
    for text, index in [('Độ dốc phù hợp từ 3–10%.', 1), ('Độ dốc phù hợp từ 3–10°.', 'e1')]:
        with pytest.raises(ValueError):
            render_summary_json(json.dumps({'r1': {'statements': [{'text': text, 'source_index': index}]}}), candidates, {'r1': 'độ dốc'})


def test_model_cannot_omit_requested_part_or_invent_missing_part_content():
    candidates = collect_candidates(make_turn())
    with pytest.raises(ValueError, match='MISSING_REQUIREMENT'):
        render_summary_json('{"r1":{"statements":[]}}', candidates, {'r1': 'pH', 'r2': 'độ dốc'})
    text, citations = render_summary_json('{"r1":{"statements":[]}}', candidates, {'r1': 'pH'})
    assert 'Chưa có bằng chứng' in text and not citations


def test_vision_filter_still_keeps_label_confidence_and_rejects_other_disease():
    from app.mcp.core.types import MCPToolResult
    from app.agents.operational_results import render_diagnosis_evidence
    turn = make_turn()
    vision = MCPToolResult.json_result({'predicted_class': 'Fusarium', 'confidence': .81})
    rag = MCPToolResult.json_result({'documents': [
        {'id': str(uuid4()), 'source': 'SIMULATED Fusarium', 'content': 'Fusarium: cần kiểm tra thực địa.'},
        {'id': str(uuid4()), 'source': 'SIMULATED unrelated', 'content': 'Mealybug Wilt: nguồn khác.'}]})
    turn.results = [('classify_pineapple_disease', {}, vision), ('knowledge.search', {}, rag)]
    candidates = collect_candidates(turn)
    assert len(candidates) == 1 and 'Fusarium' in candidates[0].snippet
    text, _ = render_diagnosis_evidence(vision, rag, [], knowledge_summary='Bản tổng hợp đã kiểm tra. [1]')
    assert '81.0%' in text and 'Fusarium' in text and 'Bản tổng hợp' in text
    assert 'Mealybug Wilt' not in text


def test_auto_remaps_bibliography_misattribution_and_normalizes_leading_zero_numbers():
    turn = make_turn()
    turn.evidence_store['e1']['documents'] = [
        {'id': str(uuid4()), 'chunk_id': str(uuid4()), 'source': 'Tài liệu tham khảo',
         'content': '1. Vũ Mạnh Hải (2005), Báo cáo tổng kết đề tài cây ăn quả.'},
        {'id': str(uuid4()), 'chunk_id': str(uuid4()), 'source': 'Kỹ thuật trồng dứa MD2',
         'content': 'Cây dứa MD2 có bộ rễ ăn nông ở tầng đất mặt nên cần đất tơi xốp, thoát nước tốt cho 01 ha.'},
    ]
    candidates = collect_candidates(turn)
    parts = {'r1': 'Chỉ dùng tài liệu tôi đã chọn để giải thích cách chuẩn bị đất trồng dứa.'}
    payload = {'r1': {'statements': [
        {'text': 'Tóm tắt cách chuẩn bị đất trồng dứa:', 'source_index': 1},
        {'text': 'Cây dứa MD2 có bộ rễ ăn nông ở tầng đất mặt nên cần làm đất tơi xốp và thoát nước tốt trên 1 ha. [1]', 'source_index': 1},
    ]}}
    text, citations = render_summary_json(json.dumps(payload), candidates, parts)
    assert 'tơi xốp' in text and '[1]' in text
    assert 'Tóm tắt cách chuẩn bị đất trồng dứa:' not in text
    assert len(citations) == 1
    assert citations[0]['title'] == 'Kỹ thuật trồng dứa MD2'


def test_no_evidence_meta_statement_converts_to_honest_missing_notice_without_failing():
    candidates = collect_candidates(make_turn('Chọn chồi giống khỏe, phòng trừ bệnh thối nõn và thối rễ cây dứa.'))
    parts = {'r1': 'Hướng dẫn xử lý đốm lá dứa'}
    payload = {'r1': {'statements': [
        {'text': 'Tài liệu hiện tại chỉ nêu bệnh thối nõn, thối rễ và chưa đề cập đến cách xử lý đốm lá dứa.', 'source_index': 1}
    ]}}
    text, citations = render_summary_json(json.dumps(payload), candidates, parts)
    assert 'Chưa có bằng chứng để xác minh: Hướng dẫn xử lý đốm lá dứa.' in text
    assert citations == []


def test_deduplicates_repeated_statements_and_strips_cjk_cutoff_tail():
    candidates = collect_candidates(make_turn(
        'Đất trồng dứa phù hợp là đất đỏ bazan, tơi xốp, thoát nước tốt, độ dốc 3 - 10°. '
        'Cơ quan chuyên môn hướng dẫn áp dụng trên địa bàn. Nếu có vướng mắc cần báo cáo để phối hợp xử lý.'
    ))
    parts = {'r1': 'chuẩn bị đất'}
    stmt = 'Đất trồng dứa phù hợp là đất đỏ bazan, tơi xốp, thoát nước tốt, độ dốc 3 - 10°. Đất trồng phải đáp ứng các yêu cầu sau:'
    cjk_stmt = 'Cơ quan chuyên môn hướng dẫn áp dụng trên địa bàn. Nếu có vướng mắc cần báo cáo để共同'
    payload = {'r1': {'statements': [
        {'text': stmt, 'source_index': 1},
        {'text': stmt, 'source_index': 1},
        {'text': cjk_stmt, 'source_index': 1},
    ]}}
    text, citations = render_summary_json(json.dumps(payload), candidates, parts)
    assert text.count('đất đỏ bazan') == 1
    assert 'yêu cầu sau:' not in text
    assert '共同' not in text
    assert 'trên địa bàn.' in text
    assert len(citations) == 1
