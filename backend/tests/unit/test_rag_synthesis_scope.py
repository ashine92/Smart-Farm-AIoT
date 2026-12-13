"""Reproductions of false missing-evidence fallback and mixed source schedules.

All numeric schedules below are artificial fixtures, not farming advice.
"""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.agents.knowledge_synthesis import (
    collect_candidates, render_summary_json, synthesize_knowledge, synthesis_context,
)
from test_knowledge_synthesis import make_turn


def encoded(parts):
    return NS(content=json.dumps({key:{'statements':[
        {'text':text, 'source_index':index} for text,index in claims]}
        for key,claims in parts.items()}, ensure_ascii=False))


def schedules():
    turn = make_turn()
    turn.state.original = 'Đối chiếu lịch bón dứa Queen và MD2 theo từng tài liệu.'
    turn.requested_parts = {'r1': turn.state.original}
    turn.evidence_store['e1']['documents'] = [
        {'id':str(uuid4()), 'source':'Tài liệu Queen', 'content':
         'Dứa Queen, giai đoạn sinh trưởng: bón 100 g/cây urê ở tháng 2. Không áp dụng cho MD2.'},
        {'id':str(uuid4()), 'source':'Tài liệu MD2', 'content':
         'Dứa MD2, giai đoạn sinh trưởng: bón 200 g/cây urê ở tháng 6.'}]
    return turn


def test_context_keeps_heading_scope_following_paragraphs_and_document_groups():
    turn = make_turn('# Dứa Queen, giai đoạn sinh trưởng\n\nLịch bón phân theo tháng.\n\n'
                     'Bón 100 g/cây urê ở tháng 2.\n\nChỉ áp dụng cho Queen, không áp dụng cho MD2.')
    doc = turn.evidence_store['e1']['documents'][0]
    turn.evidence_store['e1']['documents'].append({**doc, 'chunk_id':str(uuid4()),
        'content':'Tháng 6: bón 200 g/cây urê, tiếp tục cùng quy trình Queen.'})
    turn.requested_parts = {'r1':'Lịch bón phân'}
    payload = json.loads(synthesis_context(turn, collect_candidates(turn), 512)[0].messages[-1].content)
    assert payload['sources'][0]['content'] == doc['content']
    assert payload['sources'][0]['title'] == doc['source']
    assert payload['sources'][0]['document_group'] == payload['sources'][1]['document_group']
    assert all(not source['selected_passages'] for source in payload['sources'])
    assert 'missing_parts' not in payload


@pytest.mark.asyncio
async def test_false_empty_answer_rereads_same_chunks_before_claiming_missing_evidence():
    turn = make_turn('Đất trồng dứa MD2 phù hợp pH 5,6–6,0.')
    turn.requested_parts = {'r1':'pH đất'}
    turn.complete_model_decision.side_effect = [encoded({'r1':[]}),
        encoded({'r1':[('Dứa MD2 phù hợp pH 5,6–6,0.',1)]})]
    await synthesize_knowledge(turn)
    assert turn.state.reason == 'ANSWER'
    assert '5,6–6,0' in turn.knowledge_summary and 'Chưa' not in turn.knowledge_summary
    assert turn.knowledge_synthesis_outcome['kind'] == 'validated'
    assert turn.complete_model_decision.await_count == 2
    assert turn.complete_model_decision.call_args.kwargs['purpose'] == 'synthesis_repair'
    assert turn.knowledge_summary_citations[0]['document_id'] == turn.evidence_store['e1']['documents'][0]['id']


@pytest.mark.asyncio
async def test_invalid_number_in_one_part_cannot_discard_another_verified_part():
    turn = make_turn()
    first = encoded({'r1':[('Dứa MD2 phù hợp pH 5,6–6,0.',1)],
                     'r2':[('Độ dốc phù hợp 99°.',1)]})
    turn.complete_model_decision.side_effect = [first, TimeoutError()]
    await synthesize_knowledge(turn)
    assert '5,6–6,0' in turn.knowledge_summary and '99' not in turn.knowledge_summary
    assert set(turn.knowledge_missing_parts) == {'r2'}
    assert turn.knowledge_summary_citations and not turn.knowledge_excerpt_fallback
    assert 'Trích nguồn đã lấy' not in turn.knowledge_summary


@pytest.mark.asyncio
async def test_real_missing_part_does_not_hide_the_answered_part():
    turn = make_turn('Đất trồng dứa MD2 phù hợp pH 5,6–6,0.')
    turn.requested_parts = {'r1':'pH', 'r2':'Thời điểm thu hoạch'}
    turn.complete_model_decision.return_value = encoded({'r1':[('Dứa MD2 phù hợp pH 5,6–6,0.',1)],'r2':[]})
    await synthesize_knowledge(turn)
    assert turn.knowledge_synthesis_outcome['kind'] == 'missing_sources'
    assert turn.knowledge_missing_parts == {'r2':'Thời điểm thu hoạch'}
    assert '5,6–6,0' in turn.knowledge_summary and '#### pH' in turn.knowledge_summary
    assert 'Chưa có bằng chứng để xác minh: Thời điểm thu hoạch' in turn.knowledge_summary


@pytest.mark.parametrize('claim,index',[
    ('Dứa MD2 bón 100 g/cây urê ở tháng 2.',2),
    ('Dứa Queen bón 200 g/cây urê ở tháng 6.',1),
    ('Dứa MD2 bón 200 kg/cây urê ở tháng 6.',2),
    ('Dứa MD2 bón 100 g/cây urê ở tháng 6.',2),
])
def test_cannot_mix_cultivar_dose_timing_or_units_across_documents(claim,index):
    turn = schedules()
    with pytest.raises(ValueError, match='SYNTHESIS_'):
        render_summary_json(encoded({'r1':[(claim,index)]}).content,
                            collect_candidates(turn), turn.requested_parts)


def test_cannot_mix_table_rows_even_when_all_numbers_exist_in_one_chunk():
    turn = make_turn('# Dứa Queen\n| Tháng | Liều urê |\n| 2 | 100 g/cây |\n| 6 | 200 g/cây |')
    candidates = collect_candidates(turn)
    # Override the generic fixture title: source scope must be consistent.
    candidates[0].title = 'Lịch bón Queen'
    with pytest.raises(ValueError, match='CROSS_PASSAGE'):
        render_summary_json(encoded({'r1':[('Dứa Queen bón 200 g/cây urê ở tháng 2.',1)]}).content,
                            candidates, {'r1':'Lịch bón Queen'})


def test_supported_alternative_schedules_remain_separate_with_exact_sources():
    turn = schedules()
    answer = encoded({'r1':[
        ('Dứa Queen ở giai đoạn sinh trưởng: bón 100 g/cây urê ở tháng 2.',1),
        ('Dứa MD2 ở giai đoạn sinh trưởng: bón 200 g/cây urê ở tháng 6.',2)]})
    text, citations = render_summary_json(answer.content, collect_candidates(turn), turn.requested_parts)
    assert 'Queen' in text and 'MD2' in text and len(citations) == 2
    assert [c['document_id'] for c in citations] == [doc['id'] for doc in turn.evidence_store['e1']['documents']]


def test_other_cultivar_is_not_an_answer_to_requested_cultivar():
    turn = schedules()
    with pytest.raises(ValueError, match='REQUEST_SCOPE_MISMATCH'):
        render_summary_json(encoded({'r1':[('Dứa MD2 bón 200 g/cây urê ở tháng 6.',2)]}).content,
                            collect_candidates(turn), {'r1':'Lịch bón dứa Queen'})


def test_document_title_alone_is_not_a_technical_answer():
    turn = schedules()
    with pytest.raises(ValueError, match='TITLE_AS_ANSWER'):
        render_summary_json(encoded({'r1':[('Tài liệu MD2',2)]}).content,
                            collect_candidates(turn), turn.requested_parts)


@pytest.mark.asyncio
async def test_partial_detail_preserves_facts_in_same_requested_part():
    turn = make_turn('Đất trồng dứa MD2 phù hợp pH 5,6–6,0.')
    turn.requested_parts = {'r1':'pH và thời điểm thu hoạch'}
    turn.complete_model_decision.return_value = NS(content=json.dumps({'r1':{
        'statements':[{'text':'Dứa MD2 phù hợp pH 5,6–6,0.','source_index':1}],
        'missing_details':['Thời điểm thu hoạch']}}))
    await synthesize_knowledge(turn)
    assert '5,6–6,0' in turn.knowledge_summary
    assert turn.knowledge_synthesis_outcome['kind'] == 'missing_sources'
    assert 'Thời điểm thu hoạch' in turn.knowledge_missing_parts['r1']
    assert turn.knowledge_synthesis_outcome['answered_parts'] == ['r1']
    assert len(turn.knowledge_summary_citations) == 1


@pytest.mark.parametrize('claim',[
    'Dứa MD2 bón toàn bộ lượng đạm còn lại và 1/3 lượng kali ở tháng 2.',
    'Dứa MD2 bón toàn bộ lượng lân còn lại và 1/3 lượng kali ở tháng 2.',
    'Dứa MD2 bón 2/3 lượng đạm và 1/3 lượng kali ở tháng 2.',
])
def test_ocr_typo_or_fraction_must_not_change_fertilizer_share(claim):
    turn = make_turn('Lần 1, tháng 2: bón toàn bộ lượng lần còn lại, 1/3 lượng đạm và 1/3 lượng kali.')
    turn.evidence_store['e1']['documents'][0]['source'] = '201905_TLNN_Dua_MD2'
    with pytest.raises(ValueError, match='FERTILIZER_SHARE'):
        render_summary_json(encoded({'r1':[(claim,1)]}).content, collect_candidates(turn), {'r1':'Chia lượng phân MD2'})


def test_fertilizer_names_remain_bound_to_their_own_amounts():
    turn = make_turn('Dứa MD2 bón 100 g urê và 50 g KCl ở tháng 2.')
    with pytest.raises(ValueError, match='FERTILIZER_RATE'):
        render_summary_json(encoded({'r1':[('Dứa MD2 bón 50 g urê và 100 g KCl ở tháng 2.',1)]}).content,
                            collect_candidates(turn), {'r1':'Lịch bón MD2'})


def test_correct_table_row_and_cultivar_in_filename_are_retained():
    turn = make_turn('# Dứa Queen\n| Tháng | Liều urê |\n| 2 | 100 g/cây |\n| 6 | 200 g/cây |')
    turn.evidence_store['e1']['documents'][0]['source'] = 'Quy_trinh_Queen_2020'
    text, citations = render_summary_json(encoded({'r1':[('Bón 100 g/cây urê ở tháng 2.',1)]}).content,
                                          collect_candidates(turn), {'r1':'Lịch bón Queen'})
    assert 'Dứa Queen:' in text and '100 g/cây' in text and len(citations) == 1


def test_pdf_line_wraps_do_not_break_valid_fraction_grounding():
    turn = make_turn('Lần 1: Bón giai đoạn đậu quả, với lượng 20% phân đạm + 40% lượng phân\nkali.\n'
                     'Lần 2: Bón 20% phân đạm + 60% lượng phân kali.')
    text,citations = render_summary_json(encoded({'r1':[
        ('Lần 1 bón giai đoạn đậu quả: 20% phân đạm và 40% lượng phân kali.',1)]}).content,
        collect_candidates(turn),{'r1':'Chia phân'})
    assert '20%' in text and '40%' in text and citations
    with pytest.raises(ValueError,match='FERTILIZER_(?:SHARE|RATE)'):
        render_summary_json(encoded({'r1':[
            ('Lần 1 bón 40% phân đạm và 20% lượng phân kali.',1)]}).content,
            collect_candidates(turn),{'r1':'Chia phân'})


@pytest.mark.asyncio
async def test_cross_document_schedule_repair_keeps_timing_and_reads_same_document_for_shares():
    turn = make_turn()
    turn.state.original = 'Bón khi nào và đạm, kali chia thế nào?'
    turn.requested_parts = {'r1':'Bón khi nào','r2':'Đạm, kali chia thế nào'}
    turn.evidence_store['e1']['documents'] = [
        {'id':'doc-md2','source':'Quy trình dứa MD2','content':
         'Lần 1: Tháng 2 sau trồng, bón 1/3 lượng đạm và 1/3 lượng kali.'},
        {'id':'other-protocol','source':'Quy trình thời kỳ kinh doanh','content':
         'Lần 1: Bón giai đoạn đậu quả với 20% phân đạm và 40% lượng phân kali.'}]
    turn.complete_model_decision.side_effect = [encoded({
        'r1':[('Lần 1 bón tháng 2 sau trồng.',1)],
        'r2':[('Lần 1 bón giai đoạn đậu quả với 20% phân đạm và 40% lượng phân kali.',2)]}),
        encoded({'r1':[], 'r2':[('Lần 1 bón 1/3 lượng đạm và 1/3 lượng kali.',1)]})]
    await synthesize_knowledge(turn)
    assert turn.state.reason == 'ANSWER'
    assert 'tháng 2' in turn.knowledge_summary and '1/3' in turn.knowledge_summary
    assert '20%' not in turn.knowledge_summary and '40%' not in turn.knowledge_summary
    assert set(turn.knowledge_synthesis_outcome['answered_parts']) == {'r1','r2'}
    assert [c['document_id'] for c in turn.knowledge_summary_citations] == ['doc-md2']
    repair = json.loads(turn.complete_model_decision.call_args.args[0].messages[-1].content)
    assert repair['allowed_source_indices_by_part'] == {'r1':[1],'r2':[1]}


@pytest.mark.asyncio
async def test_missing_json_part_cannot_discard_the_other_supported_part():
    turn = make_turn()
    turn.complete_model_decision.side_effect = [encoded({'r1':[('Dứa MD2 phù hợp pH 5,6–6,0.',1)]}),TimeoutError()]
    await synthesize_knowledge(turn)
    assert '5,6–6,0' in turn.knowledge_summary and turn.knowledge_summary_citations
    assert turn.knowledge_missing_parts == {'r2':'độ dốc'}


@pytest.mark.asyncio
async def test_overlooked_fertilizer_part_gets_narrow_same_protocol_reread():
    turn = make_turn('Lần 1: Tháng 2 sau trồng, bón 1/3 lượng đạm và 1/3 lượng kali.')
    turn.requested_parts = {'r1':'Bón khi nào','r2':'Đạm, kali chia thế nào'}
    turn.state.original = 'Bón khi nào và đạm, kali chia thế nào?'
    partial = encoded({'r1':[('Lần 1 bón tháng 2 sau trồng.',1)],'r2':[]})
    turn.complete_model_decision.side_effect = [partial, partial,
        encoded({'r2':[('Lần 1 bón 1/3 lượng đạm và 1/3 lượng kali.',1)]})]
    await synthesize_knowledge(turn)
    assert turn.state.reason == 'ANSWER' and not turn.knowledge_missing_parts
    assert turn.complete_model_decision.await_count == 3
    assert 'tháng 2' in turn.knowledge_summary and '1/3 lượng đạm' in turn.knowledge_summary
    narrow = json.loads(turn.complete_model_decision.call_args.args[0].messages[-1].content)
    assert set(narrow['requested_parts']) == {'r2'} and len(narrow['sources']) == 1


def test_unclear_ocr_clause_is_omitted_without_guessing_a_fertilizer():
    turn = make_turn('Lần 1: Tháng 2 sau trồng, bón toàn bộ lượng lần còn lại, 1/3 lượng đạm và 1/3 lượng kali.')
    text,citations = render_summary_json(encoded({'r1':[
        ('Lần 1: Tháng 2 sau trồng, bón toàn bộ lượng lần còn lại, 1/3 lượng đạm và 1/3 lượng kali.',1)]}).content,
        collect_candidates(turn),{'r1':'Cách chia đạm, kali'})
    assert '1/3 lượng đạm' in text and 'toàn bộ lượng lần' not in text
    assert 'lân' not in text and citations
    assert 'lần còn lại' in turn.evidence_store['e1']['documents'][0]['content']


def test_unbound_knowledge_question_still_reaches_synthesis_without_business_obligations():
    turn = make_turn()
    turn.requested_parts['r3'] = 'Dữ liệu cảm biến mới nhất'
    turn.part_evidence = {'r1':['e1'],'r2':[],'r3':[]}
    payload = json.loads(synthesis_context(turn, collect_candidates(turn),512)[0].messages[-1].content)
    assert set(payload['requested_parts']) == {'r1','r2'}
