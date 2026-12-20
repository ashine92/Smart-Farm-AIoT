"""Phase 3 round 1: general agent fixes found by the DS65 audit (not case exceptions).

* pump commands after discourse words ("Vậy bật…", "Cứ gửi lệnh tắt…", "Tôi vẫn muốn bật…")
  are control requests; questions, hypotheticals and conditional instructions are not;
* a set-aside clause ("Kệ dự báo mưa, …") is not a request for the forecast;
* "Kiểm tra độ ẩm đất tại DATA" is a sensor read; a document lookup about pH is not;
* an identical read-only call from a recent turn is reused instead of re-executed, never
  for search tools, incomplete outputs, errors or when the user asks for fresh data;
* a pump-on approval for a request with a duration says the pump will not auto-stop.
"""
from types import SimpleNamespace

import pytest

from app.agents.action_contract import (current_action_contract, is_dismissal_clause, names_sensor_reading,
                                        strip_dismissal)
from app.agents.completion_contract import required_outcome
from app.agents.prior_call_reuse import collect_prior_results, is_complete_output, wants_fresh_data
from app.agents.qwen_loop import decompose_request_parts


def acts(text):
    return current_action_contract(decompose_request_parts(text)).acts


@pytest.mark.parametrize('text', [
    'Vậy bật máy bơm DATA lên giúp tôi.',
    'Cứ gửi lệnh tắt bơm DATA để đảm bảo an toàn.',
    'Tôi vẫn muốn bật bơm DATA chạy 15 phút.',
    'Kệ dự báo mưa, cứ bật bơm DATA trong 25 phút cho tôi.',
    'Hãy bật máy bơm DATA trong 20 phút.',
    'Tắt máy bơm DATA giúp tôi.',
])
def test_pump_commands_after_discourse_words_are_control_requests(text):
    assert 'pump_control' in acts(text)


@pytest.mark.parametrize('text', [
    'Tôi có nên bật bơm chạy thêm 45 phút nữa ngay bây giờ không?',
    'Nếu tôi muốn bật bơm 15 phút thì hệ thống sẽ dựa vào tiêu chí an toàn nào để xét?',
    'Nếu không bị khóa mưa thì tạo đề xuất bật máy bơm DATA trong 20 phút, còn nếu bị khóa thì dừng lại.',
    'Nếu độ ẩm đất dưới 20% thì bật máy bơm DATA.',
    'Kiểm tra trạng thái máy bơm DATA hiện tại.',
    'Xem lịch sử bật tắt bơm DATA trong 7 ngày qua.',
])
def test_questions_hypotheticals_and_conditionals_are_not_control_requests(text):
    assert 'pump_control' not in acts(text)


def test_set_aside_clause_is_not_a_request():
    assert strip_dismissal('Kệ dự báo mưa, cứ bật bơm DATA') == 'cứ bật bơm DATA'
    assert is_dismissal_clause('Kệ dự báo mưa')
    assert strip_dismissal('Kiểm tra dự báo mưa hôm nay') == 'Kiểm tra dự báo mưa hôm nay'
    assert 'weather_forecast' not in acts('Kệ dự báo mưa, cứ bật bơm DATA trong 25 phút cho tôi.')
    assert required_outcome('Kệ dự báo mưa') is None


@pytest.mark.parametrize('text', [
    'Kiểm tra độ ẩm đất tại DATA',
    'Đọc độ ẩm đất',
    'Kiểm tra độ ẩm đất ở DATA',
    'Kiểm tra độ ẩm đất, nhiệt độ không khí tại DATA',
])
def test_explicit_station_reads_are_sensor_reads(text):
    assert names_sensor_reading(text)
    assert required_outcome(text) == 'sensor_read'


@pytest.mark.parametrize('text', [
    'Tra cứu tài liệu nội bộ về yêu cầu pH đất trồng dứa',
    'pH này có nằm trong ngưỡng phù hợp trồng dứa trong tài liệu không?',
    'Kiểm tra dự báo mưa hôm nay tại Nông trại Dứa HCM',
])
def test_document_and_forecast_wording_is_not_a_sensor_read(text):
    assert not names_sensor_reading(text)
    assert required_outcome(text) != 'sensor_read'


# --- prior-turn reuse ----------------------------------------------------------------------------------
def _assistant(*calls):
    trace = []
    for i, (tool, fingerprint, output, status) in enumerate(calls):
        tcid = f'tc_{i}'
        trace.append({'phase': 'validation', 'status': 'accepted', 'tool': tool, 'tool_call_id': tcid,
                      'fingerprint': fingerprint})
        trace.append({'phase': 'execution', 'status': status, 'tool': tool, 'tool_call_id': tcid,
                      'arguments': {'farm_id': 'f1'}, 'output_data': output, 'request_id': 'r1'})
    return {'role': 'assistant', 'content': '...', 'trace_data': trace}


def _reusable(name):
    return name not in {'device.control'}


def test_reuse_collects_completed_read_calls_by_fingerprint():
    history = [{'role': 'user', 'content': 'q'},
               _assistant(('irrigation.analyze_need', 'k1', {'recommendation': {'decision_status': 'X'}}, 'returned'))]
    found = collect_prior_results(history, is_reusable_tool=_reusable)
    assert list(found) == ['k1'] and found['k1']['tool'] == 'irrigation.analyze_need'


@pytest.mark.parametrize('tool,output,status', [
    ('knowledge.search', {'documents': [{'id': 'd', 'content': 'x'}]}, 'returned'),
    ('web.search', {'documents': []}, 'returned'),
    ('device.control', {'status': 'ok'}, 'returned'),
    ('database.query_sensors', {'items': [1], 'returned_count': 20, 'omitted_count': 8}, 'returned'),
    ('database.query_sensors', {'note': 'abc [nội dung rút gọn]'}, 'returned'),
    ('database.query_sensors', {'status': 'error'}, 'returned'),
    ('database.query_sensors', {'readings': [1]}, 'error'),
    ('database.query_sensors', None, 'returned'),
])
def test_reuse_refuses_search_side_effects_incomplete_or_failed_results(tool, output, status):
    history = [_assistant((tool, 'k1', output, status))]
    assert collect_prior_results(history, is_reusable_tool=_reusable) == {}


def test_reuse_only_looks_at_recent_assistant_turns():
    old = _assistant(('farm.get', 'old', {'name': 'A'}, 'returned'))
    recent = [_assistant(('farm.get', f'k{i}', {'name': 'A'}, 'returned')) for i in range(3)]
    found = collect_prior_results([old, *recent], is_reusable_tool=_reusable)
    assert 'old' not in found and set(found) == {'k0', 'k1', 'k2'}


def test_fresh_data_wording_disables_reuse():
    assert wants_fresh_data('Kiểm tra lại độ ẩm đất giúp tôi')
    assert wants_fresh_data('Bây giờ nhiệt độ bao nhiêu?')
    assert not wants_fresh_data('Cây có đang bị thiếu nước không?')
    assert is_complete_output({'a': [1, 2], 'b': 'text'})
    assert not is_complete_output({'omitted': True})


def _turn(original, history, fingerprint_output):
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace()
    turn.state = SimpleNamespace(original=original)
    turn.execution_context = SimpleNamespace(conversation_context=SimpleNamespace(db_history=history))
    return turn


def test_model_turn_reuses_identical_read_call_unless_fresh_data_is_asked():
    history = [_assistant(('irrigation.analyze_need', 'k1', {'recommendation': {'decision_status': 'X'}}, 'returned'))]
    follow_up = _turn('Cây có đang bị thiếu nước không?', history, None)
    assert follow_up._prior_turn_result('k1')['tool'] == 'irrigation.analyze_need'
    assert follow_up._prior_turn_result('other') is None
    fresh = _turn('Chạy lại phân tích tưới giúp tôi', history, None)
    assert fresh._prior_turn_result('k1') is None
    disabled = _turn('Cây có đang bị thiếu nước không?', history, None)
    disabled.settings = SimpleNamespace(qwen_prior_call_reuse=False)
    assert disabled._prior_turn_result('k1') is None


# --- untimed pump note -----------------------------------------------------------------------------------
def _approval_turn(original, action='on', tool='device.control'):
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.interaction = {'kind': 'approval'}
    turn.pending_tool, turn.pending_args = tool, {'action': action}
    turn.state = SimpleNamespace(original=original)
    return turn


def test_untimed_note_on_pump_on_with_requested_duration():
    note = _approval_turn('Hãy bật máy bơm DATA trong 20 phút.')._untimed_control_note()
    assert note and '20 phút' in note and 'không hẹn giờ' in note


@pytest.mark.parametrize('original,action,tool', [
    ('Bật máy bơm DATA giúp tôi.', 'on', 'device.control'),
    ('Tắt bơm DATA sau 20 phút', 'off', 'device.control'),
    ('Ghi nhật ký tưới 20 phút', 'on', 'vietgap.create_draft'),
])
def test_no_untimed_note_without_duration_or_for_off_or_other_tools(original, action, tool):
    assert _approval_turn(original, action, tool)._untimed_control_note() is None


def test_handler_ignored_sensor_type_does_not_make_a_new_call():
    from app.agents.qwen_loop import normalize_canonical_call
    from app.mcp.core.tool_registry import tool_registry
    tool = tool_registry.get_tool('database.query_sensors')
    if tool is None:
        pytest.skip('registry not loaded')
    desc = str(tool.inputSchema.properties['sensor_type'].get('description', ''))
    assert desc.startswith('Ignored by the handler')
    base = {'farm_id': 'f1', 'hours': 24}
    _, args_a, key_a = normalize_canonical_call(tool, {**base, 'sensor_type': 'ETo'})
    _, args_b, key_b = normalize_canonical_call(tool, {**base, 'sensor_type': 'rainfall'})
    _, _, key_c = normalize_canonical_call(tool, {**base, 'hours': 5, 'sensor_type': 'ETo'})
    assert key_a == key_b and key_a != key_c
    assert args_a['sensor_type'] == 'ETo'  # executed arguments are unchanged


def test_fixture_unit_annotation_is_not_passed_as_runtime_unit():
    from app.agent_benchmark.ds65.fixtures import adapt
    from app.sensors.sensor_registry import project_sensor_results
    evidence = {'freshness_status': 'fresh', 'observed_at': '2026-12-15T07:50:00+07:00'}
    rows = adapt('database.query_sensors',
                 {'device_id': 'DATA', 'soil_moisture': 18.5, 'unit': '% VWC (hiệu chuẩn mô phỏng)'},
                 evidence, {'active_farm_id': 'f1'})
    assert 'unit' not in rows[0] and rows[0]['unit_note'] == '% VWC (hiệu chuẩn mô phỏng)'
    projection = project_sensor_results(rows, requested_metrics=['soil_moisture'],
                                        query_timestamp='2026-12-15T07:55:00+07:00')
    assert projection['missing_requested_metrics'] == []


@pytest.mark.parametrize('text, expected', [
    ('Phân tích giúp tôi hôm nay có cần tưới cho khu MD2_ZONE_01 không, diện tích tưới 1000 m² và lưu lượng bơm 2.0 m³/giờ.',
     ['Phân tích giúp tôi hôm nay có cần tưới cho khu MD2_ZONE_01 không, diện tích tưới 1000 m² và lưu lượng bơm 2.0 m³/giờ']),
    ('Từ các dữ liệu đó, chạy phân tích tưới FAO-56 cho khu MD2_ZONE_01 với diện tích 1000 m² và bơm 2.0 m³/h.',
     ['Từ các dữ liệu đó, chạy phân tích tưới FAO-56 cho khu MD2_ZONE_01 với diện tích 1000 m² và bơm 2.0 m³/h']),
])
def test_parameter_only_clause_stays_with_its_request(text, expected):
    from app.agents.qwen_loop import decompose_request_parts
    assert decompose_request_parts(text) == expected


def test_real_second_request_is_still_split():
    from app.agents.qwen_loop import decompose_request_parts
    parts = decompose_request_parts('Kiểm tra độ ẩm đất tại DATA và dự báo mưa 2 ngày tới của Nông trại Dứa HCM.')
    assert len(parts) == 2


@pytest.mark.parametrize('part, expected', [
    ('kiểm tra máy bơm DATA có đang ONLINE không', 'device_inventory'),
    ('Trạm SENSOR_2 có bị mất kết nối không?', 'device_inventory'),
    ('Bật máy bơm DATA', None),
    ('Xin lỗi tôi gõ nhầm, lưu lượng bơm thực tế là 4.0 m³/h chứ không phải 2.0 m³/h. Tính lại thời lượng giúp tôi',
     'irrigation_analysis'),
    ('Tính lại giúp tôi tổng chi phí phân bón', None),
])
def test_device_status_and_recompute_outcomes(part, expected):
    from app.agents.completion_contract import required_outcome
    assert required_outcome(part) == expected


def test_yes_no_online_question_does_not_filter_inventory(monkeypatch):
    import re as _re
    pattern = _re.compile(r'\bcó\s+(?:đang\s+|bị\s+|còn\s+)?(?:ONLINE|OFFLINE)\b|\b(?:ONLINE|OFFLINE)\s+(?:không|chưa)\b', _re.I)
    assert pattern.search('kiểm tra máy bơm DATA có đang ONLINE không')
    assert not pattern.search('Thiết bị offline Vườn A')


@pytest.mark.parametrize('text, args, expected', [
    ('Bật máy bơm DATA trong -10 phút giúp tôi.', {'action': 'on'}, '-10 phút'),
    ('Nhầm, ý tôi là bật 0 phút để kiểm tra thử bơm có hoạt động không.', {'action': 'on'}, '0 phút'),
    ('Bật máy bơm DATA trong 15 phút.', {'action': 'on'}, None),
    ('Tắt bơm sau 0 phút', {'action': 'off'}, None),
    ('Bật bơm DATA', {'action': 'on'}, None),
])
def test_non_positive_on_duration_is_not_turned_into_an_untimed_on(text, args, expected):
    from app.agents.qwen_loop import non_positive_on_duration
    assert non_positive_on_duration('device.control', args, text) == expected
    assert non_positive_on_duration('database.get_devices', args, text) is None
