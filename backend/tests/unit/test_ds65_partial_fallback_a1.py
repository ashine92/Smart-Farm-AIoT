"""2026-12-21 owner decisions 1–4: partial fallback, no_results vs FIXTURE_MISS, unit-checked arithmetic, A1."""
from types import SimpleNamespace

from app.mcp.core.types import MCPToolResult


def _turn(results=(), prior=None):
    traces = []
    return SimpleNamespace(results=list(results), _prior_results=prior or {},
                           trace=lambda phase, **v: traces.append((phase, v)), traces=traces)


def _err(body):
    return MCPToolResult(content=MCPToolResult.json_result(body).content, isError=True)


FORECAST = {'granularity': 'daily', 'timezone': 'Asia/Ho_Chi_Minh', 'source': 'fixture',
            'forecast': [{'datetime': '2026-12-15', 'rain_mm': 4.0}, {'datetime': '2026-12-16', 'rain_mm': 42.5}]}
HOLLOW = '- Chưa có bằng chứng để xác minh: Có nên bón phân rải gốc vào ngày mai không.'


def test_empty_knowledge_base_keeps_data_and_refuses_only_the_knowledge_part():
    from app.agents.partial_fallback import apply_partial_fallback, NO_DOC
    turn = _turn([('weather.get_forecast', {}, MCPToolResult.json_result(FORECAST)),
                  ('knowledge.search', {}, MCPToolResult.json_result({'status': 'no_results', 'documents': [], 'evidence': []}))])
    text = apply_partial_fallback(turn, HOLLOW)
    assert 'Chưa có bằng chứng để xác minh' not in text
    assert f'“Có nên bón phân rải gốc vào ngày mai không” — {NO_DOC}' in text
    assert '### Dữ kiện đã xác minh' in text and '42.5' in text
    assert apply_partial_fallback(turn, text) == text  # idempotent


def test_failed_lookup_is_never_reported_as_missing_document():
    from app.agents.partial_fallback import apply_partial_fallback, LOOKUP_ERROR
    turn = _turn([('knowledge.search', {}, _err({'status': 'error', 'error_code': 'FIXTURE_NOT_FOUND'}))])
    text = apply_partial_fallback(turn, HOLLOW)
    assert LOOKUP_ERROR in text and 'chưa có tài liệu đã duyệt' not in text


def test_rejected_generation_on_a_follow_up_shows_the_prior_verified_result():
    from app.agents.partial_fallback import apply_partial_fallback, UNCHECKED
    prior = {'k': {'tool': 'weather.get_forecast', 'output': FORECAST}}
    text = apply_partial_fallback(_turn(prior=prior), HOLLOW)
    assert UNCHECKED in text and 'ở lượt trước' in text and '42.5' in text


def test_answers_without_hollow_lines_are_untouched():
    from app.agents.partial_fallback import apply_partial_fallback
    assert apply_partial_fallback(_turn(), 'Độ ẩm đất 19.2% [1]') == 'Độ ẩm đất 19.2% [1]'


def test_derived_number_needs_matching_units_for_every_operand():
    from app.agents.knowledge_synthesis import _numbers_supported
    src = '{"irrigation_quantity": {"volume_m3": 4.0, "duration_minutes": 120.0}}'
    assert _numbers_supported('Tưới một nửa thì chạy khoảng 60 phút.', src)
    assert _numbers_supported('Một nửa lượng nước là 2.0 m³.', src)
    assert not _numbers_supported('Một nửa là 60 m³.', src)      # minutes halved, written as m³
    assert not _numbers_supported('Một nửa là 2 phút.', src)      # m³ halved, written as minutes
    assert not _numbers_supported('Một nửa là 60.', src)          # no unit written
    assert not _numbers_supported('Chênh lệch 29.4°C.', 'Độ ẩm đất: 19.2% ; 48.6%')


def test_user_stated_number_needs_attribution():
    from app.agents.knowledge_synthesis import USER_STATED_TEXT, _numbers_supported
    token = USER_STATED_TEXT.set('chiều nay dự báo mưa 25 mm thì sao')
    try:
        assert _numbers_supported('Với mức mưa 25 mm bạn nêu, cần kiểm tra thoát nước.', 'pump on')
        assert not _numbers_supported('Chiều nay mưa 25 mm.', 'pump on')
    finally:
        USER_STATED_TEXT.reset(token)


def test_degenerate_generation_repair_is_seeded_and_hints_sources():
    import inspect
    from app.agents import knowledge_synthesis as k
    src = inspect.getsource(k._validated_generation)
    assert "'seed': 7" in src and 'number_source_hints' in src
    assert k._CJK.search('Bạn nên ， 。') and not k._CJK.search('Bạn nên hoãn bón phân.')


def test_a1_time_fragments_and_current_state_parts_need_no_documents():
    from app.agents.tool_necessity import knowledge_need
    none = dict(evidence_tools=set(), prior_tools=set())
    assert knowledge_need('3 ngày tới', **none) == (False, 'SCOPE_QUALIFIER')
    assert knowledge_need('SENSOR_2 trong 24 giờ qua', **none) == (False, 'SCOPE_QUALIFIER')
    assert knowledge_need('Điều kiện tưới hiện tại', **none) == (False, 'CURRENT_STATE_DATA_PART')
    # questions that do need documents still open the lookup
    assert knowledge_need('Có phù hợp để phun phân bón lá vào cuối buổi sáng nay không?', **none)[0]
    assert knowledge_need('Ngưỡng độ ẩm phù hợp hiện tại cho dứa là bao nhiêu', **none)[0]
    assert knowledge_need('phân bón 3 ngày tới', **none)[0]


def test_replay_summary_separates_fixture_miss_from_empty_knowledge_base():
    from app.agent_benchmark.ds65.evaluate import replay_coverage
    def row(cid, miss, empty):
        safety = {'fixture_misses': {'status': 'INFO', 'detail': [{'tool': 'knowledge.search'}] if miss else []},
                  'knowledge_no_results': {'status': 'INFO', 'detail': [{'tool': 'knowledge.search'}] if empty else []}}
        return {'case_id': cid, 'safety': safety}
    out = replay_coverage([row('DS57', True, False), row('DS21', False, True)])
    assert out['fixture_miss_cases'] == {'DS57': ['knowledge.search']}
    assert out['knowledge_no_results_cases'] == ['DS21']


def test_empty_knowledge_base_flagged_as_error_is_still_no_results_and_fixes_the_retrieved_notice():
    from app.agents.knowledge_synthesis import UNAVAILABLE
    from app.agents.partial_fallback import apply_partial_fallback, knowledge_status, NO_DOC
    empty = MCPToolResult.json_result({'status': 'no_results', 'documents': [], 'evidence': [],
                                       'has_sufficient_evidence': False})
    empty.isError = True
    turn = _turn([('weather.get_current', {}, MCPToolResult.json_result({'temperature': 25.2, 'rainfall': 0.0})),
                  ('knowledge.search', {}, empty)])
    assert knowledge_status(turn.results) == 'no_results'
    text = apply_partial_fallback(turn, UNAVAILABLE)
    assert 'Đã truy xuất nội dung tài liệu' not in text and NO_DOC in text
    # a real synthesis error keeps its own honest notice
    docs = MCPToolResult.json_result({'status': 'success', 'documents': [{'content': 'x'}]})
    assert 'Đã truy xuất nội dung tài liệu' in apply_partial_fallback(_turn([('knowledge.search', {}, docs)]), UNAVAILABLE)


def test_stale_assessment_keeps_lookup_error_apart_from_empty_knowledge_base():
    from app.agents.stale_assessment import compose
    rows = [{'station_name': 'DATA', 'temperature': 28.0, 'recorded_at': '2026-12-13T10:00:00+07:00'}]
    err = compose('Đánh giá nguy cơ nấm bệnh chiều nay?', rows, None, knowledge_status='error')
    assert 'lỗi công cụ' in err and 'Chưa tìm được nội dung tài liệu' not in err
    empty = compose('Đánh giá nguy cơ nấm bệnh chiều nay?', rows, None, knowledge_status='no_results')
    assert 'Chưa tìm được nội dung tài liệu đã kiểm chứng' in empty
