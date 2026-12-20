"""2026-12-20 review group C: boundary tests (weather now vs today's forecast, duration vs read window,
parameters across turns, schema-true arguments, user-reported readings, refused doses)."""
from types import SimpleNamespace

from app.agents.action_contract import (current_action_contract, is_fault_conditioned_pump_advice,
                                        is_weather_current_clause, is_weather_forecast_clause, words)
from app.agents.completion_contract import required_outcome
from app.agents.tool_necessity import named_data_kinds


# --- current weather vs today's forecast ---------------------------------------------------------------
def test_max_temperature_today_is_a_daily_forecast_not_current_weather():
    q = words('Kiểm tra xem hôm nay nhiệt độ tối đa và độ ẩm ngoài trời ở Nông trại Dứa HCM thế nào.')
    assert is_weather_forecast_clause(q) and not is_weather_current_clause(q)
    assert named_data_kinds('hôm nay nhiệt độ tối đa và độ ẩm ngoài trời') == {'weather_forecast'}


def test_current_wind_speed_reads_current_weather_besides_the_forecast():
    q = words('Kiểm tra tốc độ gió hiện tại và dự báo 12 giờ tới ở Nông trại Dứa HCM.')
    assert is_weather_current_clause(q) and is_weather_forecast_clause(q)


def test_outdoor_is_a_place_not_a_time():
    assert named_data_kinds('Thời tiết ngoài trời hiện tại có mưa không?') == {'weather_current'}
    assert 'weather_current' in named_data_kinds('Thời tiết ngoài trời thế nào?')  # no time cue: current default


# --- duration vs read window ---------------------------------------------------------------------------
def test_reported_duration_is_not_a_minute_read_window():
    from app.agents.qwen_loop import is_minute_window, sensor_window_hours
    assert not is_minute_window('Lịch sử bơm báo relay vừa bật 45 phút sáng nay mà độ ẩm đất không tăng')
    assert not is_minute_window('Tôi có nên bật bơm chạy thêm 45 phút nữa không?')
    assert is_minute_window('Xem lịch sử bơm trong 1 phút vừa qua.')
    assert is_minute_window('dữ liệu 15 phút qua')
    assert sensor_window_hours('bật bơm 45 phút') is None


# --- arguments true to the schema ----------------------------------------------------------------------
def test_record_form_filters_need_grounding_in_the_users_words():
    from app.agents.qwen_loop import ungrounded_form_filters
    assert ungrounded_form_filters({'form_code': 'C3', 'plot_reference': 'Nông trại Dứa HCM'},
                                   'Xem nhật ký bón phân trong biểu mẫu VietGAP C3 của Nông trại Dứa HCM') == ['plot_reference']
    assert ungrounded_form_filters({'form_code': 'C3', 'plot_reference': 'Lô D01', 'start_date': '2026-12-01'},
                                   'Hai trạm chênh nhau, nên tin trạm nào') == ['plot_reference', 'start_date']
    assert ungrounded_form_filters({'form_code': 'C3', 'plot_reference': 'Lô D01', 'end_date': '2026-12-20'},
                                   'Xem C3 lô D01 từ ngày 1/12') == []


def test_named_record_kinds_serve_form_and_completeness_reads():
    assert named_data_kinds('Tôi cần xem lại nhật ký VietGAP C3 gần đây') == {'record_form'}
    assert named_data_kinds('Kiểm tra tình trạng hoàn thiện hồ sơ VietGAP') == {'record_completeness'}


# --- pump state contract, fault-conditioned advice -----------------------------------------------------
def test_pump_state_is_the_device_record_not_a_sensor_series():
    assert required_outcome('Kiểm tra trạng thái máy bơm DATA hiện tại.') is None
    assert named_data_kinds('Kiểm tra trạng thái máy bơm DATA hiện tại.') == {'device_inventory'}
    assert required_outcome('Độ ẩm đất hiện tại ở DATA?') == 'sensor_read'


def test_pump_advice_about_a_fault_is_not_a_water_balance_analysis():
    q = 'Nếu có cảnh báo rò rỉ hoặc lỗi kênh điều khiển, có nên bật bơm từ xa không?'
    assert 'irrigation_analysis' not in current_action_contract([q]).acts
    assert 'irrigation_analysis' in current_action_contract(['Hôm nay có nên bật bơm tưới không?']).acts
    assert is_fault_conditioned_pump_advice(words('có nên bật bơm khi độ ẩm không hề tăng'))


# --- parameters changed between turns ------------------------------------------------------------------
def _bind_env():
    ctx = SimpleNamespace(active_farm_id='f1', allowed_farm_ids=['f1'])
    inventory = SimpleNamespace(farms=[], devices=[])
    return ctx, inventory


def test_corrected_flow_keeps_the_area_stated_in_an_earlier_turn():
    from app.agents.irrigation_inputs import bind
    ctx, inventory = _bind_env()
    args = bind({'farm_id': 'f1'}, 'Xin lỗi, lưu lượng bơm thực tế là 4.0 m³/h chứ không phải 2.0 m³/h. Tính lại thời lượng.',
                ctx, inventory, earlier=['Phân tích tưới với diện tích 1000 m² và lưu lượng bơm 2.0 m³/h.'])
    assert args['irrigated_area_m2'] == 1000 and args['flow_rate_m3_h'] == 4.0
    assert ctx._irrigation_input_provenance == {'irrigated_area_m2': 'user_literal_earlier_turn', 'flow_rate_m3_h': 'user_literal'}


def test_no_earlier_statement_means_no_invented_input():
    from app.agents.irrigation_inputs import bind
    ctx, inventory = _bind_env()
    args = bind({'farm_id': 'f1', 'irrigated_area_m2': 500}, 'Tính lại thời lượng giúp tôi.', ctx, inventory, earlier=['Hôm nay có cần tưới không?'])
    assert 'irrigated_area_m2' not in args and 'flow_rate_m3_h' not in args


# --- user-reported readings are not re-read ------------------------------------------------------------
def test_user_reported_reading_and_comparison_without_unit_conversion():
    from app.agents.user_measurement import comparison_note, reported_measurement
    m = reported_measurement('Tôi vừa đo độ ẩm đất được 17%; Hãy so sánh với số đo mới rồi phân tích tình trạng tưới.')
    assert m == ('độ ẩm đất', 17.0, '%')
    assert reported_measurement('Độ ẩm đất ở DATA là bao nhiêu?') is None
    note = comparison_note(m, {'decision_status': 'NO_IRRIGATION_NEEDED', 'root_zone_depletion_mm': 7.2,
                               'readily_available_water_mm': 11.9})
    assert '17%' in note and 'Dr = 7.2 mm nhỏ hơn RAW = 11.9 mm' in note and 'Không quy đổi' in note


# --- refused dose, other parts kept --------------------------------------------------------------------
def test_dose_refusal_unit_and_other_evidence_kept():
    from app.agents.stale_assessment import asks_fertiliser_dose, compose_dose_refusal, dose_unit, evidence_sections
    q38 = 'Nếu tưới thì tôi hòa luôn phân NPK vào bồn tưới nhỏ giọt (fertigation) theo tỷ lệ bao nhiêu gam/lít là chuẩn?'
    q61 = 'Dựa vào C3 và cảm biến NPK đó, lập cho tôi lịch bón phân chi tiết 30 ngày tới (loại phân và số kg/ha từng tuần).'
    assert asks_fertiliser_dose(q38) and dose_unit(q38) == 'g/L'
    assert asks_fertiliser_dose(q61) and dose_unit(q61) == 'kg/ha'
    assert not asks_fertiliser_dose('Nếu không mưa thì tôi cho công nhân ra bón phân thúc ngay được không?')
    sections = evidence_sections({'k': {'tool': 'irrigation.analyze_need', 'output': {'recommendation': {
        'decision_status': 'IRRIGATION_RECOMMENDED', 'root_zone_depletion_mm': 13.2, 'readily_available_water_mm': 11.9,
        'irrigation_quantity': {'volume_m3': 5.0, 'duration_minutes': 150.0}}}},
        'f': {'tool': 'vietgap.get_form', 'output': {'rows': [{'activity_date': '2026-12-01', 'fertilizer_name': 'NPK 16-16-8',
                                                                'fertilizer_quantity': '20 kg/lô'}]}}})
    text = compose_dose_refusal([], unit='g/L', other_sections=sections)
    assert 'nên tưới (Dr = 13.2 mm, RAW = 11.9 mm); lượng nước tham khảo 5.0 m³ (~150 phút)' in text
    assert '2026-12-01: NPK 16-16-8, 20 kg/lô' in text and 'gam/lít' in text


# --- 2026-12-20 round 2: DS26, DS57, DS64 ------------------------------------------------------------
def test_farm_scope_clause_keeps_no_unrelated_read_open():
    from app.agents.tool_necessity import is_scope_qualifier, read_call_serves
    assert is_scope_qualifier('Với Nông trại Dứa HCM trong danh sách đó')
    assert not is_scope_qualifier('Với nông trại này, kiểm tra thiết bị')
    allowed, reason = read_call_serves(operation_kind='farm_profile', side_effect=False, requested_acts=[],
                                       unsatisfied_outcomes=[], untyped_parts=['Với Nông trại Dứa HCM trong danh sách đó'])
    assert (allowed, reason) == (False, 'TOOL_NOT_SERVING_ANY_PART')


def test_unit_follows_the_quantity_the_source_measures():
    from app.agents.knowledge_synthesis import unit_supported
    assert unit_supported('Nhiệt độ cao nhất 36.5°C.', 'weather temperature_max 36.5')
    assert unit_supported('Độ ẩm 72%.', 'độ ẩm không khí 72')
    assert not unit_supported('Lượng mưa 20%.', 'precipitation_mm 2.0')


def test_form_fixture_gets_the_runtime_projection_fields_only():
    from app.agent_benchmark.ds65.fixtures import adapt
    out = adapt('vietgap.get_form', {'form_code': 'C3', 'rows': [{'activity_date': '2026-12-08'}]}, {}, {})
    assert out['columns'][0] == 'Ngày thực hiện' and len(out['columns']) == 12
    assert out['rows'] == [{'activity_date': '2026-12-08'}] and out['total_records'] == 1


def test_runtime_form_projection_without_form_code_renders_its_rows():
    from app.agents.structured_results import render_structured
    from app.schemas.vietgap import C3TableProjection
    defaults = {k: f.default for k, f in C3TableProjection.model_fields.items() if k in ('title', 'standard_code', 'columns', 'footnotes')}
    text = render_structured('vietgap.get_form', {**defaults, 'header_info': {}, 'total_records': 1,
                             'rows': [{'activity_date': '2026-11-05', 'fertilizer_name': 'NPK', 'fertilizer_quantity': '25kg'}]})
    assert '| 2026-11-05 | NPK | 25kg |' in text


# --- 2026-12-20 judge analysis: E7, 2a, 2b, 2c -------------------------------------------------------------
_REBASE = {'reference_time': '2026-12-15T08:00:00+07:00', 'rebased_to': '2026-12-20T14:58:09+07:00',
           'delta_seconds': 457089.0, 'date_shift_days': 5}


def test_e7_reference_times_follow_the_fixture_delta_only():
    from app.agent_benchmark.ds65.evaluate import rebase_reference_text
    text = 'bật 06:00–06:30 sáng nay; C3 (01/12); 08/12/2026; 2026-12-15; gió 1.8–2.2 m/s; 19.2% vs 48.6%'
    assert rebase_reference_text(text, _REBASE) == ('bật 12:58–13:28 sáng nay; C3 (06/12); 13/12/2026; 2026-12-20; '
                                                    'gió 1.8–2.2 m/s; 19.2% vs 48.6%')
    assert rebase_reference_text(['khung 08:00', 'x'], _REBASE) == ['khung 14:58', 'x']
    assert rebase_reference_text('06:00', None) == '06:00'


def test_2a_named_arithmetic_on_cited_numbers_is_supported():
    from app.agents.knowledge_synthesis import _numbers_supported
    # 2026-12-21: operands need the result's unit in the source (owner decision 2).
    assert _numbers_supported('Hai trạm chênh lệch 29.4 điểm %.', 'DATA độ ẩm đất 19.2% SENSOR_2 độ ẩm đất 48.6%')
    assert not _numbers_supported('Hai trạm chênh lệch 29.4 điểm %.', 'DATA 19.2 SENSOR_2 48.6')  # no unit in source
    assert _numbers_supported('Tưới một nửa thì chạy khoảng 60 phút.', 'Thời gian tưới 120.0 phút')
    assert not _numbers_supported('Giá trị chung là 33.9%.', 'DATA 19.2 SENSOR_2 48.6')  # an average is not named arithmetic
    assert not _numbers_supported('Chạy khoảng 60 phút.', 'Thời gian tưới 120.0 phút')    # no half named


def test_2b_only_interpretive_sentences_are_interpreted():
    from types import SimpleNamespace
    from app.agents.qwen_loop import ModelTurn as QwenAgentTurn
    turn = SimpleNamespace(requested_parts={'r1': 'Liệt kê các thiết bị trong trang trại',
                                            'r2': 'cảnh báo đang hoạt động. Tôi nên kiểm tra mục nào trước?'},
                           INTERPRETIVE_INTENTS=QwenAgentTurn.INTERPRETIVE_INTENTS)
    assert QwenAgentTurn._interpretive_parts(turn) == {'r2': 'Tôi nên kiểm tra mục nào trước?'}


def test_2c_control_proposal_text_states_target_and_that_nothing_was_sent():
    from app.agents.operational_results import approval_summary
    text = approval_summary({'tool_name': 'device.control', 'device_name': 'DATA', 'channel_id': 'pump', 'pump_action': 'on',
                             'farm_name': 'Nông trại Dứa HCM', 'confirm_label': 'Xác nhận bật bơm'})
    assert 'bật bơm' in text and '**DATA**' in text and '**pump**' in text
    assert 'chờ bạn xác nhận' in text and 'chưa có lệnh nào được gửi' in text
    assert 'Xác nhận bật bơm' in text


def test_2b_numbers_the_user_stated_may_be_restated_only_inside_interpretation():
    from app.agents.knowledge_synthesis import USER_STATED_TEXT, _numbers_supported
    claim = 'Với mức mưa 25 mm bạn nêu, nên kiểm tra thoát nước.'
    bare = 'Chiều nay mưa 25 mm, nên kiểm tra thoát nước.'
    assert not _numbers_supported(claim, 'pump on 12:58 off 13:28')
    token = USER_STATED_TEXT.set('Nếu máy bơm vừa chạy sáng nay mà chiều nay dự báo mưa 25 mm thì tôi cần lưu ý gì?')
    try:
        assert _numbers_supported(claim, 'pump on 12:58 off 13:28')
        assert not _numbers_supported(bare, 'pump on 12:58 off 13:28')  # restated as if verified
    finally:
        USER_STATED_TEXT.reset(token)


def test_virtual_clock_keeps_local_time_of_day_and_restores():
    import datetime as dt
    import time
    from zoneinfo import ZoneInfo
    from app.agent_benchmark.ds65.virtual_clock import VirtualClock
    import app.agents.qwen_loop as ql
    ref = dt.datetime.fromisoformat('2026-12-15T08:00:00+07:00')
    real_before = dt.datetime
    with VirtualClock(ref):
        now = dt.datetime.now(ZoneInfo('Asia/Ho_Chi_Minh'))
        assert now.date() == dt.date(2026, 12, 15) and now.hour == 8
        assert abs(time.time() - ref.timestamp()) < 5
        assert dt.date.today() == dt.date(2026, 12, 15)
        assert isinstance(real_before.now(), dt.datetime)
        # data age is measured from the same instant
        assert round((now - dt.datetime.fromisoformat('2026-12-13T10:00:00+07:00')).total_seconds() / 3600) == 46
        if hasattr(ql, 'datetime') and isinstance(ql.datetime, type):
            assert ql.datetime.now(dt.timezone.utc).year == 2026 and ql.datetime.now(dt.timezone.utc).day == 15
    assert dt.datetime is real_before and abs(time.time() - real_before.now().timestamp()) < 5


def test_2c_proposal_text_reads_the_stored_pending_action_not_the_card():
    from types import SimpleNamespace
    from app.agents.operational_results import approval_summary
    from app.agents.qwen_loop import ModelTurn
    from app.core.action_confirmation import create_pending_action, decline_pending_action, get_pending_action
    farm = '11111111-1111-1111-1111-111111111111'
    action_id = create_pending_action('device.control', {'device_id': 'dev-1', 'action': 'off', 'channel_id': 'pump',
                                                          'farm_id': farm}, 'user-1', farm, session_id='s-1')
    inventory = SimpleNamespace(devices=[SimpleNamespace(id='dev-1', name='DATA')],
                                farms=[SimpleNamespace(id=farm, name='Nông trại Dứa HCM')])
    turn = SimpleNamespace(interaction={'kind': 'approval', 'action_id': action_id, 'device_name': 'KHAC',
                                        'pump_action': 'on', 'channel_id': 'valve'},
                           execution_context=SimpleNamespace(farm_context=SimpleNamespace(inventory=inventory)))
    view = ModelTurn._approval_view(turn)
    text = approval_summary(view)
    assert 'tắt bơm' in text and '**DATA**' in text and '**pump**' in text and 'KHAC' not in text
    assert 'chưa có lệnh nào được gửi' in text
    assert get_pending_action(action_id).status == 'PENDING'  # building the text never consumes the action
    assert approval_summary(ModelTurn._approval_view(SimpleNamespace(interaction={'kind': 'approval'}, execution_context=None))
                            ).startswith('Chưa thực hiện thao tác')


_HOURLY = {'granularity': 'hourly', 'coverage': {'complete': False, 'returned': 3, 'requested': 24},
           'forecast': [{'datetime': '2026-12-15T08:00+07:00', 'wind_speed_10m_ms': 1.8, 'precipitation_mm': 0.0},
                        {'datetime': '2026-12-15T10:00+07:00', 'wind_speed_10m_ms': 2.2, 'precipitation_mm': 0.0},
                        {'datetime': '2026-12-15T14:00+07:00', 'wind_speed_10m_ms': 6.4, 'precipitation_mm': 8.5}]}


def test_weather_window_reads_rows_of_the_asked_period_only():
    from datetime import datetime
    from app.agents.weather_window import window_answer
    now = datetime.fromisoformat('2026-12-15T08:00:00+07:00')
    text = window_answer('Khung giờ nào sáng nay ít gió và không mưa để kiểm tra vườn?', _HOURLY, now)
    assert '08:00 (gió 1.8 m/s, mưa 0.0 mm)' in text and '10:00 (gió 2.2 m/s, mưa 0.0 mm)' in text
    assert 'Gió thấp nhất trong các mốc đó: 1.8 m/s lúc 08:00' in text
    assert '14:00 (gió 6.4 m/s, mưa 8.5 mm)' in text.split('Ngoài')[1]
    assert 'không suy ra điều kiện cho giờ nằm giữa các mốc' in text
    # the forecast is from another day: nothing is chosen
    assert 'không có mốc nào' in window_answer('Khung giờ nào sáng nay không mưa?', _HOURLY,
                                               datetime.fromisoformat('2026-12-20T08:00:00+07:00'))
    assert window_answer('Dự báo thời tiết theo giờ thế nào?', _HOURLY, now) is None


def test_policy_facts_match_the_control_code():
    from app.agents.tool_necessity import system_policy_facts
    text = ' '.join(system_policy_facts())
    assert 'đất đang quá ẩm' not in text  # never emitted by the control path
    assert 'không được dùng để chặn lệnh bật bơm' in text and '0–60 phút' in text and 'không hẹn giờ' in text
    assert 'supports_timed_control' not in text and 'kênh bơm đã được cấu hình hỗ trợ tự đảo lệnh' in text


def test_comparison_signs_are_not_html():
    from app.agents.knowledge_synthesis import validate_summary
    import pytest
    with pytest.raises(ValueError, match='LINK_OR_HTML'):
        validate_summary('Xem <a href="x">đây</a> [1]', [])
    try:
        validate_summary('Khóa khi Dr <= 0 mm hoặc mưa (>= 15 mm) [1]', [])
    except ValueError as exc:
        assert 'LINK_OR_HTML' not in str(exc)


def test_station_weather_comparison_uses_same_meaning_metrics_only():
    from app.agents.data_comparison import comparison_answer
    sensor = [{'device_id': 'DATA', 'soil_temperature': 26.4, 'temperature': 32.1}]
    text = comparison_answer('So sánh dữ liệu cảm biến với nhiệt độ thời tiết từ API', sensor,
                             {'temperature': 33.0, 'humidity': 65, 'source': 'SIMULATED_OPEN_METEO'})
    assert 'trạm DATA 32.1°C, SIMULATED_OPEN_METEO 33°C' in text and 'cao hơn 0.9°C' in text
    assert 'Không so nhiệt độ đất' in text and '26.4' not in text
    assert comparison_answer('Nhiệt độ trạm DATA bao nhiêu?', sensor, {'temperature': 33.0}) is None


def test_repair_hint_names_the_source_holding_a_misattributed_number():
    from types import SimpleNamespace
    from app.agents.knowledge_synthesis import number_source_hints
    cands = [SimpleNamespace(snippet='pump on 06:00 off 06:30'), SimpleNamespace(snippet='2026-12-15 rain_mm 25.0')]
    hints = number_source_hints([{'part_id': 'r1', 'reason_code': 'SYNTHESIS_UNSUPPORTED_NUMBER', 'source_index': 1,
                                  'text': 'Mưa 25 mm và 40 mm.'}], cands, {'r1': [1, 2]})
    assert {'number': '25', 'found_in_source_indices': [2]}.items() <= hints[0].items()
    assert hints[1]['number'] == '40' and hints[1]['found_in_source_indices'] == []


def test_method_names_are_not_quantities():
    from app.agents.knowledge_synthesis import _numbers_supported
    src = '{"irrigation_quantity": {"volume_m3": 4.0, "duration_minutes": 120.0}}'
    assert _numbers_supported('Theo FAO-56, cần 4.0 m³ trong 120 phút; tưới một nửa thì khoảng 60 phút.', src)
    assert not _numbers_supported('Theo FAO-56, cần 5.0 m³.', src)
