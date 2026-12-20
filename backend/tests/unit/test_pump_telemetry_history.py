"""Real resolver, HTTP pagination/parser and policy; RPC is never used."""
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timezone
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
REAL_HTTP_CLIENT = httpx.AsyncClient

from app.agents.unified_router import DeviceInventoryRecord, FarmDeviceInventory, FarmInventoryRecord
from app.agents.operational_requests import resolve_target
from app.agents.operational_results import render_operation
from app.core.action_confirmation import get_pending_action
from app.mcp.core.context import ToolExecutionContext, current_tool_context
from app.mcp.core.types import MCPToolResult
from app.services.pump_sources import prepare_history_inventory, observed_channels, freeze_history_window
from app.services.pump_history import state_history, observed_pump_history
from app.services.telemetry_service import _parse_pump_value, _sensor_values, thingsboard_device_id


@pytest.fixture
def scope():
    fid, did = uuid4(), uuid4()
    ctx = ToolExecutionContext(user_id=uuid4(), user_role='ADMIN', permissions={'device.view', 'telemetry.view'},
                               allowed_farm_ids={fid}, active_farm_id=fid, conversation_id=str(uuid4()), request_id=str(uuid4()))
    token = current_tool_context.set(ctx)
    device = NS(id=did, farm_id=fid, name='Trạm DATA', device_type='sensor_node',
                metadata_={'thingsboard_id': str(uuid4())})
    inv = FarmDeviceInventory([FarmInventoryRecord(fid, 'Vườn A')],
                             [DeviceInventoryRecord(did, fid, device.name, device.device_type,
                                                    thingsboard_device_id(device))])
    yield NS(ctx=ctx, fid=fid, did=did, device=device, farm=NS(id=fid, name='Vườn A'), inv=inv)
    current_tool_context.reset(token)


def mock_http(monkeypatch, handler):
    client_type = REAL_HTTP_CLIENT
    transport = httpx.MockTransport(handler)
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kw: client_type(transport=transport, **kw))
    monkeypatch.setattr('app.services.telemetry_service.get_tb_token', AsyncMock(return_value='fixture-only'))
    monkeypatch.setattr('app.services.pump_history.get_tb_token', AsyncMock(return_value='fixture-only'))


@pytest.mark.parametrize('value', [0, False, 'false', '0', '0.0', 'OFF', 'closed'])
def test_zero_false_are_observed_off_not_absence(value):
    assert _parse_pump_value(value) == 0
    assert _sensor_values({'pump_status': value})['pump'] == 0
    channel = observed_channels({'pump_status': [{'ts': 1, 'value': value}]})[0]
    assert channel['observed_keys'] == ['pump_status'] and 'pump' in channel['keys']


@pytest.mark.parametrize('value', [None, '', 'invalid', 'NaN', 'inf'])
def test_invalid_values_never_register_pump_or_become_off(value):
    assert _parse_pump_value(value) is None
    assert observed_channels({'pump': [{'ts': 1, 'value': value}]}) == []


def test_dashboard_skips_invalid_primary_alias_but_preserves_valid_off_alias():
    assert _sensor_values({'pump': 'invalid', 'pump_status': False})['pump'] == 0


@pytest.mark.asyncio
async def test_station_discovery_shares_dashboard_aliases_and_not_control_capability(scope, monkeypatch):
    requests = []
    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={'pump': [{'ts': 10, 'value': '0'}], 'pump_status': [{'ts': 10, 'value': None}]})
    mock_http(monkeypatch, handler)
    await prepare_history_inventory(scope.inv, scope.ctx)
    await prepare_history_inventory(scope.inv, scope.ctx)  # Per-request reuse, not another HTTP job.
    assert len(requests) == 1
    args, interaction, error = resolve_target('pump.get_history', {'days': 7}, scope.ctx, scope.inv, require_selection=True)
    assert not error and not interaction and args['device_id'] == str(scope.did)
    assert args['channel_id'] == 'pump' and args['end_ts']-args['start_ts'] == 7*86400000
    assert scope.inv.devices[0].device_type == 'sensor_node'
    _, _, error = resolve_target('device.control', {'action': 'on'}, scope.ctx, scope.inv)
    assert error and error.code=='CONTROL_MAPPING_MISSING' and 'mapping' in error
    assert scope.inv.devices[0].pump_channels == tuple(observed_channels({'pump': [{'ts': 10, 'value': '0'}]}))


@pytest.mark.asyncio
async def test_null_station_is_not_a_pump_and_service_errors_are_distinct(scope, monkeypatch):
    mock_http(monkeypatch, lambda r: httpx.Response(200, json={'pump': [{'ts': 10, 'value': None}]}))
    await prepare_history_inventory(scope.inv, scope.ctx)
    _, _, error = resolve_target('pump.get_history', {}, scope.ctx, scope.inv)
    assert 'mapping/capability' in error
    scope.ctx._pump_source_cache.clear()
    mock_http(monkeypatch, lambda r: httpx.Response(503))
    await prepare_history_inventory(scope.inv, scope.ctx)
    _, _, error = resolve_target('pump.get_history', {}, scope.ctx, scope.inv)
    assert 'Dịch vụ telemetry' in error and 'chưa có bơm' not in error


@pytest.mark.asyncio
@pytest.mark.parametrize('denied', ['farm', 'permission'])
async def test_discovery_never_reads_unauthorized_telemetry(scope, monkeypatch, denied):
    def handler(request): raise AssertionError('Unauthorized telemetry request')
    mock_http(monkeypatch, handler)
    if denied == 'farm': scope.ctx.allowed_farm_ids = set()
    else: scope.ctx.permissions = {'device.view'}
    await prepare_history_inventory(scope.inv, scope.ctx)
    assert not scope.inv.devices[0].pump_channels
    _, card, error = resolve_target('pump.get_history', {}, scope.ctx, scope.inv)
    assert error and not card


def test_independent_pump_and_multichannel_selection_preserve_frozen_window(scope):
    scope.inv.devices = [replace(scope.inv.devices[0], device_type='pump')]
    args, card, error = resolve_target('pump.get_history', {'days': 7}, scope.ctx, scope.inv, require_selection=True)
    assert not error and not card and args['channel_id'] == 'pump'
    channels = ({'id': 'a', 'label': 'Bơm Đông', 'keys': ['relay_a']},
                {'id': 'b', 'label': 'Bơm Tây', 'keys': ['relay_b']})
    scope.inv.devices = [replace(scope.inv.devices[0], device_type='sensor_node', pump_channels=channels)]
    args, card, error = resolve_target('pump.get_history', {'days': 7}, scope.ctx, scope.inv)
    assert not error and card['kind'] == 'selection' and card['field'] == 'channel_id'
    pending = get_pending_action(card['action_id'])
    assert pending.interaction['kind'] == 'selection'
    frozen = pending.arguments.copy()
    selected, card2, error = resolve_target('pump.get_history', {**frozen, 'channel_id': 'b'}, scope.ctx, scope.inv)
    assert not error and not card2 and selected['channel_id'] == 'b'
    assert (selected['start_ts'], selected['end_ts']) == (frozen['start_ts'], frozen['end_ts'])
    other = replace(scope.inv.devices[0], id=uuid4(), name='Trạm khác')
    scope.inv.devices.append(other)
    _, card3, error = resolve_target('pump.get_history', {}, scope.ctx, scope.inv)
    assert not error and card3['field'] == 'device_id' and len(card3['choices']) == 2
    assert all('Trạm' in c['label'] and 'Bơm Đông' in c['label'] for c in card3['choices'])


@pytest.mark.asyncio
async def test_selected_channel_queries_only_its_configured_keys_for_original_seven_days(scope, monkeypatch):
    channels = [{'id': 'a', 'label': 'Bơm Đông', 'keys': ['relay_a']},
                {'id': 'b', 'label': 'Bơm Tây', 'keys': ['relay_b']}]
    scope.device.metadata_['pump_channels'] = channels
    scope.inv.devices[0] = replace(scope.inv.devices[0], pump_channels=tuple(channels))
    args, card, error = resolve_target('pump.get_history', {'days': 7}, scope.ctx, scope.inv)
    frozen = get_pending_action(card['action_id']).arguments.copy()
    args, card, error = resolve_target('pump.get_history', {**frozen, 'channel_id': 'b'}, scope.ctx, scope.inv)
    assert not error and not card
    def handler(request):
        q = request.url.params
        assert q['keys'] == 'relay_b' and request.method == 'GET'
        points = [{'ts': args['start_ts']+100, 'value': 0}, {'ts': args['start_ts']+200, 'value': 1}]
        return httpx.Response(200, json={'relay_b': points if q.get('orderBy') == 'ASC' else []})
    mock_http(monkeypatch, handler)
    result = await observed_pump_history(scope.farm, scope.device, args)
    assert result['telemetry_keys'] == ['relay_b'] and result['total_records'] == 1
    assert result['start_ts'] == frozen['start_ts'] and result['end_ts'] == frozen['end_ts']
    assert result['days_queried'] == 7


@pytest.mark.parametrize('requested', ['<device_id>', 'invalid', 'foreign', 'unmapped'])
def test_invalid_or_foreign_explicit_target_never_falls_back(scope, requested):
    pump = replace(scope.inv.devices[0], device_type='pump')
    other = DeviceInventoryRecord(uuid4(), uuid4(), 'Ngoài farm', 'pump')
    unmapped = DeviceInventoryRecord(uuid4(), scope.fid, 'Không bơm')
    scope.inv.devices = [pump, other, unmapped]
    scope.ctx.selected_device_id = str(pump.id)
    did = str(other.id) if requested == 'foreign' else str(unmapped.id) if requested == 'unmapped' else requested
    args, card, error = resolve_target('pump.get_history', {'device_id': did}, scope.ctx, scope.inv)
    assert error and not card and args['device_id'] == did
    scope.ctx.allowed_farm_ids = set()
    _, _, error = resolve_target('pump.get_history', {'device_id': str(pump.id)}, scope.ctx, scope.inv)
    assert error


def test_history_sorts_deduplicates_aliases_repeats_and_never_infers_gaps():
    series = {'pump': [{'ts': 300, 'value': 1}, {'ts': 100, 'value': 0}, {'ts': 200, 'value': False},
                       {'ts': 300, 'value': True}, {'ts': 5000, 'value': 0}, {'ts': 5100, 'value': 1}],
              'pump_status': [{'ts': 300, 'value': 'on'}, {'ts': 100, 'value': 'off'}]}
    result = state_history(series, ['pump', 'pump_status'], 100, 6000, max_gap_ms=1000)
    assert [r['timestamp'] for r in result['history']] == [300, 5100]
    assert result['sample_count'] == 5 and result['initial_observation']['is_transition'] is False
    assert result['gaps'] == [{'from_ts': 300, 'to_ts': 5000, 'state_changed': True}]
    conflict = state_history({'pump': [{'ts': 100, 'value': 0}, {'ts': 200, 'value': 1}],
                              'pump_status': [{'ts': 100, 'value': 1}]}, ['pump', 'pump_status'], 100, 1000, max_gap_ms=1000)
    assert not conflict['history'] and 'CONFLICTING_ALIASES' in conflict['warnings']
    before = state_history({'pump': [{'ts': 90, 'value': 0}, {'ts': 110, 'value': 1}]}, ['pump'], 100, 200, max_gap_ms=1000)
    assert len(before['history']) == 1


@pytest.mark.asyncio
async def test_actual_http_pagination_without_aggregation_and_bounded_partial_history(scope, monkeypatch):
    settings = __import__('app.core.config', fromlist=['get_settings']).get_settings()
    monkeypatch.setattr(settings, 'pump_history_page_size', 2)
    monkeypatch.setattr(settings, 'pump_history_max_pages', 5)
    scope.device.metadata_['pump_channels'] = [{'id': 'pump', 'keys': ['pump']}]
    points = [{'ts': 100+i*100, 'value': i % 2} for i in range(5)]
    requests = []
    def handler(request):
        q = request.url.params
        requests.append(dict(q))
        assert request.method == 'GET' and '/rpc/' not in request.url.path
        if q.get('orderBy') == 'ASC':
            selected = [p for p in points if int(q['startTs']) <= p['ts'] <= int(q['endTs'])]
            assert q['agg'] == 'NONE' and q['orderBy'] == 'ASC'
            return httpx.Response(200, json={'pump': selected[:int(q['limit'])]})
        return httpx.Response(200, json={'pump': [] if 'endTs' in q else [points[-1]]})
    mock_http(monkeypatch, handler)
    result = await observed_pump_history(scope.farm, scope.device, {'start_ts': 100, 'end_ts': 600, 'channel_id': 'pump'})
    assert result['sample_count'] == 5 and len(result['history']) == 4
    assert result['pagination']['pages'] == 3 and not result['pagination']['truncated']
    assert result['provenance']['query_count'] == 5
    monkeypatch.setattr(settings, 'pump_history_max_pages', 1)
    result = await observed_pump_history(scope.farm, scope.device, {'start_ts': 100, 'end_ts': 600})
    assert result['pagination']['truncated'] and result['sample_count'] == 2
    assert 'chưa phải danh sách đầy đủ' in render_operation('pump.get_history', MCPToolResult.json_result(result))


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['current_only', 'empty', 'error', 'timeout'])
async def test_no_history_current_only_and_service_error_never_fake_success(scope, monkeypatch, mode):
    scope.device.metadata_['pump_channels'] = [{'id': 'pump', 'keys': ['pump']}]
    def handler(request):
        if mode == 'error': return httpx.Response(503)
        if mode == 'timeout': raise httpx.ReadTimeout('fixture', request=request)
        return httpx.Response(200, json={'pump': [{'ts': 50, 'value': False}] if mode == 'current_only' and 'endTs' not in request.url.params else []})
    mock_http(monkeypatch, handler)
    if mode in {'error', 'timeout'}:
        with pytest.raises(ValueError, match='TELEMETRY_TIMEOUT' if mode == 'timeout' else 'TELEMETRY_SERVICE_UNAVAILABLE'):
            await observed_pump_history(scope.farm, scope.device, {'start_ts': 100, 'end_ts': 200})
    else:
        result = await observed_pump_history(scope.farm, scope.device, {'start_ts': 100, 'end_ts': 200})
        assert result['status'] == ('CURRENT_ONLY_NO_HISTORY' if mode == 'current_only' else 'NO_HISTORY')
        assert result['history'] == [] and result['coverage']['retention_verified'] is False
        text = render_operation('pump.get_history', MCPToolResult.json_result(result))
        assert 'Không có mẫu' in text and 'Chưa xác minh retention' in text


@pytest.mark.asyncio
async def test_real_policy_accepts_station_for_reads_but_never_for_control_or_foreign(scope, monkeypatch):
    from app.mcp.core.operational_policy import load_target
    devices = [scope.farm, scope.device]
    class DB:
        async def execute(self, stmt):
            return NS(scalars=lambda: NS(first=lambda: devices.pop(0)))
    @asynccontextmanager
    async def session(): yield DB()
    monkeypatch.setattr('app.mcp.core.operational_policy.get_session_context', session)
    mock_http(monkeypatch, lambda r: httpx.Response(200, json={'pump': [{'ts': 1, 'value': 0}]}))
    farm, device = await load_target('pump.get_history', {'device_id': str(scope.did)}, scope.ctx)
    assert device.id == scope.did
    devices[:] = [scope.farm, scope.device]
    with pytest.raises(ValueError, match='CONTROL_MAPPING_MISSING'):
        await load_target('device.control', {'device_id': str(scope.did)}, scope.ctx)
    scope.device.farm_id = uuid4()
    devices[:] = [scope.farm, scope.device]
    with pytest.raises(ValueError, match='FORBIDDEN_SCOPE'):
        await load_target('pump.get_history', {'device_id': str(scope.did)}, scope.ctx)
    scope.ctx.permissions = {'device.view'}
    with pytest.raises(ValueError, match='FORBIDDEN_PERMISSION'):
        await load_target('pump.get_history', {'device_id': str(scope.did)}, scope.ctx)


@pytest.mark.asyncio
@pytest.mark.parametrize('device_type', ['sensor_node', 'pump'])
async def test_real_registry_handler_queries_telemetry_without_approval_or_rpc(scope, monkeypatch, device_type):
    from app.mcp.core.tool_registry import ToolRegistry
    from app.mcp.tools import database_tool
    from app.services.device_command_service import DeviceCommandService
    from app.core.action_confirmation import list_user_interactions
    registry = ToolRegistry()
    scope.device.device_type = device_type
    monkeypatch.setattr(database_tool, 'tool_registry', registry)
    database_tool.register_database_tools()
    monkeypatch.setenv('SKIP_DB_LOGGING', '1')
    rpc = AsyncMock(side_effect=AssertionError('No RPC permitted in history reads'))
    monkeypatch.setattr(DeviceCommandService, 'execute_pump_command', rpc)
    class DB:
        async def execute(self, stmt):
            entity = stmt.column_descriptions[0]['entity'].__name__
            value = scope.farm if entity == 'Farm' else scope.device if entity == 'Device' else None
            return NS(scalars=lambda: NS(first=lambda: value))
    @asynccontextmanager
    async def session(): yield DB()
    monkeypatch.setattr('app.mcp.core.operational_policy.get_session_context', session)
    monkeypatch.setattr('app.core.database.get_session_context', session)
    scope.device.metadata_['pump_channels'] = [{'id': 'pump', 'keys': ['pump']}]
    requests = []
    def handler(request):
        requests.append(request)
        assert request.method == 'GET'
        points = [{'ts': 100, 'value': False}, {'ts': 200, 'value': True}]
        return httpx.Response(200, json={'pump': points if request.url.params.get('orderBy') == 'ASC' else []})
    mock_http(monkeypatch, handler)
    result = await registry.execute('pump.get_history', {'farm_id': str(scope.fid), 'device_id': str(scope.did),
                                                        'start_ts': 100, 'end_ts': 300, 'channel_id': 'pump'})
    import json
    assert not result.isError
    data = json.loads(result.content[0].text if hasattr(result.content[0], 'text') else result.content[0]['text'])
    assert data['sample_count'] == 2 and data['history'][0]['action'] == 'on'
    assert not list_user_interactions(scope.ctx.user_id, scope.ctx.conversation_id)
    rpc.assert_not_awaited()
    read_count = len(requests)
    for invalid in ['', '<farm_id>', 'bad-id', '00000000-0000-0000-0000-000000000000']:
        blocked = await registry.execute('pump.get_history', {'farm_id': invalid, 'device_id': str(scope.did),
                                                            'start_ts': 100, 'end_ts': 300})
        assert blocked.isError
    assert len(requests) == read_count  # No implicit replacement with the active/only farm.


def test_history_window_is_frozen_and_invalid_never_replaced():
    frozen = freeze_history_window({'days': 7}, datetime(2026, 12, 7, tzinfo=timezone.utc))
    assert frozen['end_ts']-frozen['start_ts'] == 7*86400000
    assert freeze_history_window(frozen, datetime(2026, 12, 8, tzinfo=timezone.utc)) == frozen
    with pytest.raises(ValueError): freeze_history_window({'days': -1})
    with pytest.raises(ValueError): freeze_history_window({'start_ts': 100, 'end_ts': 90})
    with pytest.raises(ValueError): freeze_history_window({'start_ts': 0, 'end_ts': 0})
    with pytest.raises(ValueError): freeze_history_window({'days': None})
    with pytest.raises(ValueError): freeze_history_window({'hours': True})


@pytest.mark.asyncio
async def test_resume_trace_records_selected_device_channel_and_same_call_id(scope):
    import asyncio
    from app.agents.qwen_loop import execute_pending_call
    from app.core.turn_trace import emit, trace_sink
    captured = []
    charged = []
    def trace(phase, **fields): captured.append({'phase': phase, **fields})
    turn = NS(agent=NS(_stop_events={}), stop=asyncio.Event(), state=NS(remaining=5), _finalization_reserve=0,
              pending_tool_call_id='tc_fixture_1', cfg=lambda key, default: default, trace=trace,
              charge_elapsed=charged.append)
    pending = NS(qwen_turn=turn, session_id=scope.ctx.conversation_id, action_id='fixture',
                 tool_call_id='tc_fixture_1', tool_name='pump.get_history', arguments={'days': 7})
    actual = {'days': 7, 'device_id': str(scope.did), 'channel_id': 'pump', 'start_ts': 100, 'end_ts': 200}
    async def operation():
        emit('telemetry', tool='pump.get_history', query_count=3)
        return MCPToolResult.json_result({'history': []})
    previous = trace_sink.get()
    result = await execute_pending_call(pending, operation(), args=actual)
    assert not result.isError and trace_sink.get() is previous
    assert len(charged) == 1 and charged[0] >= 0
    assert captured[0]['tool_call_id'] == captured[1]['tool_call_id'] == 'tc_fixture_1'
    assert captured[1]['arguments'] == actual
    assert pending.arguments == {'days': 7}  # Approval/selection payload remains immutable.
