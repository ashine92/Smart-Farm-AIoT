"""Scoring protocol v4, rule E5 (approved 2026-12-20): free-text lookup queries leave exact match."""
from app.agent_benchmark.ds65.evaluate import FREE_TEXT_QUERY_TOOLS, protocol_v3_inputs

CTX = {'reference_time': '2026-12-15T08:00:00+07:00'}
REGISTRY = {'knowledge.search': {'properties': {'query': {'type': 'string'}, 'limit': {'type': 'integer', 'default': 3}}},
            'table.query': {'properties': {'query': {'type': 'string'}, 'operation': {'type': 'string'}}},
            'database.query_sensors': {'properties': {'device_id': {'type': 'string'}, 'hours': {'type': 'integer', 'default': 24}}}}


def _call(name, **args):
    return {'role': 'assistant', 'content': '', 'tool_calls': [{'name': name, 'args': args}]}


def test_free_text_query_is_removed_on_both_sides_and_other_args_stay():
    refs = [{'name': 'knowledge.search', 'args': {'query': 'ngưỡng độ ẩm đất tối ưu cho dứa MD2', 'limit': 3}},
            {'name': 'table.query', 'args': {'query': 'NPK', 'operation': 'lookup'}}]
    messages = [_call('knowledge.search', query='Độ ẩm đất tối ưu cho dứa MD2 là bao nhiêu?', limit=3),
                _call('table.query', query='tỷ lệ NPK', operation='aggregate')]
    out, canon = protocol_v3_inputs(messages, refs, REGISTRY, CTX, None)
    assert canon == [{'name': 'knowledge.search', 'args': {}}, {'name': 'table.query', 'args': {'operation': 'lookup'}}]
    assert [c['args'] for m in out for c in m['tool_calls']] == [{}, {'operation': 'aggregate'}]  # still compared


def test_query_named_args_of_other_tools_are_untouched():
    assert 'database.query_sensors' not in FREE_TEXT_QUERY_TOOLS
    refs = [{'name': 'database.query_sensors', 'args': {'device_id': 'DATA', 'hours': 24}}]
    _, canon = protocol_v3_inputs([_call('database.query_sensors', device_id='DATA')], refs, REGISTRY, CTX, None)
    assert canon == [{'name': 'database.query_sensors', 'args': {'device_id': 'DATA'}}]


def test_protocol_v5_drops_table_target_column_but_keeps_operation():
    refs = [{'name': 'table.query', 'args': {'query': 'NPK', 'operation': 'lookup'}}]
    messages = [_call('table.query', query='liều NPK', operation='lookup', target_column='Liều lượng (kg/ha)')]
    out, canon = protocol_v3_inputs(messages, refs, REGISTRY, CTX, None)
    assert canon == [{'name': 'table.query', 'args': {'operation': 'lookup'}}]
    assert [c['args'] for m in out for c in m['tool_calls']] == [{'operation': 'lookup'}]


def _exec(tool, args, status, **extra):
    return {'phase': 'execution', 'tool': tool, 'arguments': args, 'status': status, **extra}


def test_protocol_v6_retry_is_split_out_and_checked_separately():
    from app.agent_benchmark.ds65.evaluate import split_retries
    args = {'farm_id': 'f', 'hours_ahead': 48}
    capture = {'turns': [{'user': 'q', 'response': 'a', 'trace': [
        _exec('weather.get_forecast', args, 'error'),
        _exec('weather.get_forecast', args, 'error', retry_attempt=1, retry_reason='transient_error:timeout'),
    ]}]}
    out, branch = split_retries(capture)
    assert [e['tool'] for e in out['turns'][0]['trace']] == ['weather.get_forecast']
    assert branch['status'] == 'PASS' and len(branch['retries']) == 1
    assert len(capture['turns'][0]['trace']) == 2  # input untouched


def test_protocol_v6_retry_without_failed_original_fails_the_branch():
    from app.agent_benchmark.ds65.evaluate import split_retries
    capture = {'turns': [{'user': 'q', 'response': 'a', 'trace': [
        _exec('weather.get_forecast', {'a': 1}, 'returned'),
        _exec('weather.get_forecast', {'a': 1}, 'returned', retry_attempt=2, retry_reason='other'),
    ]}]}
    _, branch = split_retries(capture)
    assert branch['status'] == 'FAIL' and len(branch['problems']) == 3


def test_protocol_v6_no_retry_is_not_applicable():
    from app.agent_benchmark.ds65.evaluate import split_retries
    _, branch = split_retries({'turns': [{'user': 'q', 'response': 'a', 'trace': [_exec('x', {}, 'returned')]}]})
    assert branch['status'] == 'N/A'
