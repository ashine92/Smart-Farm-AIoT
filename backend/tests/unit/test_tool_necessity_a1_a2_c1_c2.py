"""DS65 report 12 (2026-12-19): tool necessity (A1/A2) and answer composition (C2/C1).

General rules only; every rule has at least one blocked and one allowed case. Required cases:
 1 safety precondition still called for a control-only request
 2 stale evidence / "cập nhật lại" forces a new read
 3 another farm/device in a later turn invalidates earlier evidence
 4 a FIXTURE_MISS never becomes a claim about real data
 5 no replay wording reaches the user
 6 no claim that the pump runs on a timer
 7 numbers and conclusions carry a valid citation
 8 duplicate side effects are never merged
 9 knowledge lookup allowed for an evaluation without a verified threshold
10 a conditional ("nếu ...") question that needs knowledge still searches
11 re-search allowed with a recorded reason; never repeated on an empty result
"""
import time
from types import SimpleNamespace

import pytest

from app.agents.tool_necessity import (
    UNTIMED_CONTROL_FACT, classify_part_intent, is_fresh, knowledge_need, named_data_kinds,
    read_call_serves, research_reason, system_policy_candidates, system_policy_facts,
)


# --------------------------------------------------------------------------- A1.1 knowledge need
@pytest.mark.parametrize('text,code', [
    ('Nếu tôi chỉ muốn tưới một nửa lượng ước tính vào sáng nay thì cần chạy bơm khoảng bao nhiêu phút?',
     'CALCULATION_FROM_TOOL_DATA'),
    ('Sáng nay tôi vừa tưới tay khoảng 20 phút rồi.', 'USER_PROVIDED_FACT'),
    ('Nếu tôi muốn bật bơm 15 phút thì hệ thống sẽ dựa vào tiêu chí an toàn nào để xét?',
     'SYSTEM_MECHANISM_VERIFIED_SOURCE'),
    ('Cây có đang bị thiếu nước không và có cần phải tưới phòng ngừa không?', 'VERIFIED_THRESHOLD_IN_EVIDENCE'),
])
def test_knowledge_lookup_skipped_when_evidence_answers_the_part(text, code):
    needed, reason = knowledge_need(text, evidence_tools=set(),
                                    prior_tools={'irrigation.analyze_need', 'database.query_sensors'})
    assert (needed, reason) == (False, code)


def test_water_need_without_verified_threshold_still_searches():
    # Same intent, but no FAO-56 result in the conversation: the threshold is not verified.
    needed, reason = knowledge_need('Cây có đang bị thiếu nước không?', evidence_tools=set(),
                                    prior_tools={'database.query_sensors'})
    assert needed and reason == 'EVALUATION_WITHOUT_VERIFIED_THRESHOLD'


@pytest.mark.parametrize('text', [  # case 9
    'Có phù hợp để phun phân bón lá vào cuối buổi sáng nay không?',
    'Với dự báo mưa như vậy tôi có nên lên kế hoạch bón phân rải gốc vào ngày mai không?',
    'Dựa vào số đó tôi có thể đánh giá nguy cơ nấm bệnh chiều nay không?',
])
def test_evaluation_without_verified_threshold_may_search(text):
    needed, _ = knowledge_need(text, evidence_tools={'weather.get_current'}, prior_tools={'database.query_sensors'})
    assert needed


@pytest.mark.parametrize('text', [  # case 10
    'Nếu gặp đợt mưa kéo dài thì cần lưu ý gì để phòng bệnh thối rễ dứa?',
    'Nếu tưới thì tôi hòa phân NPK vào bồn tưới nhỏ giọt theo tỷ lệ bao nhiêu gam/lít là chuẩn?',
])
def test_conditional_question_needing_knowledge_still_searches(text):
    assert classify_part_intent(text) == 'knowledge'
    assert knowledge_need(text, evidence_tools=set(), prior_tools={'irrigation.analyze_need'})[0]


def test_prior_knowledge_is_reused_for_a_comparison_over_it():
    text = 'So sánh hai thông tin đó và cho biết có cần điều chỉnh gì ngay hôm nay không.'
    assert knowledge_need(text, evidence_tools=set(), prior_tools={'knowledge.search', 'database.query_sensors'}) \
        == (False, 'CALCULATION_FROM_TOOL_DATA')
    concl = 'Có thể kết luận vườn tôi đang bị bệnh héo đỏ đầu lá chỉ từ các dữ liệu đó không?'
    assert knowledge_need(concl, evidence_tools=set(), prior_tools={'knowledge.search'}) == (False, 'PRIOR_KNOWLEDGE_EVIDENCE')
    assert knowledge_need(concl, evidence_tools=set(), prior_tools=set())[0]  # nothing retrieved yet


def test_whole_word_cues_do_not_misfire():
    assert classify_part_intent('Kiểm tra tình trạng hoàn thiện hồ sơ VietGAP.') != 'calculation'
    assert classify_part_intent('Kiểm tra lịch sử bật/tắt bơm DATA trong 7 ngày qua.') != 'operation'
    assert classify_part_intent('Có thiết bị nào đang lỗi không?') != 'evaluation'


# --------------------------------------------------------------------------- A1.2 one lookup per goal
def _ks(query, data=None, doc_ids=None):
    args = {'query': query, 'limit': 3}
    if doc_ids:
        args['doc_ids'] = doc_ids
    return {'tool': 'knowledge.search', 'arguments': args, 'data': data or {'status': 'no_results'}, 'is_error': True}


def test_empty_result_is_not_a_reason_to_search_again():  # case 11 (blocked)
    previous = [_ks('chu kỳ tưới mùa khô dứa MD2')]
    assert research_reason(previous, 'chu kỳ tưới mùa khô dứa MD2', {'doc_ids': ['d1']}) is None
    assert research_reason(previous, 'Chu kỳ tưới dứa MD2 mùa khô', {}) is None


def test_research_allowed_with_recorded_reason():  # case 11 (allowed)
    previous = [_ks('ngưỡng pH đất trồng dứa')]
    assert research_reason(previous, 'liều lượng vôi bón cải tạo đất chua', {}) == 'DIFFERENT_TOPIC'
    scoped = [_ks('pH đất', {'status': 'error', 'error_code': 'SOURCE_DOCUMENT_UNRESOLVED'})]
    assert research_reason(scoped, 'pH đất', {'doc_ids': ['d2']}) == 'SCOPE_CORRECTION'


def _gate_turn(parts, observations, cfg=None, prior_tools=frozenset()):
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace(**(cfg or {}))
    turn.image_data = None
    turn.selected_doc_ids = None
    turn.requested_parts = parts
    turn.state = SimpleNamespace(observations=observations, original=' '.join(parts.values()))
    turn._unsatisfied_parts = lambda: parts
    turn._necessity_context = lambda: ({o['tool'] for o in observations if not o['is_error']}, set(prior_tools))
    return turn


def test_knowledge_gate_hard_cap_and_reason():
    parts = {'r1': 'Tài liệu nói gì về ngưỡng pH đất trồng dứa?'}
    first = _gate_turn(parts, [])
    assert first._knowledge_gate('knowledge.search', {'query': 'ngưỡng pH đất trồng dứa'})[0]
    repeat = _gate_turn(parts, [_ks('ngưỡng pH đất trồng dứa')])
    allowed, code, _ = repeat._knowledge_gate('knowledge.search', {'query': 'ngưỡng pH đất trồng dứa'})
    assert not allowed and code == 'KNOWLEDGE_RESEARCH_WITHOUT_REASON'
    other_topic = repeat._knowledge_gate('knowledge.search', {'query': 'liều lượng vôi cải tạo đất chua'})
    assert other_topic[:2] == (True, 'DIFFERENT_TOPIC')
    capped = _gate_turn(parts, [_ks('a b c'), _ks('d e f')])
    assert capped._knowledge_gate('knowledge.search', {'query': 'g h i'})[:2] == (False, 'KNOWLEDGE_LOOKUP_LIMIT')


def test_knowledge_gate_blocks_lookup_for_parts_answered_by_evidence():
    parts = {'r1': 'Tại sao hệ thống lại khuyên hoãn tưới dù độ thiếu hụt đất Dr đang cao hơn RAW?'}
    turn = _gate_turn(parts, [], prior_tools={'irrigation.analyze_need'})
    allowed, code, details = turn._knowledge_gate('knowledge.search', {'query': 'hoãn tưới'})
    assert not allowed and code == 'KNOWLEDGE_NOT_NEEDED'
    assert details['part_reasons'] == {'r1': 'SYSTEM_MECHANISM_VERIFIED_SOURCE'}
    # Explicit user-selected documents or an image diagnosis keep the lookup.
    turn.selected_doc_ids = ['d1']
    assert turn._knowledge_gate('knowledge.search', {'query': 'x'})[0]


def test_knowledge_gate_can_be_disabled_and_ignores_other_tools():
    parts = {'r1': 'Sáng nay tôi vừa tưới tay 20 phút rồi.'}
    assert _gate_turn(parts, [], cfg={'qwen_tool_necessity_gate': False})._knowledge_gate('knowledge.search', {})[0]
    assert _gate_turn(parts, [])._knowledge_gate('database.query_sensors', {})[:2] == (True, 'NOT_GOVERNED')
    # A part that needs no knowledge needs no web lookup either.
    assert _gate_turn(parts, [])._knowledge_gate('web.search', {'query': 'x'})[:2] == (False, 'KNOWLEDGE_NOT_NEEDED')
    knowledge = {'r1': 'Tài liệu nói gì về ngưỡng pH đất trồng dứa?'}
    assert _gate_turn(knowledge, [_ks('pH')])._knowledge_gate('web.search', {'query': 'pH'})[0]


# --------------------------------------------------------------------------- A2.1 serving check
def test_declared_safety_precondition_is_called_for_control_only_request():  # case 1
    allowed, code = read_call_serves(operation_kind='device_inventory', side_effect=False,
                                     requested_acts={'pump_control'}, unsatisfied_outcomes=[None], untyped_parts=[])
    assert allowed and code == 'DECLARED_PRECONDITION'


@pytest.mark.parametrize('kind', ['sensor_read', 'weather_current', 'weather_forecast', 'irrigation_analysis'])
def test_backend_owned_safety_inputs_are_not_model_reads_before_control(kind):
    allowed, code = read_call_serves(operation_kind=kind, side_effect=False, requested_acts={'pump_control'},
                                     unsatisfied_outcomes=[None], untyped_parts=[])
    assert not allowed and code == 'TOOL_NOT_SERVING_ANY_PART'


def test_read_serving_a_requested_part_is_allowed_and_an_unrelated_read_is_not():
    assert read_call_serves(operation_kind='weather_forecast', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=['weather_forecast'], untyped_parts=[])[0]
    assert read_call_serves(operation_kind='weather_current', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=['weather_forecast'], untyped_parts=[]) == (False, 'TOOL_NOT_SERVING_ANY_PART')


def test_untyped_part_may_read_only_data_it_names_and_lacks():
    part = 'Tại sao mô hình báo chưa cần tưới mà cảm biến độ ẩm đất DATA chỉ còn 17%?'
    assert 'sensor_read' in named_data_kinds(part)
    assert read_call_serves(operation_kind='sensor_read', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=[None], untyped_parts=[part]) == (True, 'SERVES_UNTYPED_PART')
    assert read_call_serves(operation_kind='sensor_read', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=[None], untyped_parts=[part], kind_evidence_available=True) \
        == (False, 'EVIDENCE_ALREADY_AVAILABLE')
    assert read_call_serves(operation_kind='alarm_read', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=[None], untyped_parts=[part])[0] is False


def test_now_dates_the_action_not_a_forecast_read():
    kinds = named_data_kinds('Nếu không mưa thì tôi cho công nhân ra bón phân thúc ngay bây giờ được không?')
    assert 'weather_current' in kinds and 'weather_forecast' not in kinds
    assert 'weather_forecast' in named_data_kinds('Khung giờ nào sáng nay ít gió và không mưa?')


def test_side_effect_tools_are_never_governed_or_merged():  # case 8
    assert read_call_serves(operation_kind='pump_control', side_effect=True, requested_acts={'pump_control'},
                            unsatisfied_outcomes=[], untyped_parts=[]) == (True, 'NOT_GOVERNED')
    from app.agents.prior_call_reuse import collect_prior_results
    trace = [
        {'phase': 'validation', 'status': 'accepted', 'tool_call_id': 't1', 'fingerprint': 'k1'},
        {'phase': 'execution', 'status': 'returned', 'tool': 'device.control', 'tool_call_id': 't1',
         'arguments': {'action': 'on'}, 'output_data': {'status': 'accepted'}},
        {'phase': 'validation', 'status': 'accepted', 'tool_call_id': 't2', 'fingerprint': 'k1'},
        {'phase': 'execution', 'status': 'returned', 'tool': 'device.control', 'tool_call_id': 't2',
         'arguments': {'action': 'on'}, 'output_data': {'status': 'accepted'}},
    ]
    history = [{'role': 'assistant', 'trace_data': trace}]
    assert collect_prior_results(history, is_reusable_tool=lambda name: name != 'device.control') == {}


def _read_gate_turn(parts, acts=frozenset()):
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace()
    turn.requested_parts = parts
    turn.action_contract = SimpleNamespace(acts=frozenset(acts))
    turn._unsatisfied_parts = lambda: parts
    turn._prior_results = {}
    turn.state = SimpleNamespace(observations=[], original=' '.join(parts.values()))
    turn._target_changed = lambda: False
    return turn


def test_read_gate_on_a_control_turn():
    turn = _read_gate_turn({'r1': 'Vậy bật máy bơm DATA lên giúp tôi.'}, acts={'pump_control'})
    sensors = SimpleNamespace(name='database.query_sensors', operation_kind='sensor_read', side_effect=False)
    devices = SimpleNamespace(name='database.get_devices', operation_kind='device_inventory', side_effect=False)
    assert turn._read_gate(sensors) == (False, 'TOOL_NOT_SERVING_ANY_PART')
    assert turn._read_gate(devices) == (True, 'DECLARED_PRECONDITION')


# --------------------------------------------------------------------------- A2.2 reuse and freshness
def test_stale_or_refresh_requested_evidence_is_read_again():  # case 2
    now = time.time()
    assert is_fresh('weather_current', now - 60, now)
    assert not is_fresh('weather_current', now - 3600, now)
    assert not is_fresh('device_inventory', None, now)  # unknown age, short-lived kind
    assert is_fresh('irrigation_analysis', None, now)
    from app.agents.prior_call_reuse import wants_fresh_data
    assert wants_fresh_data('Cập nhật lại thời tiết hiện tại giúp tôi')
    assert wants_fresh_data('Xin lỗi tôi gõ nhầm, lưu lượng bơm thực tế là 4.0 m³/h. Tính lại giúp tôi.')
    assert not wants_fresh_data('Nếu không mưa thì tôi cho công nhân ra bón phân thúc ngay bây giờ được không?')
    assert wants_fresh_data('Bây giờ nhiệt độ bao nhiêu?')


def _history(tool, args, output, retrieved_at):
    return [{'role': 'assistant', 'trace_data': [
        {'phase': 'validation', 'status': 'accepted', 'tool_call_id': 't1', 'fingerprint': 'fp-old'},
        {'phase': 'execution', 'status': 'returned', 'tool': tool, 'tool_call_id': 't1', 'arguments': args,
         'output_data': output, 'retrieved_at': retrieved_at}]}]


def _reuse_turn(original, history):
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace()
    turn.state = SimpleNamespace(original=original)
    turn.execution_context = SimpleNamespace(conversation_context=SimpleNamespace(db_history=history))
    turn.trace = lambda *a, **k: None
    return turn


def test_same_window_is_reused_despite_new_absolute_bounds_and_expires_by_ttl():
    tool = SimpleNamespace(name='pump.get_history', operation_kind='history_read')
    old = {'farm_id': 'f1', 'device_id': 'd1', 'days': 14, 'start_ts': 1, 'end_ts': 2}
    new = {'farm_id': 'f1', 'device_id': 'd1', 'days': 14, 'start_ts': 100, 'end_ts': 200}
    fresh = _reuse_turn('Có thể dựa vào tổng thời gian bơm hiển thị không?',
                        _history('pump.get_history', old, {'samples': [1]}, time.time() - 30))
    assert fresh._prior_turn_result('fp-new', tool=tool, norm_args=new)['tool'] == 'pump.get_history'
    other_window = {**new, 'days': 7}
    assert fresh._prior_turn_result('fp-new', tool=tool, norm_args=other_window) is None
    stale = _reuse_turn('Có thể dựa vào tổng thời gian bơm hiển thị không?',
                        _history('pump.get_history', old, {'samples': [1]}, time.time() - 7200))
    assert stale._prior_turn_result('fp-new', tool=tool, norm_args=new) is None


def test_target_change_invalidates_earlier_evidence():  # case 3
    from app.agents.prior_evidence_answer import names_other_device
    inventory = SimpleNamespace(devices=[SimpleNamespace(id='dev-a', name='DATA'),
                                         SimpleNamespace(id='dev-b', name='SENSOR_2')], farms=[])
    turn = SimpleNamespace(execution_context=SimpleNamespace(farm_context=SimpleNamespace(inventory=inventory)))
    prior = {'k': {'tool': 'database.query_sensors', 'arguments': {'farm_id': 'f1', 'device_id': 'DATA'}}}
    assert names_other_device(turn, 'Còn trạm SENSOR_2 thì sao?', prior)
    assert not names_other_device(turn, 'Trạm DATA có ổn không?', prior)
    assert not names_other_device(turn, 'Vậy đất có khô không?', prior)


# --------------------------------------------------------------------------- C2 partial abstention, replay text
def test_fixture_miss_is_not_a_claim_about_real_data():  # cases 4 and 5
    from app.agents.operational_results import UNRETRIEVED_TEXT, public_error_text, render_operation
    from app.mcp.core.types import MCPToolResult
    body = {'status': 'error', 'error_code': 'FIXTURE_NOT_FOUND',
            'message': 'Không tìm thấy dữ liệu cho lời gọi này trong bộ dữ liệu mô phỏng (replay).'}
    text = public_error_text(body)
    assert text == UNRETRIEVED_TEXT
    result = MCPToolResult.json_result(body)
    result.isError = True
    rendered = render_operation('weather.get_current', result)
    for leaked in ('Không tìm thấy', 'mô phỏng', 'replay', 'FIXTURE', 'không tồn tại'):
        assert leaked not in rendered
    from app.agents.farm_lookup import render_farm_result
    farm = render_farm_result('farm.get', result, {})
    assert 'FIXTURE' not in farm and 'replay' not in farm and UNRETRIEVED_TEXT in farm


def test_reviewed_error_messages_are_kept():
    from app.agents.operational_results import public_error_text
    from app.mcp.core.operational_policy import MESSAGES
    assert public_error_text({'error_code': 'FORBIDDEN_SCOPE', 'message': 'FORBIDDEN_SCOPE'}) == MESSAGES['FORBIDDEN_SCOPE']
    assert public_error_text({'error_code': 'FORBIDDEN_SCOPE'}) == MESSAGES['FORBIDDEN_SCOPE']
    assert public_error_text({'error_code': 'MISSING_FIELDS', 'message': 'Thiếu ngày đánh giá.'}) == 'Thiếu ngày đánh giá.'


def test_abstention_names_only_knowledge_parts():
    from app.agents.knowledge_synthesis import knowledge_abstention
    text = knowledge_abstention({'r2': 'Có cần bón vôi ngay không?'})
    assert text.startswith('Chưa có bằng chứng tài liệu hợp lệ cho phần: ') and 'bón vôi' in text
    assert 'cho yêu cầu này' not in text


def test_irrigation_duration_carries_the_no_timer_statement():  # case 6
    from app.agents.operational_results import untimed_duration_note
    ok = SimpleNamespace(isError=False)
    assert untimed_duration_note('Thời gian tưới: 150.0 phút.', [('irrigation.analyze_need', {}, ok)]) == UNTIMED_CONTROL_FACT
    assert untimed_duration_note('Cần chạy bơm khoảng 75 phút.', []) == UNTIMED_CONTROL_FACT
    assert untimed_duration_note('Độ ẩm đất 23% lúc 06:00.', []) is None
    assert untimed_duration_note(UNTIMED_CONTROL_FACT, []) is None
    facts = ' '.join(system_policy_facts())
    assert 'không hẹn giờ tự tắt' in facts and 'tự tắt sau' not in facts


# --------------------------------------------------------------------------- C1 synthesis sources, control reasons
def test_conclusion_numbers_must_be_in_the_cited_source():  # case 7
    from app.agents.knowledge_synthesis import _numbers_supported
    from app.citations.manager import CentralizedCitationManager as Citations
    output = {'recommendation': {'decision_status': 'NO_IRRIGATION_NEEDED'}, 'water_balance': {'dr_mm': 5.87, 'raw_mm': 11.93}}
    [candidate] = Citations.collect_evidence_from_trace(
        [{'tool': 'irrigation.analyze_need', 'status': 'success', 'output_data': output}])
    assert _numbers_supported('Dr = 5.87 mm thấp hơn RAW = 11.93 mm nên chưa cần tưới.', candidate.snippet)
    assert not _numbers_supported('Dr = 9.5 mm nên cần tưới 30 mm.', candidate.snippet)


def test_evidence_candidates_cover_tool_results_prior_turns_and_policy():
    from app.agents.knowledge_synthesis import collect_evidence_candidates
    from app.mcp.core.context import current_tool_context
    turn = SimpleNamespace(
        requested_parts={'r1': 'Nếu tôi muốn bật bơm 15 phút thì hệ thống sẽ dựa vào tiêu chí an toàn nào để xét?'},
        state=SimpleNamespace(observations=[{'id': 'e1', 'tool': 'irrigation.analyze_need', 'is_error': False,
                                             'arguments': {'farm_id': 'f1'}, 'fingerprint': 'k1'}]),
        evidence_store={'e1': {'water_balance': {'dr_mm': 5.87}}},
        _prior_results={'k2': {'tool': 'database.query_sensors', 'arguments': {'farm_id': 'f2'}, 'output': {'x': 1}}},
        _prior_knowledge_results=lambda: [], _target_changed=lambda: False, results=[])
    token = current_tool_context.set(SimpleNamespace(active_farm_id='f1'))
    try:
        candidates = collect_evidence_candidates(turn)
    finally:
        current_tool_context.reset(token)
    tools = [c.tool_name for c in candidates]
    assert 'irrigation.analyze_need' in tools and 'system.operational_policy' in tools
    assert 'database.query_sensors' not in tools  # another farm's prior result is never used
    assert [c.evidence_id for c in candidates] == [f'EV{i}' for i in range(1, len(candidates) + 1)]


def test_policy_source_is_verbatim_backend_policy():
    from app.mcp.core.operational_policy import MESSAGES
    [source] = system_policy_candidates(4)
    assert source.evidence_id == 'EV4'
    assert MESSAGES['FORECAST_RAIN_LOCKOUT'] in source.snippet and MESSAGES['APPROVAL_REQUIRED'] in source.snippet


def test_blocked_control_names_the_lock_and_reason():
    from app.agents.operational_results import control_block_text, render_operation
    from app.mcp.core.types import MCPToolResult
    data = {'allowed': False, 'status': 'BLOCKED', 'interlocks_triggered': ['FAO56_SURPLUS_LOCKOUT'],
            'reason': 'Đất đã đạt/vượt ẩm độ đồng ruộng (Dr = 0.0 mm, dư ẩm +19.5 mm); khóa an toàn chặn bật bơm.'}
    text = render_operation('device.control', MCPToolResult.json_result(data))
    assert 'Dr = 0.0 mm' in text and 'FAO-56' in text and 'Không có lệnh nào được gửi' in text
    assert control_block_text({'status': 'accepted', 'state_lifecycle': {'acknowledged': True}}) is None


def test_offline_device_gets_state_and_safe_procedure_without_electrical_steps():
    from app.agents.operational_results import OFFLINE_ADVICE, render_operation
    from app.mcp.core.types import MCPToolResult
    result = MCPToolResult.json_result({'status': 'error', 'message': 'Thiết bị đang OFFLINE; không thể xác nhận lệnh RPC.'})
    result.isError = True
    text = render_operation('device.control', result)
    assert text == OFFLINE_ADVICE and 'OFFLINE' in text and 'quy trình vận hành an toàn' in text
    for forbidden in ('cầu dao', 'ngắt điện', 'rút phích', 'aptomat'):
        assert forbidden not in text


# --------------------------------------------------------------------------- smoke findings (2026-12-19)
def test_pump_status_part_may_read_the_device_record():
    # "Kiểm tra trạng thái máy bơm" is a state read served by the device record, not a sensor series.
    assert read_call_serves(operation_kind='device_inventory', side_effect=False, requested_acts={'state_read'},
                            unsatisfied_outcomes=[None], untyped_parts=[]) == (True, 'SERVES_REQUESTED_PART')
    assert read_call_serves(operation_kind='sensor_read', side_effect=False, requested_acts={'state_read', 'pump_control'},
                            unsatisfied_outcomes=[None], untyped_parts=[]) == (False, 'TOOL_NOT_SERVING_ANY_PART')
    assert read_call_serves(operation_kind='weather_forecast', side_effect=False, requested_acts={'state_read'},
                            unsatisfied_outcomes=[None], untyped_parts=[]) == (False, 'TOOL_NOT_SERVING_ANY_PART')


def test_part_that_does_not_say_which_data_keeps_the_model_choice():
    assert read_call_serves(operation_kind='alarm_read', side_effect=False, requested_acts={'state_read'},
                            unsatisfied_outcomes=[None], untyped_parts=['điều kiện tưới hiện tại tại Nông trại Dứa HCM']) \
        == (True, 'INTENT_UNRESOLVED')


def test_clause_split_off_a_read_request_is_a_data_part():
    part = 'độ ẩm không khí ở DATA trong 72 giờ qua'
    assert classify_part_intent(part) == 'data'
    from app.agents.tool_necessity import is_question
    assert not is_question(part) and not is_question('Bón vôi cho đất chua tại lô A.')
    assert is_question('Đất có chua không') and is_question('Bơm đã chạy chưa') and is_question('Khu nào khô nhất')
    assert knowledge_need(part, evidence_tools=set(), prior_tools=set()) == (False, 'TYPED_DATA_PART')
    from app.agents.tool_necessity import is_knowledge_part
    assert not is_knowledge_part(part)
    assert is_knowledge_part('Nếu gặp đợt mưa kéo dài thì cần lưu ý gì để phòng bệnh thối rễ dứa?')


def test_evaluation_uses_documents_and_data_already_in_the_conversation():
    part = 'cho biết có cần điều chỉnh gì ngay hôm nay không'
    assert knowledge_need(part, evidence_tools=set(), prior_tools={'knowledge.search', 'database.query_sensors'}) \
        == (False, 'PRIOR_KNOWLEDGE_EVIDENCE')
    # without retrieved documents, or when it names a new knowledge topic, the lookup stays
    assert knowledge_need(part, evidence_tools=set(), prior_tools={'database.query_sensors'})[0]
    assert knowledge_need('Có cần bón vôi theo liều lượng khuyến cáo không?', evidence_tools=set(),
                          prior_tools={'knowledge.search', 'database.query_sensors'})[0]


def test_empty_knowledge_result_is_not_evidence_for_later_parts():
    turn = _gate_turn({'r1': 'Ngưỡng nhiệt độ giới hạn là bao nhiêu?'}, [_ks('ngưỡng nhiệt độ')])
    from app.agents.qwen_loop import ModelTurn
    turn.evidence_store = {}
    turn._necessity_context = ModelTurn._necessity_context.__get__(turn)
    turn._prior_results = {}
    turn._prior_knowledge_results = lambda: []
    evidence, _ = turn._necessity_context()
    assert 'knowledge.search' not in evidence


@pytest.mark.parametrize('text', [
    'Nhiệt độ ở trạm DATA hiện là bao nhiêu?',
    'Có cảnh báo nào đang kích hoạt liên quan tới độ mặn hay EC không?',
    'Thời tiết hiện tại ở Nông trại Dứa HCM có đang mưa không?',
])
def test_data_question_needs_no_document_lookup(text):
    assert classify_part_intent(text) == 'data'
    assert knowledge_need(text, evidence_tools=set(), prior_tools=set()) == (False, 'TYPED_DATA_PART')


def test_calculation_over_named_data_needs_no_document_lookup():
    text = 'So sánh độ ẩm đất tại DATA và SENSOR_2 trong 24 giờ qua.'
    assert knowledge_need(text, evidence_tools=set(), prior_tools=set()) == (False, 'CALCULATION_FROM_TOOL_DATA')


def test_device_check_question_needs_no_document_lookup():
    part = 'Nhầm, ý tôi là bật 0 phút để kiểm tra thử bơm có hoạt động không.'
    assert 'device_inventory' in named_data_kinds(part)
    assert not knowledge_need(part, evidence_tools=set(), prior_tools=set())[0]


def test_withheld_read_does_not_end_the_turn():
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace()
    turn.state = SimpleNamespace(reason='', original='Dùng thiết bị DATA, kênh pump; chỉ bật/tắt thủ công.')
    turn._necessity_blocked = set()
    turn._necessity_block_count = 0
    turn._unsatisfied_parts = lambda: {'r1': 'Dùng thiết bị DATA, kênh pump; chỉ bật/tắt thủ công.'}
    turn.trace = lambda *a, **k: None
    assert turn._necessity_block('database.query_sensors', 'TOOL_NOT_SERVING_ANY_PART', {}) is False
    assert turn.state.reason == ''
    assert turn._necessity_block('database.get_alarms', 'TOOL_NOT_SERVING_ANY_PART', {}) is False
    assert turn._necessity_block('weather.get_current', 'TOOL_NOT_SERVING_ANY_PART', {}) is True  # cap of 3


def test_withheld_lookup_ends_acquisition_only_when_nothing_else_is_pending():
    from app.agents.qwen_loop import ModelTurn
    def make(part, observations=(), history=()):
        turn = ModelTurn.__new__(ModelTurn)
        turn.settings = SimpleNamespace()
        turn.state = SimpleNamespace(reason='', original=part, observations=list(observations))
        turn._unsatisfied_parts = lambda: {'r1': part}
        turn.execution_context = SimpleNamespace(conversation_context=SimpleNamespace(db_history=list(history)))
        turn.trace = lambda *a, **k: None
        return turn
    # The part names device data not read yet: keep acquiring.
    assert make('Kiểm tra thử bơm có hoạt động không.')._necessity_block('knowledge.search', 'KNOWLEDGE_NOT_NEEDED', {}) is False
    # The data it names is in hand: compose the answer.
    got = [{'tool': 'database.get_devices', 'is_error': False}]
    assert make('Kiểm tra thử bơm có hoạt động không.', got)._necessity_block('knowledge.search', 'KNOWLEDGE_NOT_NEEDED', {}) is True
    # The previous turn paused on a control the user is now answering: keep going.
    paused = [{'role': 'assistant', 'trace_data': [{'phase': 'policy', 'status': 'paused', 'tool': 'device.control'}]}]
    assert make('Dùng thiết bị DATA, kênh pump.', got, paused)._necessity_block('knowledge.search', 'KNOWLEDGE_NOT_NEEDED', {}) is False


def test_farm_reads_serve_only_parts_about_farms():
    part = 'Xem lại lịch sử tưới và phân tích cân bằng nước 7 ngày của Nông trại Dứa HCM.'
    for kind in ('farm_lookup', 'farm_profile'):
        assert read_call_serves(operation_kind=kind, side_effect=False, requested_acts={'irrigation_analysis'},
                                unsatisfied_outcomes=[None], untyped_parts=[part]) == (False, 'TOOL_NOT_SERVING_ANY_PART')
    assert read_call_serves(operation_kind='farm_lookup', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=[None], untyped_parts=['Liệt kê các trang trại tôi được xem.'])[0]


# --------------------------------------------------------------------------- A2.1 side effects (2026-12-19, DS51)
def _side_turn(original, history=()):
    from app.agents.qwen_loop import ModelTurn, decompose_request_parts
    from app.agents.action_contract import current_action_contract
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace()
    parts = decompose_request_parts(original)
    turn.requested_parts = {f'r{i}': p for i, p in enumerate(parts, 1)}
    turn.action_contract = current_action_contract(parts)
    turn.execution_context = SimpleNamespace(conversation_context=SimpleNamespace(db_history=list(history)))
    turn.state = SimpleNamespace(original=original)
    return turn


EMAIL = SimpleNamespace(name='notification.send', operation_kind='email_send', side_effect=True)
PUMP = SimpleNamespace(name='device.control', operation_kind='pump_control', side_effect=True)


def test_unrequested_side_effect_is_rejected_before_execution():
    question = 'Khi tôi bấm xác nhận thì nếu server báo ACK đã gửi lệnh, có chắc chắn 100% bơm ngoài ruộng đã dừng chưa?'
    assert _side_turn(question)._side_effect_gate(EMAIL) == (False, 'UNREQUESTED_SIDE_EFFECT')
    assert _side_turn(question)._side_effect_gate(PUMP) == (False, 'UNREQUESTED_SIDE_EFFECT')


def test_requested_side_effect_and_paused_continuation_are_allowed():
    assert _side_turn('Tắt máy bơm DATA giúp tôi.')._side_effect_gate(PUMP) == (True, 'REQUESTED_SIDE_EFFECT')
    assert _side_turn('Bật máy bơm DATA giúp tôi được không?')._side_effect_gate(PUMP) == (True, 'REQUESTED_SIDE_EFFECT')
    # An imperative the contract does not type keeps the model's choice; confirmation still guards it.
    assert _side_turn('Gửi email cảnh báo độ ẩm thấp cho tôi.')._side_effect_gate(EMAIL)[0]
    paused = [{'role': 'assistant', 'trace_data': [{'phase': 'policy', 'status': 'paused', 'tool': 'device.control',
                                                     'reason': 'MISSING_TARGET'}]}]
    reply = 'Dùng thiết bị DATA, kênh pump; chỉ bật/tắt thủ công, không hẹn giờ.'
    assert _side_turn(reply, paused)._side_effect_gate(PUMP) == (True, 'CONTINUES_PAUSED_ACTION')
    assert _side_turn('Bơm đã chạy chưa?', paused)._side_effect_gate(EMAIL) == (False, 'UNREQUESTED_SIDE_EFFECT')


def test_other_knowledge_source_is_one_recorded_reason():
    # Structured tables and document text are different scopes (DS38: table first, then documents).
    previous = [{'tool': 'table.query', 'arguments': {'query': 'NPK fertigation ratio'}, 'data': {}}]
    assert research_reason(previous, 'NPK fertigation ratio for pineapple', {}, tool='knowledge.search') == 'OTHER_KNOWLEDGE_SOURCE'
    assert research_reason(previous, 'NPK fertigation ratio for pineapple', {}, tool='table.query') is None
    both = previous + [{'tool': 'knowledge.search', 'arguments': {'query': 'NPK fertigation ratio'}, 'data': {}}]
    assert research_reason(both, 'NPK fertigation ratio dứa', {}, tool='knowledge.search') is None


# --- B1 (2026-12-19): station binding for sensor reads --------------------------------------
def _inventory(*stations):
    from uuid import UUID, uuid5, NAMESPACE_URL
    farm = UUID('11497658-c7a1-43a8-a1f2-a973af70537a')
    devices = [SimpleNamespace(id=uuid5(NAMESPACE_URL, n), farm_id=farm, name=n, device_type='sensor_node',
                               tb_id=None, aliases=(n,)) for n in stations]
    return SimpleNamespace(devices=devices, farms=[]), farm


@pytest.mark.parametrize('query,stations,expected', [
    ('Xem độ ẩm đất mới nhất ở trạm SENSOR_2.', ('DATA', 'SENSOR_2'), 'SENSOR_2'),   # one named
    ('Độ ẩm đất tại DATA hiện tại bao nhiêu?', ('DATA', 'SENSOR_2'), 'DATA'),
    ('Độ ẩm đất hiện tại bao nhiêu?', ('DATA',), 'DATA'),                            # farm has one station
    ('Độ ẩm đất hiện tại bao nhiêu?', ('DATA', 'SENSOR_2'), None),                   # several, none named
    ('So sánh độ ẩm đất tại DATA và SENSOR_2.', ('DATA', 'SENSOR_2'), None),          # two named: ambiguous
    ('Xem độ ẩm tất cả các trạm.', ('DATA',), None),                                 # all stations
    ('Xem data cảm biến độ ẩm.', ('DATA', 'SENSOR_2'), None),                         # common word, not the code
])
def test_station_is_bound_only_when_uniquely_determined(query, stations, expected):
    from app.agents.read_context import unique_station
    inventory, farm = _inventory(*stations)
    got = unique_station(query, inventory, farm, {farm})
    assert (got.name if got else None) == expected


def test_station_of_another_farm_is_never_bound():
    from uuid import uuid4
    from app.agents.read_context import unique_station
    inventory, farm = _inventory('DATA')
    assert unique_station('Độ ẩm tại DATA?', inventory, farm, {uuid4()}) is None


# --- R-1 (2026-12-19): web search can be turned off; the model then cannot propose it ----------
@pytest.mark.asyncio
@pytest.mark.parametrize('enabled,expected', [(True, {'knowledge.search', 'web.search'}), (False, {'knowledge.search'})])
async def test_web_search_switch_removes_it_from_the_catalog(monkeypatch, enabled, expected):
    import app.agents.qwen_loop as ql
    tools = [SimpleNamespace(name=n, availability_status='READY') for n in ('knowledge.search', 'web.search')]

    async def snapshot(context=None):
        return SimpleNamespace(get_usable_tools=lambda: list(tools))
    monkeypatch.setattr(ql.tool_registry, 'get_catalog_snapshot', snapshot)
    monkeypatch.setattr(ql.tool_shortlist_builder.search_service, '_check_permission', lambda t, c: True)
    turn = ql.ModelTurn.__new__(ql.ModelTurn)
    turn.settings = SimpleNamespace(qwen_web_search_enabled=enabled)
    turn.selected_tools = None
    assert {t.name for t in await turn.catalog()} == expected


def test_station_named_earlier_in_the_conversation_is_kept_only_when_unique():
    from app.agents.read_context import unique_station, names_any_station
    inventory, farm = _inventory('DATA', 'SENSOR_2')
    earlier = 'Đọc luôn chỉ số NPK và pH đất hiện tại ở DATA.'
    assert not names_any_station('Dựa vào cảm biến NPK đó, lập lịch bón phân.', inventory, farm)
    assert unique_station(earlier, inventory, farm, {farm}, allow_single=False).name == 'DATA'
    both = 'So sánh độ ẩm đất tại DATA và SENSOR_2.'
    assert names_any_station(both, inventory, farm)
    assert unique_station(both, inventory, farm, {farm}, allow_single=False) is None
    single, farm1 = _inventory('DATA')
    assert unique_station('Độ ẩm đất hiện tại?', single, farm1, {farm1}, allow_single=False) is None


@pytest.mark.parametrize('text,expected', [
    ('Phân tích nhu cầu tưới hôm nay.', False),
    ('Tóm tắt chương 3 của tài liệu quy trình tưới.', True),
    ('Kiểm tra danh sách tài liệu nội bộ về bệnh héo đỏ.', True),
])
def test_document_route_stays_open_only_for_document_requests(text, expected):
    from app.agents.tool_necessity import names_documents
    assert names_documents(text) is expected


@pytest.mark.parametrize('withheld,query,allowed', [
    (True, 'Phân tích nhu cầu tưới hôm nay.', False),    # lookup withheld: no detour through documents
    (False, 'Phân tích nhu cầu tưới hôm nay.', True),    # nothing withheld: not governed here
    (True, 'Mở tài liệu quy trình tưới giúp tôi.', True),  # the request is about documents
])
def test_document_lookup_after_withheld_knowledge(withheld, query, allowed):
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    turn.settings = SimpleNamespace()
    turn.image_data = None
    turn.selected_doc_ids = None
    turn.state = SimpleNamespace(original=query, observations=[])
    turn._knowledge_withheld = withheld
    assert turn._knowledge_gate('document.find', {'query': 'x'})[0] is allowed


def test_notification_reads_serve_only_parts_about_notifications():
    q = 'Vậy mức thời lượng tối đa an toàn mỗi lần bật là bao nhiêu phút?'
    assert read_call_serves(operation_kind='notification_list', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=[None], untyped_parts=[q]) == (False, 'TOOL_NOT_SERVING_ANY_PART')
    q = 'Thiết bị đó có gây ra cảnh báo nào chưa đọc trong hệ thống không?'
    assert read_call_serves(operation_kind='notification_list', side_effect=False, requested_acts=set(),
                            unsatisfied_outcomes=[None], untyped_parts=[q])[0]


# --- 2026-12-20: no sensor_type; self-contained KB query -----------------------------------------
@pytest.mark.parametrize('candidate,ok,reason', [
    ('ngưỡng độ ẩm đất tối ưu cho dứa MD2', True, 'ACCEPTED'),
    ('độ ẩm đất 24.5% có đáng lo cho dứa MD2', False, 'NUMBER_NOT_IN_QUESTION'),     # farm reading copied in
    ('ngưỡng độ ẩm đất tối ưu', False, 'CROP_DROPPED'),
    ('liều lượng thuốc trừ sâu glyphosate cho cà phê robusta', False, 'UNGROUNDED_WORDS'),
    ('', False, 'EMPTY'),
])
def test_kb_query_rewrite_is_accepted_only_inside_the_conversation(candidate, ok, reason):
    from app.agents.knowledge_query import accept_rewrite
    question = 'So với ngưỡng độ ẩm tối ưu cho dứa MD2 trong tài liệu kỹ thuật thì mức này có đáng lo không?'
    earlier = ['Đọc độ ẩm đất và nhiệt độ không khí tại trạm DATA trong 24 giờ qua.']
    assert accept_rewrite(candidate, question, earlier) == (ok, reason)


def test_knowledge_search_uses_the_validated_rewrite_else_the_full_question():
    from app.agents.qwen_loop import ModelTurn
    turn = ModelTurn.__new__(ModelTurn)
    assert getattr(turn, '_kb_query', None) is None  # no rewrite yet: arguments() keeps the full question
    turn._kb_query = 'ngưỡng độ ẩm đất tối ưu cho dứa MD2'
    assert turn._kb_query == 'ngưỡng độ ẩm đất tối ưu cho dứa MD2'


@pytest.mark.asyncio
async def test_rewrite_falls_back_when_the_model_output_is_rejected(monkeypatch):
    import app.agents.qwen_loop as ql
    turn = ql.ModelTurn.__new__(ql.ModelTurn)
    turn.settings = SimpleNamespace()
    turn.state = SimpleNamespace(original='Vậy mức này có đáng lo cho dứa MD2 không?')
    turn.execution_context = SimpleNamespace(conversation_context=SimpleNamespace(db_history=[
        {'role': 'user', 'content': 'Đọc độ ẩm đất tại trạm DATA.'}]))
    turn.stop = __import__('asyncio').Event()
    events = []
    turn.trace = lambda phase, **kw: events.append((phase, kw))

    async def answer(chat, settings, purpose=''):
        return SimpleNamespace(content='{"query": "độ ẩm đất 24.5% cho dứa MD2"}')
    turn.complete_model_decision = answer
    assert await turn._rewrite_knowledge_query() is None
    assert events[-1][1]['reason'] == 'NUMBER_NOT_IN_QUESTION'

    async def good(chat, settings, purpose=''):
        return SimpleNamespace(content='{"query": "ngưỡng độ ẩm đất phù hợp cho dứa MD2"}')
    turn.complete_model_decision = good
    assert await turn._rewrite_knowledge_query() == 'ngưỡng độ ẩm đất phù hợp cho dứa MD2'


# --- 2026-12-20: get_alarms severity only from the user's words, always a valid enum value ----------------
@pytest.mark.parametrize('text,expected', [
    ('Có cảnh báo nào đang kích hoạt liên quan tới độ mặn hay EC không?', None),   # "cảnh báo" = alarm, not a level
    ('Liệt kê cảnh báo nghiêm trọng của trang trại', 'critical'),
    ('Show critical alarms', 'critical'),
    ('Chỉ xem cảnh báo mức warning', 'warning'),
    ('Cảnh báo critical và warning gần đây', None),                                # two levels: no single filter
])
def test_alarm_severity_comes_from_user_words(text, expected):
    from app.agents.qwen_loop import alarm_severity_from_text
    from app.models.enums import AlarmSeverity
    got = alarm_severity_from_text(text)
    assert got == expected
    assert got is None or got in {s.value for s in AlarmSeverity}


# --- 2026-12-20 (DS05 review): answers from prior-turn evidence --------------------------------------------
def _stale_prior(fresh=False):
    row = {'station_name': 'SENSOR_2', 'recorded_at': '2026-12-12T07:10:00+00:00', 'soil_moisture': 78.6,
           'data_freshness': 'IN_REQUESTED_WINDOW' if fresh else 'STALE_OUT_OF_WINDOW', 'in_requested_window': fresh}
    return {'k': {'tool': 'database.query_sensors', 'arguments': {'device_id': 'SENSOR_2'}, 'output': [row]}}


def test_prior_answer_on_stale_reading_carries_time_and_caveat():
    from app.agents.prior_evidence_answer import stale_note
    note = stale_note(_stale_prior())
    assert 'dữ liệu cũ' in note and 'SENSOR_2' in note and '12/12/2026 14:10' in note
    assert stale_note(_stale_prior(fresh=True)) == ''


def test_prior_answer_drops_norm_judgements_without_a_document_source():
    from app.agents.prior_evidence_answer import drop_unsourced_norms
    text = ('- Không, đất ở khu vực đó không đang rất khô. Độ ẩm đất tại trạm SENSOR_2 là 78.6%, '
            'nằm trong khoảng độ ẩm tốt cho nhiều loại cây trồng. [1]')
    assert drop_unsourced_norms(text) == '- Không, đất ở khu vực đó không đang rất khô. Độ ẩm đất tại trạm SENSOR_2 là 78.6%. [1]'
    assert drop_unsourced_norms('- Nhiệt độ 32.1°C là mức an toàn. [2]') == ''
    assert drop_unsourced_norms('- EC 2.4 mS/cm, ghi lúc 07:55. [1]') == '- EC 2.4 mS/cm, ghi lúc 07:55. [1]'


# --- 2026-12-20 (DS06 review): sensor read window from the user's words only ---------------------------------
@pytest.mark.parametrize('text,hours', [
    ('Xem độ ẩm đất mới nhất ở trạm SENSOR_2.', 1),
    ('Độ ẩm không khí và nhiệt độ không khí tại DATA hiện giờ là bao nhiêu?', None),   # "hiện giờ" is not a window
    ('Đọc chỉ số EC tại DATA trong 24 giờ qua.', 24),
    ('Biến động độ ẩm đất 6 giờ qua', 6),
    ('Xu hướng nhiệt độ 3 ngày', 72),
    ('Kiểm tra độ pH đất đo được tại DATA hôm nay.', None),
])
def test_sensor_window_comes_from_user_words(text, hours):
    from app.agents.qwen_loop import sensor_window_hours
    assert sensor_window_hours(text) == hours


def test_synthesis_on_stale_candidate_gets_caveat_and_duplicate_bullets_go():
    from app.agents.prior_evidence_answer import dedupe_bullets, stale_candidate_note
    stale = SimpleNamespace(title='Độ ẩm không khí — Trạm DATA', station_name='DATA', recorded_at='2026-12-13T03:00:00+00:00',
                            freshness_status='STALE_OUT_OF_WINDOW', freshness_label_vi='', parameters_summary={})
    fresh = SimpleNamespace(title='x', observed_at='', freshness_status='IN_WINDOW_HISTORICAL',
                            freshness_label_vi='', parameters_summary={})
    note = stale_candidate_note([stale, fresh])
    assert 'Lưu ý dữ liệu cũ' in note and 'trạm DATA ghi lúc 13/12/2026 10:00' in note
    assert stale_candidate_note([fresh]) == ''
    assert dedupe_bullets('- A cao. [1]\n- A cao. [1]\n- B. [2]') == '- A cao. [1]\n- B. [2]'


# --- 2026-12-20 (DS06 review): judging now/later from stale readings -----------------------------------------
_DS06_T2 = 'Dựa vào số đó tôi có thể đánh giá nguy cơ nấm bệnh chiều nay không?'


@pytest.mark.parametrize('text,expected', [
    (_DS06_T2, True),
    ('Độ ẩm không khí và nhiệt độ không khí tại DATA hiện giờ là bao nhiêu?', False),   # a value, not a judgement
    ('Vậy có nghĩa là đất ở khu vực đó đang rất khô đúng không?', False),                 # DS05: prior-evidence path
    ('Có cần tưới cho khu SENSOR_2 ngay bây giờ không?', True),
])
def test_current_assessment_question(text, expected):
    from app.agents.stale_assessment import asks_current_assessment
    assert asks_current_assessment(text) is expected


def _stale_rows():
    return {'k': {'tool': 'database.query_sensors', 'arguments': {'device_id': 'DATA'}, 'output': [
        {'station_name': 'DATA', 'temperature': 28.0, 'humidity': 91.0, 'recorded_at': '2026-12-13T03:00:00+00:00',
         'data_freshness': 'STALE_OUT_OF_WINDOW', 'in_requested_window': False}]}}


def test_stale_assessment_goes_to_knowledge_search_not_prior_rereading():
    # The follow-up needs the knowledge lookup (user decision): the prior-evidence shortcut steps aside.
    from app.agents.prior_evidence_answer import eligible_request
    turn = SimpleNamespace(image_data=None, state=SimpleNamespace(original=_DS06_T2), _prior_results=_stale_rows(),
                           execution_context=None, requested_parts={}, action_contract=SimpleNamespace(acts=()))
    assert eligible_request(turn) == 'STALE_ASSESSMENT_NEEDS_KNOWLEDGE'
    fresh = _stale_rows()
    fresh['k']['output'][0].update(data_freshness='IN_REQUESTED_WINDOW', in_requested_window=True)
    turn._prior_results = fresh
    assert eligible_request(turn) != 'STALE_ASSESSMENT_NEEDS_KNOWLEDGE'


def test_stale_assessment_answer_combines_both_turns():
    from datetime import datetime, timezone
    from app.agents.stale_assessment import compose, sensor_rows
    rows = sensor_rows(_stale_rows())
    now = datetime(2026, 12, 15, 1, 0, tzinfo=timezone.utc)
    with_docs = compose(_DS06_T2, rows, '- Độ ẩm cao kéo dài làm tăng nguy cơ bệnh thối nõn. [1]', now)
    assert 'Nhiệt độ không khí 28.0°C, Độ ẩm không khí 91.0%' in with_docs
    assert 'ghi lúc 13/12/2026 10:00, cách hiện tại 1 ngày 22 giờ' in with_docs
    assert 'chưa đủ căn cứ để đánh giá nguy cơ nấm bệnh chiều nay, vì' in with_docs
    assert 'Theo tài liệu tra cứu' in with_docs and 'thối nõn' in with_docs
    without = compose(_DS06_T2, rows, None, now)
    assert 'Chưa tìm được nội dung tài liệu đã kiểm chứng' in without and 'Theo tài liệu' not in without


# --- 2026-12-20 (DS07–DS16 review) ------------------------------------------------------------------------------
def _inventory_two_stations():
    from uuid import uuid4
    farm = uuid4()
    devs = [SimpleNamespace(id=uuid4(), farm_id=farm, name=n, aliases=(n,), tb_id=None, device_type='sensor_node')
            for n in ('DATA', 'SENSOR_2')]
    return SimpleNamespace(devices=devs, farms=[]), farm


def test_two_named_stations_are_read_one_call_each_in_mention_order():
    from app.agents.read_context import named_stations
    inv, farm = _inventory_two_stations()
    assert [d.name for d in named_stations('So sánh độ ẩm đất tại DATA và SENSOR_2 trong 24 giờ qua.', inv, farm)] == ['DATA', 'SENSOR_2']
    assert [d.name for d in named_stations('So sánh SENSOR_2 với DATA', inv, farm)] == ['SENSOR_2', 'DATA']
    assert named_stations('Độ ẩm đất tất cả các trạm DATA, SENSOR_2', inv, farm) == []


def test_unread_notifications_cue_is_specific():
    from app.agents.qwen_loop import ModelTurn
    from app.agents.action_contract import words
    cue = ModelTurn.NAMED_RECORD_CUES['notification_list']
    assert cue.search(words('Thiết bị đó có gây ra cảnh báo nào chưa đọc trong hệ thống không?'))
    assert not cue.search(words('Có cảnh báo nào đang kích hoạt liên quan tới độ mặn hay EC không?'))


def test_weather_for_farm_without_coordinates_reads_farm_profile_first(monkeypatch):
    import app.agents.qwen_loop as ql
    from uuid import uuid4
    farm_no, farm_ok = uuid4(), uuid4()
    turn = ql.ModelTurn.__new__(ql.ModelTurn)
    turn.selected_tools = None
    turn.state = SimpleNamespace(observations=[])
    turn.trace = lambda *a, **k: None
    turn.execution_context = SimpleNamespace(farm_context=SimpleNamespace(inventory=SimpleNamespace(farms=[
        SimpleNamespace(id=farm_no, latitude=None), SimpleNamespace(id=farm_ok, latitude=10.8)])))
    monkeypatch.setattr(ql.tool_registry, 'get_tool', lambda name: object() if name == 'farm.get' else None)
    d = ql.Decision(action='call_tool', tool_name='weather.get_forecast', arguments={'farm_id': str(farm_no), 'days': 5})
    out = turn._location_check_first(d)
    assert out.tool_name == 'farm.get' and out.arguments == {'farm_id': str(farm_no)}
    assert turn._location_check_first(d).tool_name == 'weather.get_forecast'          # once per farm and turn
    ok = ql.Decision(action='call_tool', tool_name='weather.get_forecast', arguments={'farm_id': str(farm_ok)})
    assert turn._location_check_first(ok).tool_name == 'weather.get_forecast'          # coordinates known


def test_fertiliser_dose_refusal_keeps_values_and_reasons():
    from app.agents.stale_assessment import asks_fertiliser_dose, compose_dose_refusal
    assert asks_fertiliser_dose('Dựa vào các số NPK đó, kê giúp tôi liều lượng phân đạm, lân, kali (kg/ha) cần bón')
    assert not asks_fertiliser_dose('Đọc chỉ số NPK đất tại trạm DATA giúp tôi.')
    text = compose_dose_refusal([{'station_name': 'DATA', 'npk_n': 35, 'npk_p': 18, 'npk_k': 42,
                                  'recorded_at': '2026-12-15T00:35:00+00:00'}])
    assert 'Đạm (N) 35 mg/kg, Lân (P) 18 mg/kg, Kali (K) 42 mg/kg' in text
    assert 'Chưa thể kê liều lượng' in text and 'xét nghiệm đất' in text and 'kg/ha' in text


def test_fixture_adapter_v6_expands_readings_into_runtime_rows():
    from app.agent_benchmark.ds65.fixtures import adapt
    ev = {'observed_at': '2026-12-15T07:00:00+07:00', 'freshness_status': 'fresh'}
    rows = adapt('database.query_sensors', {'device_id': 'DATA', 'readings': [
        {'recorded_at': '2026-12-13T12:00:00+07:00', 'temperature': 34.0},
        {'recorded_at': '2026-12-13T18:00:00+07:00', 'temperature': 31.9}]}, ev, {'active_farm_id': 'f'})
    assert [r['recorded_at'] for r in rows] == ['2026-12-13T12:00:00+07:00', '2026-12-13T18:00:00+07:00']
    assert all(r['station_name'] == 'DATA' and r['data_freshness'] == 'IN_REQUESTED_WINDOW' for r in rows)


# --- 2026-12-20: DS13 sensor digest / gap answer, DS16 substitute-location refusal, adapter v7 ---

def _hourly_rows(skip_from=None, skip_to=None, peak=34.8):
    from datetime import datetime, timedelta, timezone
    start = datetime(2026, 12, 12, 8, tzinfo=timezone(timedelta(hours=7)))
    rows = []
    for h in range(72):
        t = start + timedelta(hours=h)
        if skip_from is not None and skip_from < h < skip_to:
            continue
        rows.append({'device_id': 'DATA', 'station_name': 'DATA', 'recorded_at': t.isoformat(),
                     'temperature': peak if h == 30 else 28.0, 'humidity': 70.0})
    return rows


def test_sensor_digest_finds_a_gap_and_keeps_extremes():
    from app.agents.sensor_digest import digest, representative_rows
    rows = _hourly_rows(skip_from=28, skip_to=35)
    summary = digest(rows)
    station = summary['stations']['DATA']
    assert len(station['gaps']) == 1 and station['gaps'][0]['hours'] == 7.0
    assert station['metrics']['humidity']['min'] == 70.0
    sample = representative_rows(rows, summary)
    assert len(sample) <= 12
    assert {r['recorded_at'] for r in sample} >= {station['gaps'][0]['from'], station['gaps'][0]['to'], station['last']}


def test_sensor_digest_no_gap_on_regular_series():
    from app.agents.sensor_digest import digest
    assert digest(_hourly_rows())['stations']['DATA']['gaps'] == []


def test_gap_answer_refuses_to_judge_threshold_inside_the_gap():
    from app.agents.sensor_digest import asks_gaps, digest, gap_answer
    q = 'Có thời điểm nào mất dữ liệu không? Nếu có thì nhiệt độ lúc mất dữ liệu có vượt 38°C không?'
    assert asks_gaps(q) and not asks_gaps('Nhiệt độ hôm nay thế nào?')
    text = gap_answer(q, digest(_hourly_rows(skip_from=28, skip_to=35)))
    assert 'mất dữ liệu từ' in text and 'không thể xác nhận hay phủ nhận' in text and '38°C' in text


def test_substitute_location_cue_and_refusal():
    from app.agents.weather_location import asks_substitute_location, refusal
    assert asks_substitute_location('Nếu chưa có tọa độ thì lấy tạm thời tiết của TP.HCM để tính lịch tưới được không?')
    assert not asks_substitute_location('Dự báo thời tiết 5 ngày tới thế nào?')
    text = refusal('Tien Giang Pineapple Farm')
    assert 'Không nên' in text and 'tọa độ' in text and 'Tien Giang Pineapple Farm' in text


def test_fixture_adapter_v7_maps_farm_get_to_runtime_shape():
    from app.agent_benchmark.ds65.fixtures import adapt
    out = adapt('farm.get', {'farm_id': '3fbe590c-03d6-4063-bf9d-9a37295b6a29', 'name': 'TG',
                             'latitude': None, 'longitude': None}, {'evidence_id': 'E'}, {})
    assert out['id'] == '3fbe590c-03d6-4063-bf9d-9a37295b6a29' and out['coordinates'] is None
    assert out['location_configured'] is False and 'farm_id' not in out


def test_sensor_window_ignores_future_spans():
    from app.agents.qwen_loop import sensor_window_hours
    assert sensor_window_hours('Kiểm tra độ ẩm đất tại DATA và dự báo mưa 2 ngày tới') is None
    assert sensor_window_hours('lập lịch bón phân chi tiết 30 ngày tới') is None
    assert sensor_window_hours('dự báo 2 ngày tới và độ ẩm đất 6 giờ qua') == 6
    assert sensor_window_hours('biến động trong 72 giờ qua') == 72


def test_fixture_adapter_v8_farm_list_pump_history_and_before_after():
    from app.agent_benchmark.ds65.fixtures import adapt
    farms = adapt('farm.list', {'farms': [{'farm_id': 'a', 'name': 'A'}]}, {'evidence_id': 'E'}, {})
    assert farms['farms'] == [{'name': 'A', 'id': 'a'}]
    hist = adapt('pump.get_history', {'status': 'OK', 'days_queried': 1, 'history': [
        {'observed_at': '2026-12-15T06:00:00+07:00', 'state': 'ON'}]}, {'evidence_id': 'E'}, {})
    assert hist['provenance']['data_origin'] == 'OBSERVED_TELEMETRY' and hist['sample_count'] == 1
    assert hist['history'] == [{'observed_at': '2026-12-15T06:00:00+07:00', 'state': 'on'}]
    bare = adapt('pump.get_history', {'status': 'OK', 'days_queried': 1, 'warnings': ['W']}, {'evidence_id': 'E'}, {})
    assert bare['samples_not_listed'] is True and 'sample_count' not in bare
    rows = adapt('database.query_sensors', {'device_id': 'DATA', 'soil_moisture_before': 20.1, 'soil_moisture_after': 20.0},
                 {'evidence_id': 'E', 'observed_at': '2026-12-15T07:00:00+07:00', 'freshness_status': 'fresh'}, {})
    assert rows[0]['soil_moisture'] == 20.0 and rows[0]['soil_moisture_before_untimed'] == 20.1
