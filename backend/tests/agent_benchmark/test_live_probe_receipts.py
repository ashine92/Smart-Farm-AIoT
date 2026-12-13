import json
import httpx
from app.agent_benchmark.runner import probe, probes_pass


def test_encoded_receipt_is_bound_to_session_target_and_freshness():
    payload = {'items': [{'conversation_id': 'new-session', 'started_at': 2000,
        'input_data': {'device_id': 'expected-device'},
        'output_data': {'result': json.dumps({'transport_response': {'status': 'transport_accepted'}})}}]}
    checks = [
        {'pointer': '/items/0/conversation_id', 'equals_current_session': True},
        {'pointer': '/items/0/input_data/device_id', 'equals': 'expected-device'},
        {'pointer': '/items/0/output_data/result', 'decoded_pointer': '/transport_response/status', 'equals': 'transport_accepted'},
    ]
    spec = [{'path': '/mcp/executions', 'evidence_kind': 'rpc_receipt', 'checks': checks}]
    with httpx.Client(base_url='http://test/', transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload))) as client:
        assert probes_pass(probe(client, spec, 1000, 'new-session'))
        assert not probes_pass(probe(client, spec, 1000, 'other-session'))
        assert not probes_pass(probe(client, spec, 1000))
        payload['items'][0]['input_data']['device_id'] = 'wrong-device'
        assert not probes_pass(probe(client, spec, 1000, 'new-session'))
        payload['items'][0]['input_data']['device_id'] = 'expected-device'
        payload['items'][0]['output_data']['result'] = 'not JSON'
        assert not probes_pass(probe(client, spec, 1000, 'new-session'))


def test_existing_probe_semantics_and_old_timestamps_remain_strict():
    payload = {'state': False, 'at': 1}
    spec = [{'path': '/state', 'checks': [{'pointer': '/state', 'equals': False},
        {'pointer': '/at', 'max_age_seconds': 30, 'after_start': True}]}]
    with httpx.Client(base_url='http://test/', transport=httpx.MockTransport(lambda r: httpx.Response(200, json=payload))) as client:
        assert not probes_pass(probe(client, spec, 2))
        payload['state'] = 0
        assert not probe(client, spec, 2)[0]['checks'][0]['passed']
