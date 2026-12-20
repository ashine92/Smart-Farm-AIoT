"""Real decision parsing/resolver/registry boundaries; scripted model only."""
import json
from unittest.mock import AsyncMock
import pytest

from app.agents.action_contract import current_action_contract
from app.agents.qwen_loop import QwenTurn
from app.mcp.core.types import MCPToolResult
from app.mcp.search.semantic_index import tool_search_text
from test_qwen_loop import env, proposal


@pytest.mark.parametrize('query,acts', [
    ('Bật bơm test trong 1 phút.', {'pump_control'}),
    ('Xem lịch sử bật tắt trong 30 ngày của bơm', {'history_read'}),
    ('Xem lịch sử bơm trong 1 phút vừa qua', {'history_read'}),
    ('Bơm đang bật hay tắt?', {'state_read'}),
    ('Có nên bật bơm không?', {'irrigation_analysis'}),
    ('Please turn on the pump for 1 minute', {'pump_control'}),
    ('Liệt kê các trang trại', set()),
])
def test_current_literal_request_contract_is_not_tool_routing(query, acts):
    assert current_action_contract([query]).acts == acts


@pytest.fixture
def capability_env(env):
    from app.mcp.tools import register_all_tools
    from app.mcp.core.tool_registry import tool_registry
    register_all_tools()
    env.registry._tools.clear()
    for name in ('pump.get_history', 'device.control', 'irrigation.analyze_need'):
        definition = tool_registry.get_tool(name).model_copy(deep=True)
        env.registry._tools[name] = definition
        async def handler(_name=name, **args):
            env.calls.append((_name, args))
            return MCPToolResult.json_result({'records': [], 'complete': True})
        env.registry._handlers[name] = handler
    return env


@pytest.mark.asyncio
async def test_wrong_capability_redecides_not_history_schema_repair(capability_env):
    e = capability_env
    turn = e.turn([proposal('pump.get_history', {'days': 0, 'hours': 0}),
                   proposal('device.control', {'action': 'on'})], query='Bật bơm test trong 1 phút.')
    await turn.run()
    assert turn.interaction['kind'] == 'selection'
    assert turn.pending_tool == 'device.control'
    # Timed pump runs were removed (2026-12-18 decision, DS62): a duration is never carried into the proposal.
    assert 'duration_minutes' not in turn.pending_args
    assert turn.state.model_calls == 2 and not e.calls
    assert not turn._pump_history_windows
    assert turn.argument_repairs == 0 and turn.capability_redecisions == 1
    traces = [t for t in turn.state.trace if t['phase'] == 'retrieval']
    assert traces[0]['candidates'] == ['device.control']  # incompatible capabilities filtered before retrieval
    assert traces[1]['candidates'] == ['device.control']
    assert not any(t.get('argument_repair_for') for t in traces)
    assert any(t.get('error_code') == 'CAPABILITY_MISMATCH' for t in turn.state.trace)
    payload = json.loads(e.service.get_chat_message_content.call_args_list[1].kwargs['chat_history'].messages[-1].content)
    assert payload['original'] == turn.state.original
    assert payload['action_contract']['requested_acts'] == ['pump_control']
    assert payload['validation_errors']
    assert payload['action_contract']['matching_candidates'] == ['device.control']


@pytest.mark.asyncio
async def test_repeated_wrong_capability_stops_after_one_redecision(capability_env):
    e = capability_env
    turn = e.turn([proposal('pump.get_history', {'hours': 0})] * 3, query='Bật bơm test trong 1 phút.')
    text = await turn.run()
    assert turn.state.model_calls == 2 and turn.state.reason == 'CAPABILITY_MISMATCH'
    assert 'hành động phù hợp' in text and 'dịch vụ sẵn sàng' not in text
    assert not e.calls and turn.argument_repairs == 0
    assert not any(t.get('status') == 'started' for t in turn.state.trace if t['phase'] == 'model_request')


@pytest.mark.asyncio
async def test_correct_capability_bad_schema_repairs_only_that_schema(capability_env):
    e = capability_env
    turn = e.turn([proposal('device.control', {'action': 'on', 'bad': 1}),
                   proposal('device.control', {'action': 'on'})], query='Bật bơm test trong 1 phút.')
    await turn.run()
    assert turn.interaction['kind'] == 'selection' and not e.calls
    assert turn.argument_repairs == 1 and turn.capability_redecisions == 0
    assert any(t.get('argument_repair_for') == 'device.control' for t in turn.state.trace)


@pytest.mark.asyncio
async def test_minute_history_is_read_but_unsupported_not_default_seven_days(capability_env):
    e = capability_env
    turn = e.turn([proposal('pump.get_history')], query='Xem lịch sử bơm trong 1 phút vừa qua.')
    text = await turn.run()
    assert turn.state.reason == 'HISTORY_WINDOW_UNSUPPORTED'
    assert turn.state.model_calls == 1 and not e.calls and not turn.interaction
    assert 'theo phút' in text and not turn._pump_history_windows


@pytest.mark.asyncio
@pytest.mark.parametrize('query', ['Xem lịch sử bật tắt bơm trong 30 ngày.', 'Bơm đang bật hay tắt?'])
async def test_read_request_never_authorizes_control_even_if_model_requests_it(capability_env, query):
    e = capability_env
    turn = e.turn([proposal('device.control', {'action': 'on'})] * 2, query=query)
    await turn.run()
    assert not e.calls and not turn.interaction
    assert turn.state.reason == 'CAPABILITY_MISMATCH'


@pytest.mark.asyncio
async def test_previous_turn_does_not_pin_tool_or_contract(capability_env):
    e = capability_env
    history_turn = e.turn([proposal('pump.get_history')], query='Xem lịch sử bơm trong 30 ngày.')
    control_turn = e.turn([proposal('device.control', {'action': 'on'})], query='Bật bơm test trong 1 phút.')
    await control_turn.run()
    assert control_turn.interaction['kind'] == 'selection'
    assert control_turn.last_decision['tool_name'] == 'device.control'
    assert not history_turn.state.trace and history_turn.last_decision is None
    assert history_turn.action_contract.acts == {'history_read'}
    assert control_turn.action_contract.acts == {'pump_control'}
    assert getattr(e.ctx, '_previous_target', {}) == {}  # Model decisions are not inherited as authority.


def test_metadata_changes_invalidate_catalog_fingerprint(capability_env):
    t = capability_env.registry.get_tool('device.control')
    # Timed runs were removed (DS62 decision); the description must not promise a timer.
    assert t.operation_kind == 'pump_control' and 'pending action' in t.description
    before = tool_search_text(t)
    assert tool_search_text(t.model_copy(update={'operation_kind': 'history_read'})) != before
    assert tool_search_text(t.model_copy(update={'description': t.description + ' changed'})) != before


@pytest.mark.asyncio
async def test_same_invalid_arguments_are_not_repaired_three_times(capability_env):
    e = capability_env
    turn = e.turn([proposal('device.control', {'action':'on','bad':1})] * 3,
                  query='Bật bơm test trong 1 phút.')
    await turn.run()
    assert turn.state.reason == 'ARGUMENT_REPAIR_EXHAUSTED'
    assert turn.state.model_calls == 2 and not e.calls and not turn.interaction
    assert turn.argument_repairs == 1 and turn.capability_redecisions == 0


@pytest.mark.asyncio
async def test_model_invented_channel_cannot_be_saved_in_selection(capability_env):
    e = capability_env
    turn = e.turn([proposal('device.control', {'action':'on','channel_id':'invented'}),
                   proposal('device.control', {'action':'on'})], query='Bật bơm test trong 1 phút.')
    await turn.run()
    assert turn.interaction['kind']=='selection' and not e.calls
    assert 'channel_id' not in turn.pending_args
    assert turn.argument_repairs == 1
    assert any('UNVERIFIED_CHANNEL_ARGUMENT' in str(t.get('reason','')) for t in turn.state.trace)


@pytest.mark.asyncio
async def test_prompt_schema_matches_native_schema_and_excludes_backend_slots(capability_env):
    e = capability_env
    turn = e.turn([proposal('device.control', {'action':'on'})],query='Bật bơm test trong 1 phút.')
    await turn.run()
    wire = e.service.get_chat_message_content.call_args.kwargs
    payload = json.loads(wire['chat_history'].messages[-1].content)
    native_schema=wire['settings'].format
    native_calls = ({variant['properties']['tool_name']['enum'][0]:variant['properties']['arguments']
                    for variant in native_schema['oneOf']
                    if variant['properties']['action'].get('enum')==['call_tool']} if 'oneOf' in native_schema else
                    {name:native_schema['properties']['arguments'] for name in native_schema['properties']['tool_name']['enum']})
    for t in payload['tools']:
        assert t['schema']==native_calls[t['name']]
        assert not {'channel_id','control_binding_hash','farm_id','device_id','soil_moisture_pct','forecast_rain_mm'} & set(t['schema']['properties'])


def test_compound_current_request_preserves_multiple_capabilities():
    contract = current_action_contract(['Xem lịch sử bơm trong 30 ngày', 'Bật bơm trong 1 phút'])
    assert contract.accepts('history_read') and contract.accepts('pump_control')
    assert contract.accepts(None)  # A generic prerequisite is not silently selected or blocked.


@pytest.mark.asyncio
async def test_redecision_cannot_restore_user_deselected_control(capability_env):
    e = capability_env
    turn = e.turn([proposal('pump.get_history'), {'action':'cannot_complete', 'missing':'Không có capability điều khiển trong công cụ đã chọn'}],
                  query='Bật bơm test trong 1 phút.', selected_tools=['pump.get_history'])
    await turn.run()
    assert not e.calls and not turn.interaction
    assert [t['candidates'] for t in turn.state.trace if t['phase']=='retrieval'] == [[], []]
