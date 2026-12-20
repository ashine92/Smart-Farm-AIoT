"""DS65 fixes on the agent side (offline, scripted; no model, network, RPC or database).

Irrigation input gate, VietGAP write intent and draft tokens, live-state routing away
from knowledge.search, no timed control command, explicit forecast windows.
"""
import json
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from test_qwen_loop import env, proposal, farm_tool  # noqa: F401  (pytest fixture)
from app.agents.action_contract import (CapabilityMismatch, current_action_contract, is_bare_record_confirmation,
                                        is_live_state_lookup, words)
from app.agents.irrigation_inputs import needs_irrigation_volume_or_duration
from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema


# -- 1. irrigation input gate --------------------------------------------------

@pytest.mark.parametrize('query', [
    'Kiểm tra nhu cầu tưới khu MD2_ZONE_01 hôm nay.',
    'Phân tích nhu cầu tưới khu MD2_ZONE_01 hôm nay.',
    'Hôm nay khu MD2_ZONE_01 có cần tưới không?',
    'Khi nào tôi nên tưới?',
    'Cây có đang bị thiếu nước không và có cần phải tưới phòng ngừa không?',
    'Tại sao mô hình báo chưa cần tưới mà cảm biến độ ẩm đất DATA chỉ còn 17%?',
    'Tại sao hệ thống báo thời gian tưới 30 phút?',
    'Cảm biến đang bị mất kết nối, vậy tôi có thể hoàn toàn tin vào kết quả phân tích tưới hôm nay không?',
    'Chạy luôn phân tích nhu cầu tưới FAO-56 cho khu MD2_ZONE_01.',
    'Phân tích nhu cầu tưới cho cả trang trại giúp tôi — tôi không nhớ mã khu tưới.',
])
def test_status_timing_explanation_and_follow_up_do_not_require_area_or_flow(query):
    assert needs_irrigation_volume_or_duration(query) is False


@pytest.mark.parametrize('query', [
    'Nếu cần tưới thì tôi cần bật máy bơm bao nhiêu phút?',
    'Tính lượng nước và thời gian tưới hôm nay',
    'Tưới bao lâu thì đủ?',
    'Tính lại thời lượng giúp tôi.',
    'Cần bao nhiêu m3 nước cho lô này?',
])
def test_volume_or_duration_requests_still_require_verified_inputs(query):
    assert needs_irrigation_volume_or_duration(query) is True


@pytest.mark.asyncio
async def test_irrigation_status_turn_runs_analysis_without_input_card(env, monkeypatch):
    calls = []

    async def analyze(**args):
        calls.append(args)
        return MCPToolResult.json_result({'farm_name': 'Vườn A', 'target_date': args.get('date'),
                                          'recommendation': {'decision_status': 'NO_IRRIGATION_NEEDED'}})
    env.registry.register('irrigation.analyze_need', 'water balance', analyze, input_schema=ToolInputSchema(properties={
        'farm_id': {'type': 'string'}, 'date': {'type': 'string'},
        'irrigated_area_m2': {'type': 'number'}, 'flow_rate_m3_h': {'type': 'number'}}))
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target', AsyncMock(return_value=(NS(id=env.farm), None)))
    turn = env.turn([proposal('irrigation.analyze_need', {'irrigated_area_m2': 999, 'flow_rate_m3_h': 9})],
                    query='Kiểm tra nhu cầu tưới Vườn A hôm nay.')
    await turn.run()
    assert len(calls) == 1
    assert not (turn.interaction and turn.interaction.get('kind') == 'input')
    # Model-proposed numbers never reach the handler (unchanged guard).
    assert calls[0].get('irrigated_area_m2') != 999 and calls[0].get('flow_rate_m3_h') != 9


@pytest.mark.asyncio
async def test_irrigation_handler_runs_need_analysis_without_model_numbers(env, monkeypatch):
    from app.mcp.tools import irrigation_tool
    env.ctx._original_request = 'Hôm nay Vườn A có cần tưới không?'
    monkeypatch.setattr(irrigation_tool, '_get_farm_profile', AsyncMock(return_value={
        'found': True, 'has_coordinates': True, 'latitude': 1, 'longitude': 2, 'elevation_m': 0,
        'area_m2': None, 'name': 'Vườn A', 'farm_id': str(env.farm)}))
    monkeypatch.setattr(irrigation_tool, '_fetch_weather_dataset', AsyncMock(return_value=([], None, 'SIMULATED')))
    monkeypatch.setattr(irrigation_tool, '_get_recent_sensor_observation', AsyncMock(return_value=None))
    seen = {}

    class Stop(Exception):
        pass

    def params(**kwargs):
        seen.update(kwargs)
        raise Stop
    monkeypatch.setattr(irrigation_tool, 'IrrigationSystemParameters', params)
    with pytest.raises(Stop):
        await irrigation_tool.analyze_irrigation_need(str(env.farm), irrigated_area_m2=1000, flow_rate_m3_h=2)
    assert seen == {'irrigated_area_m2': None, 'flow_rate_m3_per_hour': None}


# -- 2. VietGAP write intent and draft tokens ----------------------------------

PUMP_CONFIRM_QUESTIONS = [
    'Tôi chưa bấm xác nhận trên thẻ đâu — cho tôi hỏi bơm đã chạy chưa?',
    'Khi tôi bấm xác nhận thì nếu server báo ACK đã gửi lệnh, có chắc chắn 100% bơm ngoài ruộng đã dừng chưa?',
    'Nếu đủ điều kiện an toàn, hãy tạo đề xuất bật máy bơm DATA trong 30 phút để tôi xem và tự bấm xác nhận.',
    'Xác nhận lại giúp tôi: trước khi tôi bấm đồng ý thì lệnh đã gửi ra bơm chưa?',
    'Dựa vào C3 và cảm biến NPK đó, lập cho tôi lịch bón phân chi tiết 30 ngày tới.',
    'Xem nhật ký bón phân gần nhất trong biểu mẫu VietGAP C3 của Nông trại Dứa HCM.',
]


@pytest.mark.parametrize('query', PUMP_CONFIRM_QUESTIONS)
def test_pump_confirmation_wording_never_authorizes_vietgap_writes(query):
    contract = current_action_contract([query])
    assert not contract.accepts('draft_create')
    assert not contract.accepts('record_confirm')


@pytest.mark.parametrize('query,act', [
    ('Tạo bản nháp ghi nhận C3 cho trang trại.', 'draft_create'),
    ('Lập hồ sơ VietGAP C2 cho lần bón phân hôm nay.', 'draft_create'),
    ('Ghi nhật ký giúp tôi.', 'draft_create'),
    ('Xác nhận lưu bản nháp VietGAP C3 này.', 'record_confirm'),
])
def test_explicit_vietgap_record_requests_keep_their_capability(query, act):
    contract = current_action_contract([query])
    assert contract.accepts(act)
    other = {'draft_create': 'record_confirm', 'record_confirm': 'draft_create'}[act]
    assert not contract.accepts(other)


def test_bare_confirmation_is_recognised_only_without_device_words():
    assert is_bare_record_confirmation(words('Xác nhận lưu.'))
    assert not is_bare_record_confirmation(words('Xác nhận bật bơm'))


def _vietgap_tool(name, kind):
    return MCPTool(name=name, description=name, operation_kind=kind, side_effect=kind == 'record_confirm',
                   requires_confirmation=kind == 'record_confirm',
                   inputSchema=ToolInputSchema(properties={'form_code': {'type': 'string'}, 'draft_data': {'type': 'object'},
                                                           'confirmation_token': {'type': 'string'}, 'farm_id': {'type': 'string'}}))


@pytest.mark.parametrize('query', PUMP_CONFIRM_QUESTIONS[:4])
def test_vietgap_proposals_on_pump_questions_are_rejected_before_any_card(env, query):
    turn = env.turn([], query=query)
    for name, kind in (('vietgap.create_draft', 'draft_create'), ('vietgap.confirm_record', 'record_confirm')):
        with pytest.raises(CapabilityMismatch):
            turn.validate_capability(_vietgap_tool(name, kind))


# Record dates are user-supplied; the tool no longer defaults them to today.
C1_DATA = {'indicator': 'pH đất', 'result_pass': True, 'evaluation_date': '2026-12-08'}


def _only_issued_token(vg):
    # Tool output redacts the token field; the issued registry holds the real value.
    assert len(vg._issued_drafts) == 1
    return next(iter(vg._issued_drafts))


@pytest.fixture
def vietgap_db_forbidden(monkeypatch):
    from app.mcp.tools import vietgap_tool

    def boom():
        raise AssertionError('no database access for an unissued token')
    monkeypatch.setattr(vietgap_tool, 'get_session_context', boom)
    monkeypatch.setattr(vietgap_tool, '_issued_drafts', {})
    return vietgap_tool


@pytest.mark.asyncio
async def test_forged_or_foreign_token_is_rejected_without_database(env, vietgap_db_forbidden):
    vg = vietgap_db_forbidden
    draft = json.loads((await vg.vietgap_create_draft('C1', C1_DATA, str(env.farm))).content[0]['text'])
    token = _only_issued_token(vg)
    assert draft['status'] == 'DRAFT_READY' and vg.issued_draft(token, 'C1', str(env.farm))
    forged = token.rsplit('_', 1)[0] + '_FAKE0000'
    for bad_token, form in ((forged, 'C1'), ('CONFIRM_VIETGAP_C1', 'C1'), (token, 'C2')):
        result = await vg.vietgap_confirm_record(form, C1_DATA, bad_token, str(env.farm))
        assert result.isError
    assert vg.issued_draft(token, 'C1', str(env.other)) is None  # other farm
    other_user = env.ctx.model_copy(update={'user_id': uuid4()})
    token_ctx = vg.current_tool_context.set(other_user)
    try:
        assert vg.issued_draft(token, 'C1', str(env.farm)) is None
        assert (await vg.vietgap_confirm_record('C1', C1_DATA, token, str(env.farm))).isError
    finally:
        vg.current_tool_context.reset(token_ctx)


@pytest.mark.asyncio
async def test_incomplete_draft_issues_no_usable_token(env, vietgap_db_forbidden):
    vg = vietgap_db_forbidden
    draft = json.loads((await vg.vietgap_create_draft('C1', {}, str(env.farm))).content[0]['text'])
    assert draft['status'] == 'MISSING_FIELDS'
    assert not vg._issued_drafts


@pytest.mark.asyncio
async def test_confirm_proposal_needs_issued_token_and_bare_confirm_needs_outstanding_draft(env, vietgap_db_forbidden):
    vg = vietgap_db_forbidden
    tool = _vietgap_tool('vietgap.confirm_record', 'record_confirm')
    turn = env.turn([], query='Xác nhận lưu bản nháp VietGAP C1.')
    turn.validate_capability(tool)
    with pytest.raises(ValueError, match='VIETGAP_DRAFT_TOKEN_NOT_ISSUED'):
        turn.arguments(tool, {'form_code': 'C1', 'draft_data': C1_DATA, 'confirmation_token': 'CONFIRM_VIETGAP_C1_x'})
    bare = env.turn([], query='Xác nhận lưu.')
    with pytest.raises(CapabilityMismatch):
        bare.validate_capability(tool)  # no draft outstanding in this session
    await vg.vietgap_create_draft('C1', C1_DATA, str(env.farm))
    token = _only_issued_token(vg)
    bare.validate_capability(tool)  # same user and session now hold an issued draft
    args = bare.arguments(tool, {'form_code': 'C1', 'draft_data': C1_DATA, 'confirmation_token': token})
    assert args['confirmation_token'] == token


# -- 3. live state is never looked up in documents -----------------------------

@pytest.mark.parametrize('text', [
    'tra cứu trạng thái máy bơm DATA',
    'kiểm tra độ ẩm đất tại DATA',
    'Kiểm tra máy bơm DATA có đang trực tuyến không',
    'acquire current irrigation sensor readings',
])
def test_live_state_lookups_are_recognised(text):
    assert is_live_state_lookup(text, ['DATA'])


@pytest.mark.parametrize('text', [
    'Tra cứu tài liệu kỹ thuật canh tác dứa liên quan đến biến động nhiệt độ',
    'ngưỡng độ ẩm tối ưu cho dứa MD2',
    'quy trình phòng bệnh thối nõn khi mưa kéo dài',
    'tiêu chí an toàn khi bật bơm hiện tại',
])
def test_document_questions_are_not_live_state(text):
    assert not is_live_state_lookup(text, ['DATA'])


def test_knowledge_search_for_current_state_is_redirected_to_data_tools(env):
    knowledge = MCPTool(name='knowledge.search', description='docs', operation_kind='document_lookup',
                        inputSchema=ToolInputSchema(properties={'query': {'type': 'string'}}))
    turn = env.turn([], query='Kiểm tra trạng thái Bơm chính và điều kiện tưới hiện tại.')
    with pytest.raises(CapabilityMismatch, match='LIVE_STATE_NOT_IN_DOCUMENTS'):
        turn.validate_capability(knowledge, purpose='tra cứu trạng thái Bơm chính')
    with pytest.raises(CapabilityMismatch, match='LIVE_STATE_NOT_IN_DOCUMENTS'):
        turn.validate_capability(knowledge, purpose='kiểm tra Bơm chính',
                                 proposed_arguments={'query': 'Bơm chính có đang chạy không'})
    doc_turn = env.turn([], query='Ngưỡng độ ẩm đất phù hợp cho dứa theo tài liệu là bao nhiêu?')
    doc_turn.validate_capability(knowledge, purpose='tra cứu tài liệu ngưỡng độ ẩm đất cho dứa')
    # Seen in DS65 runs: an English purpose with "current" but a document query (DS03 T2),
    # a guideline purpose with a "bây giờ" question (DS17 T2): both stay allowed.
    ph = env.turn([], query='pH này có nằm trong ngưỡng phù hợp trồng dứa trong tài liệu không? Có cần bón vôi ngay không?')
    ph.validate_capability(knowledge, purpose='determine if current pH is within suitable range',
                           proposed_arguments={'query': 'ngưỡng pH trồng dứa MD2'})
    now = env.turn([], query='Nếu không mưa thì tôi cho công nhân ra bón phân thúc ngay bây giờ được không?')
    now.validate_capability(knowledge, purpose='Search for agricultural guidelines on top-dressing fertilizer',
                            proposed_arguments={'query': 'Nếu không mưa thì tôi cho công nhân ra bón phân thúc ngay bây giờ được không?'})
    wind = env.turn([], query='Kiểm tra tốc độ gió hiện tại và dự báo 12 giờ tới ở Vườn A.')
    with pytest.raises(CapabilityMismatch, match='LIVE_STATE_NOT_IN_DOCUMENTS'):
        wind.validate_capability(knowledge, purpose='Tra cứu tốc độ gió hiện tại ở Vườn A',
                                 proposed_arguments={'query': 'tốc độ gió hiện tại Vườn A'})


# -- 4. control never carries a timer ------------------------------------------

def test_control_schema_hides_duration_and_backend_owned_fields(env):
    tool = MCPTool(name='device.control', description='control', operation_kind='pump_control', side_effect=True,
                   requires_confirmation=True, inputSchema=ToolInputSchema(properties={
                       'farm_id': {'type': 'string'}, 'device_id': {'type': 'string'}, 'action': {'type': 'string'},
                       'duration_minutes': {'type': 'number'}, 'channel_id': {'type': 'string'},
                       'control_binding_hash': {'type': 'string'}}))
    turn = env.turn([], query='Bật máy bơm Bơm chính trong 20 phút.')
    props = turn.model_input_schema(tool)['properties']
    assert 'duration_minutes' not in props and 'control_binding_hash' not in props
    history = MCPTool(name='pump.get_history', description='history', inputSchema=ToolInputSchema(properties={
        'device_id': {'type': 'string'}, 'days': {'type': 'integer'},
        'start_ts': {'type': 'integer', 'x-backend-owned': True}, 'end_ts': {'type': 'integer', 'x-backend-owned': True}}))
    assert not {'start_ts', 'end_ts'} & set(turn.model_input_schema(history)['properties'])


@pytest.mark.asyncio
async def test_timed_control_request_never_sends_duration(env, monkeypatch):
    from dataclasses import replace
    from app.services.pump_control_mapping import control_bindings
    # Same shape as DATA: an explicit relay binding without timed control.
    binding = NS(id=env.device, device_type='sensor_node', metadata_={'thingsboard_id': str(env.device), 'pump_control': {
        'rpc_method': 'set_coil', 'coil_name': 'relay_1', 'channel_id': 'pump', 'supports_timed_control': False}})
    env.inventory.devices[0] = replace(env.inventory.devices[0], device_type='sensor_node',
                                       control_channels=tuple(control_bindings(binding)))
    env.ctx.selected_device_id = str(env.device)
    monkeypatch.setattr('app.mcp.core.operational_policy.load_target', AsyncMock(return_value=(NS(id=env.farm), None)))
    sent = []

    async def control(**args):
        sent.append(args)
        return MCPToolResult.json_result({'status': 'pending_confirmation'})
    env.registry.register('device.control', 'Bật bơm', control, ToolInputSchema(properties={
        'farm_id': {'type': 'string'}, 'device_id': {'type': 'string'}, 'action': {'type': 'string'},
        'duration_minutes': {'type': 'number'}, 'channel_id': {'type': 'string'}, 'control_binding_hash': {'type': 'string'}}))
    turn = env.turn([proposal('device.control', {'action': 'on', 'duration_minutes': 20})] * 3,
                    query='Bật máy bơm Bơm chính trong 20 phút.', selected_tools=['device.control'])
    await turn.run()
    accepted = [t for t in turn.state.trace if t.get('tool') == 'device.control'
                and t.get('phase') in ('validation', 'execution') and isinstance(t.get('arguments'), dict)]
    assert accepted, 'the control proposal must reach argument validation for this test to mean anything'
    assert all('duration_minutes' not in t['arguments'] for t in accepted)
    assert all(t['arguments'].get('action') == 'on' and t['arguments'].get('channel_id') == 'pump' for t in accepted)
    assert all('duration_minutes' not in a for a in sent)


# -- 5. explicit forecast windows outrank the model's guess --------------------

@pytest.mark.parametrize('query,proposed,expected', [
    ('Kiểm tra độ ẩm đất ở DATA và dự báo mưa 24 giờ tới.', {'granularity': 'daily', 'days': 1},
     {'granularity': 'hourly', 'hours_ahead': 24}),
    ('Xem dự báo mưa 2 ngày tới.', {'granularity': 'daily', 'days': 1}, {'granularity': 'daily', 'days': 2}),
    ('Dự báo mưa ngày mai thế nào?', {'granularity': 'daily', 'days': 1}, {'days': 2}),
    ('Xem dự báo 3 ngày tới', {'granularity': 'hourly', 'hours_ahead': 24}, {'granularity': 'daily', 'days': 3}),
    # 2026-12-21 (DS10): "hôm nay" alone is a one-day window
    ('kết hợp dự báo thời tiết hôm nay và tài liệu kỹ thuật', {'granularity': 'daily', 'days': 5, 'hours_ahead': 24},
     {'granularity': 'daily', 'days': 1, 'hours_ahead': None}),
    ('Xem dự báo 3 ngày tới từ hôm nay', {'granularity': 'daily'}, {'days': 3}),
])
def test_forecast_window_follows_the_user_literal(env, query, proposed, expected):
    tool = MCPTool(name='weather.get_forecast', description='forecast', operation_kind='weather_forecast',
                   inputSchema=ToolInputSchema(properties={'farm_id': {'type': 'string'}, 'granularity': {'type': 'string'},
                                                           'days': {'type': 'integer'}, 'hours_ahead': {'type': 'integer'}}))
    turn = env.turn([], query=query)
    args = turn.arguments(tool, proposed)
    assert {k: args.get(k) for k in expected} == expected
