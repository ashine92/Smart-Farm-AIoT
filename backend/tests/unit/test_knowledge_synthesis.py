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


def _make_prior_sensor_turn(
    *,
    farm_id=None,
    prior_farm_id=None,
    query='So với ngưỡng độ ẩm đất tối ưu cho dứa MD2 thì mức này có đáng lo không?',
    doc_content='Độ ẩm đất tối ưu cho dứa MD2 trong giai đoạn sinh trưởng là 25–35%.',
    prior_user_text='Đọc độ ẩm đất và nhiệt độ không khí tại trạm DATA',
    trace_status='returned',
    trace_phase='execution',
    sensor_records=None,
    trace_override=...,
    current_time='2026-12-16T10:05:00+07:00',
    selected_device_id=None,
):
    active_fid = farm_id or uuid4()
    step_fid = prior_farm_id or active_fid
    records = (
        [
            {
                'id': 'tb-1-DATA',
                'device_id': 'tb-station-data',
                'tb_device_id': 'tb-station-data',
                'station_name': 'DATA',
                'farm_id': str(step_fid),
                'is_online': True,
                'soil_moisture': 28.5,
                'temperature': 31.0,
                'recorded_at': '2026-12-16T10:00:00+07:00',
                'provenance': {
                    'source': 'thingsboard_live',
                    'query_timestamp': '2026-12-16T10:01:00+07:00',
                },
            }
        ]
        if sensor_records is None
        else sensor_records
    )
    default_trace = [
        {
            **({'phase': trace_phase} if trace_phase is not None else {}),
            'tool': 'database.query_sensors',
            'arguments': {'farm_id': str(step_fid), 'device_id': 'DATA', 'hours': 24},
            'status': trace_status,
            'output_data': records,
            'provenance': {
                'execution_id': str(uuid4()),
                'status': 'returned' if trace_status in {'returned', 'success'} else trace_status,
                'retrieved_at': '2026-12-16T10:01:00+07:00',
                'scope': {'farm_id': str(step_fid)},
                'data_sources': [{'source_id': 'src_tb_prior_1'}],
            },
        }
    ]
    db_history = [
        {'role': 'user', 'content': prior_user_text},
        {
            'role': 'assistant',
            'content': 'Độ ẩm đất tại trạm DATA là 28.5% và nhiệt độ không khí là 31.0°C.',
            'trace_data': default_trace if trace_override is ... else trace_override,
        },
    ]
    turn = make_turn(doc_content)
    turn.cfg = lambda key, default: 8192 if key == 'qwen_tool_selection_num_ctx' else default
    turn.state.original = query
    turn.requested_parts = {'r1': query}
    turn.current_time = current_time
    turn.selected_device_id = selected_device_id
    turn.execution_context = NS(
        identity=NS(conversation_id='conv-cross-turn-1', created_at_iso=current_time),
        authorization=NS(allowed_farm_ids={active_fid}),
        farm_context=NS(
            active_farm_id=active_fid,
            active_farm_name='Nông trại Dứa HCM',
            matched_device_mentions=[],
        ),
        conversation_context=NS(db_history=db_history),
    )
    return turn


@pytest.mark.asyncio
@pytest.mark.parametrize('trace_status,trace_phase', [('returned', 'execution'), ('success', None)])
async def test_prior_turn_telemetry_happy_path_synthesizes_and_cites_both_sources(trace_status, trace_phase):
    turn = _make_prior_sensor_turn(trace_status=trace_status, trace_phase=trace_phase)
    candidates = collect_candidates(turn)
    assert [c.source_type.value for c in candidates] == ['rag_document', 'iot_telemetry', 'iot_telemetry']
    soil_idx = next(i for i, c in enumerate(candidates, 1) if c.metric_key == 'soil_moisture')
    soil_cand = candidates[soil_idx - 1]
    assert soil_cand.station_name == 'DATA'
    assert soil_cand.device_id == 'tb-station-data'
    assert soil_cand.value == 28.5 and soil_cand.unit == '%'
    assert soil_cand.recorded_at == '16/12/2026 10:00:00'
    assert '24 giờ' in (soil_cand.query_window or '')
    assert soil_cand.provenance_source_ids == ['src_tb_prior_1']

    history, _ = synthesis_context(turn, candidates, 768)
    ctx_payload = json.loads(history.messages[-1].content)
    assert ctx_payload['cross_turn_comparison']['compatible'] is True
    assert ctx_payload['cross_turn_comparison']['compatible_metrics'] == ['soil_moisture']
    iot_src = next(
        s for s in ctx_payload['sources']
        if s.get('source_kind') == 'prior_turn_iot_telemetry'
        and s['telemetry_metadata']['metric_key'] == 'soil_moisture'
    )
    assert iot_src['telemetry_metadata']['station_name'] == 'DATA'

    turn.complete_model_decision.return_value = NS(content=json.dumps({
        'r1': {
            'statements': [
                {
                    'text': 'Số đo ở lượt trước tại trạm DATA lúc 16/12/2026 10:00:00 ghi nhận độ ẩm đất đạt 28.5%.',
                    'source_index': soil_idx,
                },
                {
                    'text': 'Theo tài liệu kỹ thuật dứa MD2, ngưỡng độ ẩm đất tối ưu trong giai đoạn sinh trưởng là 25–35%.',
                    'source_index': 1,
                },
                {
                    'text': 'Đối chiếu độ ẩm đất 28.5% đo ở lượt trước tại trạm DATA với ngưỡng độ ẩm đất tối ưu 25–35% của dứa MD2, mức đo này nằm trong khoảng phù hợp.',
                    'source_index': 1,
                    'compared_source_index': soil_idx,
                },
            ]
        }
    }, ensure_ascii=False))
    await synthesize_knowledge(turn)
    assert turn.state.reason == 'ANSWER'
    assert '[1]' in turn.knowledge_summary and '[2]' in turn.knowledge_summary
    assert '28.5%' in turn.knowledge_summary and '25–35%' in turn.knowledge_summary
    assert len(turn.knowledge_summary_citations) == 2
    cited_types = {c['source_type'] for c in turn.knowledge_summary_citations}
    assert cited_types == {'rag_document', 'iot_telemetry'}
    cited_iot = next(c for c in turn.knowledge_summary_citations if c['source_type'] == 'iot_telemetry')
    assert cited_iot['metric_key'] == 'soil_moisture'
    assert cited_iot['station_name'] == 'DATA'
    assert cited_iot['recorded_at'] == '16/12/2026 10:00:00'


def test_standalone_query_without_prior_reference_does_not_inject_prior_telemetry():
    turn = _make_prior_sensor_turn(query='Độ ẩm đất tối ưu cho dứa MD2 trong giai đoạn sinh trưởng là bao nhiêu?')
    candidates = collect_candidates(turn)
    assert len(candidates) == 1
    assert candidates[0].source_type.value == 'rag_document'


@pytest.mark.asyncio
async def test_metric_mismatch_blocks_comparison_verdict_optimal_promotion_and_intervention():
    turn = _make_prior_sensor_turn(
        query='So với ngưỡng độ ẩm tối ưu cho dứa MD2 thì mức này có đáng lo không?',
        doc_content='Độ ẩm không khí trung bình năm tại vùng trồng dứa đạt 75–80%.',
    )
    candidates = collect_candidates(turn)
    soil_idx = next(i for i, c in enumerate(candidates, 1) if c.metric_key == 'soil_moisture')

    # 1. Direct guardrails reject cross-metric verdict, optimal promotion of annual average, and unsupported irrigation advice
    for bad_payload, expected_err in [
        (
            {'r1': {'statements': [{'text': 'Độ ẩm đất 28.5% tại trạm DATA thấp hơn ngưỡng 75–80% nên rất đáng lo.', 'source_index': 1, 'compared_source_index': soil_idx}]}},
            'SYNTHESIS_INCOMPATIBLE_METRIC_COMPARISON',
        ),
        (
            {'r1': {'statements': [{'text': 'Tài liệu nêu ngưỡng độ ẩm không khí tối ưu tại vùng trồng dứa là 75–80%.', 'source_index': 1}]}},
            'SYNTHESIS_UNSUPPORTED_OPTIMAL_CLAIM',
        ),
        (
            {'r1': {'statements': [{'text': 'Độ ẩm đất tại trạm DATA là 28.5% nên cần bật bơm tưới bổ sung ngay.', 'source_index': soil_idx}]}},
            'SYNTHESIS_UNSUPPORTED_INTERVENTION',
        ),
    ]:
        with pytest.raises(ValueError, match=expected_err):
            render_summary_json(
                json.dumps(bad_payload, ensure_ascii=False),
                candidates,
                {'r1': turn.state.original},
                original_request=turn.state.original,
            )

    # 2. Full synthesis pass: pass 1 attempts an invalid worry conclusion -> rejected; repair pass reports separate facts only
    turn.complete_model_decision.side_effect = [
        NS(content=json.dumps({
            'r1': {
                'statements': [
                    {
                        'text': 'Số đo độ ẩm đất 28.5% tại trạm DATA không đáng lo so với mức 75–80%.',
                        'source_index': soil_idx,
                    }
                ]
            }
        }, ensure_ascii=False)),
        NS(content=json.dumps({
            'r1': {
                'statements': [
                    {
                        'text': 'Số đo ở lượt trước tại trạm DATA lúc 16/12/2026 10:00:00 ghi nhận độ ẩm đất là 28.5%.',
                        'source_index': soil_idx,
                    },
                    {
                        'text': 'Tài liệu truy xuất chỉ ghi nhận độ ẩm không khí trung bình năm tại vùng trồng dứa đạt 75–80%.',
                        'source_index': 1,
                    },
                ],
                'missing_details': ['Tài liệu ngưỡng độ ẩm đất tối ưu cho dứa MD2 hoặc số đo cảm biến độ ẩm không khí'],
            }
        }, ensure_ascii=False)),
    ]
    await synthesize_knowledge(turn)
    summary_low = turn.knowledge_summary.lower()
    assert 'không thể so sánh trực tiếp' in summary_low
    assert 'chưa đủ bằng chứng để kết luận' in summary_low
    assert 'độ ẩm đất' in summary_low and 'độ ẩm không khí' in summary_low
    assert 'đáng lo' not in summary_low
    assert 'ngưỡng tối ưu' not in summary_low
    assert turn.state.reason == 'SYNTHESIS_PARTIAL'
    assert len(turn.knowledge_summary_citations) == 2


@pytest.mark.parametrize('invalid_case', [
    'error_status',
    'pending_status',
    'missing_output',
    'different_farm',
    'different_device',
    'assistant_prose_only',
    'tampered_artifact',
])
def test_invalid_prior_traces_are_never_used_as_evidence(invalid_case, tmp_path, monkeypatch):
    farm_a = uuid4()
    farm_b = uuid4()
    kwargs = {'farm_id': farm_a}

    if invalid_case == 'error_status':
        kwargs['trace_status'] = 'error'
    elif invalid_case == 'pending_status':
        kwargs['trace_status'] = 'pending_confirmation'
    elif invalid_case == 'missing_output':
        kwargs['sensor_records'] = []
    elif invalid_case == 'different_farm':
        kwargs['prior_farm_id'] = farm_b
    elif invalid_case == 'different_device':
        kwargs['query'] = 'Ở trạm SENSOR_2, so với ngưỡng độ ẩm đất tối ưu cho dứa MD2 thì mức này có đáng lo không?'
    elif invalid_case == 'assistant_prose_only':
        kwargs['trace_override'] = None
    elif invalid_case == 'tampered_artifact':
        monkeypatch.setenv('TOOL_EVIDENCE_DIR', str(tmp_path))
        exec_id = str(uuid4())
        (tmp_path / f'{exec_id}.json').write_text('{"tampered": true}', encoding='utf-8')
        kwargs['trace_override'] = [
            {
                'phase': 'execution',
                'tool': 'database.query_sensors',
                'arguments': {'farm_id': str(farm_a)},
                'status': 'returned',
                'output_data': None,
                'provenance': {
                    'execution_id': exec_id,
                    'status': 'returned',
                    'scope': {'farm_id': str(farm_a)},
                    'evidence_artifact': {
                        'execution_id': exec_id,
                        'sha256': '0' * 64,
                        'completeness': 'full_redacted',
                    },
                },
            }
        ]

    turn = _make_prior_sensor_turn(**kwargs)
    candidates = collect_candidates(turn)
    assert [c.source_type.value for c in candidates] == ['rag_document']

    # Attempting to cite the 28.5% figure from assistant prose / invalid trace fails number grounding
    with pytest.raises(ValueError, match='SYNTHESIS_UNSUPPORTED_NUMBER'):
        render_summary_json(
            json.dumps({'r1': {'statements': [{'text': 'Độ ẩm đất tại trạm DATA là 28.5%.', 'source_index': 1}]}}, ensure_ascii=False),
            candidates,
            {'r1': turn.state.original},
        )


@pytest.mark.asyncio
async def test_stale_prior_telemetry_is_marked_historical_and_rejects_current_state_claims():
    stale_records = [
        {
            'id': 'tb-old-DATA',
            'device_id': 'tb-station-data',
            'tb_device_id': 'tb-station-data',
            'station_name': 'DATA',
            'is_online': False,
            'soil_moisture': 28.5,
            'recorded_at': '2026-12-15T08:00:00+07:00',
            'provenance': {
                'source': 'thingsboard_live',
                'query_timestamp': '2026-12-15T08:02:00+07:00',
            },
        }
    ]
    farm_id = uuid4()
    stale_records[0]['farm_id'] = str(farm_id)
    turn = _make_prior_sensor_turn(
        farm_id=farm_id,
        sensor_records=stale_records,
        current_time='2026-12-16T10:30:00+07:00',
    )
    candidates = collect_candidates(turn)
    soil_cand = next(c for c in candidates if c.source_type.value == 'iot_telemetry')
    assert soil_cand.freshness_status == 'STALE_OUT_OF_WINDOW'
    assert soil_cand.parameters_summary['is_stale'] is True
    assert 'lịch sử' in (soil_cand.freshness_label_vi or '').lower()
    assert 'không phải trạng thái hiện tại' in soil_cand.snippet.lower()

    # Pass 1 tries to call stale reading "Hiện trạng / Hiện tại đang là" -> rejected with SYNTHESIS_STALE_AS_CURRENT_STATE;
    # Pass 2 repairs to historical timestamped framing -> succeeds.
    with pytest.raises(ValueError, match='SYNTHESIS_STALE_AS_CURRENT_STATE'):
        render_summary_json(
            json.dumps({
                'r1': {
                    'statements': [
                        {'text': 'Hiện trạng độ ẩm đất tại trạm DATA đang là 28.5%.', 'source_index': 2}
                    ]
                }
            }, ensure_ascii=False),
            candidates,
            {'r1': turn.state.original},
        )

    turn.complete_model_decision.side_effect = [
        NS(content=json.dumps({
            'r1': {
                'statements': [
                    {'text': 'Hiện tại độ ẩm đất tại trạm DATA đang ở mức 28.5%.', 'source_index': 2}
                ]
            }
        }, ensure_ascii=False)),
        NS(content=json.dumps({
            'r1': {
                'statements': [
                    {
                        'text': 'Số đo lịch sử ở lượt trước tại trạm DATA ghi nhận lúc 15/12/2026 08:00:00 là độ ẩm đất đạt 28.5% (dữ liệu đã cũ, không phải hiện trạng).',
                        'source_index': 2,
                    },
                    {
                        'text': 'Tài liệu kỹ thuật quy định ngưỡng độ ẩm đất tối ưu cho dứa MD2 trong giai đoạn sinh trưởng là 25–35%.',
                        'source_index': 1,
                    },
                    {
                        'text': 'Tại thời điểm đo lịch sử 15/12/2026 08:00:00, độ ẩm đất 28.5% tại trạm DATA nằm trong ngưỡng tối ưu 25–35% của dứa MD2, tuy nhiên cần đọc lại cảm biến mới để đánh giá trạng thái hiện tại.',
                        'source_index': 1,
                        'compared_source_index': 2,
                    },
                ]
            }
        }, ensure_ascii=False)),
    ]
    await synthesize_knowledge(turn)
    assert turn.state.reason == 'ANSWER'
    assert turn.complete_model_decision.await_count == 2
    assert '15/12/2026 08:00:00' in turn.knowledge_summary
    assert 'số đo lịch sử' in turn.knowledge_summary.lower()
    assert len(turn.knowledge_summary_citations) == 2


def test_prior_turn_telemetry_loads_hash_verified_full_evidence_artifact(tmp_path, monkeypatch):
    from app.core.tool_evidence import save_result
    from app.mcp.core.types import MCPToolResult

    monkeypatch.setenv('TOOL_EVIDENCE_DIR', str(tmp_path))
    farm_id = uuid4()
    exec_id = str(uuid4())
    full_records = [
        {
            'id': 'tb-art-1',
            'device_id': 'tb-station-data',
            'station_name': 'DATA',
            'farm_id': str(farm_id),
            'is_online': True,
            'soil_moisture': 27.4,
            'recorded_at': '2026-12-16T10:02:00+07:00',
            'provenance': {'source': 'thingsboard_live', 'query_timestamp': '2026-12-16T10:03:00+07:00'},
        }
    ]
    res = MCPToolResult.json_result(full_records)
    res.provenance = {
        'execution_id': exec_id,
        'status': 'returned',
        'retrieved_at': '2026-12-16T10:03:00+07:00',
        'scope': {'farm_id': str(farm_id)},
        'data_sources': [{'source_id': 'src_artifact_1'}],
    }
    receipt = save_result(
        exec_id,
        'database.query_sensors',
        {'farm_id': str(farm_id), 'device_id': 'DATA', 'hours': 24},
        res,
        NS(request_id='req-prev', conversation_id='conv-cross-turn-1'),
    )
    trace = [
        {
            'phase': 'execution',
            'tool': 'database.query_sensors',
            'arguments': {'farm_id': str(farm_id), 'device_id': 'DATA', 'hours': 24},
            'status': 'returned',
            'output_data': {'items': [], 'omitted_count': 1},
            'provenance': {**res.provenance, 'evidence_artifact': receipt},
        }
    ]
    turn = _make_prior_sensor_turn(farm_id=farm_id, trace_override=trace)
    candidates = collect_candidates(turn)
    soil_cand = next(c for c in candidates if c.source_type.value == 'iot_telemetry')
    assert soil_cand.value == 27.4
    assert soil_cand.execution_id == exec_id
    assert soil_cand.provenance_source_ids == ['src_artifact_1']


