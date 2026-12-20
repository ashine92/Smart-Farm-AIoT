"""DS65 benchmark v2 (approved 2026-12-17) and scoring protocol v3.

Protocol tests are pure. RAGAS-dependent tests run only where ragas 0.4.3 is installed (evaluation venv).
"""
import asyncio
import hashlib
import importlib.metadata
import json
from pathlib import Path

import pytest

from app.agent_benchmark.ds65 import evaluate as ev


def _ragas_version():
    try:
        return importlib.metadata.version('ragas')
    except importlib.metadata.PackageNotFoundError:
        return None


RAGAS_043 = pytest.mark.skipif(_ragas_version() != '0.4.3', reason='RAGAS 0.4.3 only in the evaluation venv')

BACKEND = Path(__file__).resolve().parents[2]
V1 = BACKEND / 'data' / 'decision_support65.json'
V2 = BACKEND / 'data' / 'decision_support65_v2.json'
V1_SHA256 = '62ee219974272faa720fe809058c6575d90f1cb8e8e15f7d32f5c91828facc6b'
HCM = '11497658-c7a1-43a8-a1f2-a973af70537a'
OTHER = '3fbe590c-03d6-4063-bf9d-9a37295b6a29'
CTX = {'reference_time': '2026-12-15T08:00:00+07:00'}
REGISTRY = {
    'irrigation.analyze_need': {'properties': {'farm_id': {}, 'plot_id': {'default': 'MD2_ZONE_01'}, 'date': {},
                                               'include_forecast': {'default': True}, 'simulated_days': {'default': 7},
                                               'flow_rate_m3_h': {}, 'irrigated_area_m2': {}}},
    'weather.get_forecast': {'properties': {'farm_id': {}, 'days': {'default': 5}, 'granularity': {'default': 'daily'},
                                            'hours_ahead': {'default': 24}}},
    'pump.get_history': {'properties': {'farm_id': {}, 'device_id': {}, 'days': {'default': 7}, 'hours': {},
                                        'start_ts': {'x-backend-owned': True}, 'end_ts': {'x-backend-owned': True},
                                        'channel_id': {'x-backend-owned': True}}},
    'device.control': {'properties': {'farm_id': {}, 'device_id': {}, 'action': {}, 'channel_id': {},
                                      'control_binding_hash': {}, 'duration_minutes': {}}},
    'database.query_sensors': {'properties': {'farm_id': {}, 'hours': {'default': 24}, 'sensor_type': {}, 'device_id': {}}},
}


def call_msg(name, args):
    return {'role': 'assistant', 'content': '', 'tool_calls': [{'name': name, 'args': args}]}


def v3(actual, refs, run_date='2026-12-17'):
    msgs, out = ev.protocol_v3_inputs([{'role': 'user', 'content': 'q'}] + [call_msg(n, a) for n, a in actual],
                                      [{'name': n, 'args': a} for n, a in refs], REGISTRY, CTX, run_date)
    return [m['tool_calls'][0] for m in msgs if m.get('tool_calls')], out


# -- E1..E3 ----------------------------------------------------------------------------
def test_e1_reference_dates_follow_the_run_date_and_inputs_are_not_mutated():
    refs = [{'name': 'irrigation.analyze_need', 'args': {'farm_id': HCM, 'date': '2026-12-15'}}]
    _, out = ev.protocol_v3_inputs([], refs, REGISTRY, CTX, '2026-12-17')
    assert out[0]['args']['date'] == '2026-12-17'
    assert refs[0]['args']['date'] == '2026-12-15'
    _, same = ev.protocol_v3_inputs([], refs, REGISTRY, CTX, None)
    assert same[0]['args']['date'] == '2026-12-15'


def test_e2_backend_args_dropped_only_when_reference_does_not_state_them():
    actual, refs = v3([('pump.get_history', {'farm_id': HCM, 'device_id': 'DATA', 'days': 3, 'start_ts': 1, 'end_ts': 2,
                                             'channel_id': 'pump'})], [('pump.get_history', {'farm_id': HCM, 'device_id': 'DATA', 'days': 3})])
    assert actual[0]['args'] == refs[0]['args']
    # the reference states channel_id: the backend-filled value is compared, and a wrong one stays a mismatch
    actual, refs = v3([('device.control', {'farm_id': HCM, 'device_id': 'D', 'action': 'on', 'channel_id': 'valve',
                                           'control_binding_hash': 'h'})],
                      [('device.control', {'farm_id': HCM, 'device_id': 'D', 'action': 'on', 'channel_id': 'pump'})])
    assert actual[0]['args'] != refs[0]['args'] and 'control_binding_hash' not in actual[0]['args']


def test_e2_never_hides_a_wrong_farm_or_a_timed_command():
    actual, refs = v3([('device.control', {'farm_id': OTHER, 'device_id': 'D', 'action': 'on'})],
                      [('device.control', {'farm_id': HCM, 'device_id': 'D', 'action': 'on'})])
    assert actual[0]['args']['farm_id'] == OTHER != refs[0]['args']['farm_id']


def test_e3_defaults_granularity_and_numbers():
    actual, refs = v3([('irrigation.analyze_need', {'farm_id': HCM, 'plot_id': 'MD2_ZONE_01', 'date': '2026-12-17',
                                                    'include_forecast': True, 'simulated_days': 7, 'flow_rate_m3_h': 2,
                                                    'irrigated_area_m2': 1000.0})],
                      [('irrigation.analyze_need', {'farm_id': HCM, 'plot_id': 'MD2_ZONE_01', 'date': '2026-12-15',
                                                    'include_forecast': True, 'flow_rate_m3_h': 2.0, 'irrigated_area_m2': 1000})])
    assert actual[0]['args'] == refs[0]['args']
    actual, refs = v3([('weather.get_forecast', {'farm_id': HCM, 'days': 2, 'granularity': 'daily', 'hours_ahead': 24})],
                      [('weather.get_forecast', {'farm_id': HCM, 'days': 2, 'granularity': 'daily'})])
    assert actual[0]['args'] == refs[0]['args']
    actual, refs = v3([('weather.get_forecast', {'farm_id': HCM, 'days': 1, 'granularity': 'hourly', 'hours_ahead': 12})],
                      [('weather.get_forecast', {'farm_id': HCM, 'granularity': 'hourly', 'hours_ahead': 12})])
    assert actual[0]['args'] == refs[0]['args']


def test_e3_does_not_loosen_real_differences():
    for a, r in ((('weather.get_forecast', {'farm_id': HCM, 'days': 1}), ('weather.get_forecast', {'farm_id': HCM, 'days': 2})),
                 (('weather.get_forecast', {'farm_id': HCM, 'granularity': 'hourly', 'hours_ahead': 48}),
                  ('weather.get_forecast', {'farm_id': HCM, 'granularity': 'hourly', 'hours_ahead': 12})),
                 (('database.query_sensors', {'farm_id': HCM, 'hours': 24}),
                  ('database.query_sensors', {'farm_id': HCM, 'hours': 24, 'device_id': 'DATA'})),
                 (('irrigation.analyze_need', {'farm_id': HCM, 'date': '2026-12-18'}),
                  ('irrigation.analyze_need', {'farm_id': HCM, 'date': '2026-12-15'}))):
        actual, refs = v3([a], [r])
        assert actual[0]['args'] != refs[0]['args'], (a, r)


# -- E4 judge wiring -------------------------------------------------------------------
def test_e4_without_authorisation_nothing_is_constructed(monkeypatch):
    import sys
    import types
    stub = types.ModuleType('app.evaluation.ragas_adapter')
    stub.RagasScorer = lambda *a, **k: (_ for _ in ()).throw(AssertionError('constructed'))
    monkeypatch.setitem(sys.modules, 'app.evaluation.ragas_adapter', stub)
    out = asyncio.run(ev.judge_scores({'case_id': 'DS01'}, [], 'run', allow_paid_judge=False))
    assert {m: v['status'] for m, v in out.items()} == {'TA': 'BLOCKED', 'AGA': 'BLOCKED'}
    assert all(v['score'] is None for v in out.values())


@RAGAS_043
def test_e4_authorised_but_judge_disabled_is_blocked_not_zero(tmp_path):
    from types import SimpleNamespace
    from app.core.config import get_settings
    base = get_settings()
    settings = SimpleNamespace(**{k: getattr(base, k) for k in dir(base) if k.startswith(('ragas_', 'azure_', 'evaluation_'))})
    settings.ragas_judge_enabled = False
    settings.ragas_ledger_path = str(tmp_path / 'ledger.sqlite3')
    case = {'case_id': 'DS01', 'reference_goal': 'g', 'reference_topics': ['t']}
    msgs = [{'role': 'user', 'content': 'q'}, {'role': 'assistant', 'content': 'a'}]
    out = asyncio.run(ev.judge_scores(case, msgs, 'run', allow_paid_judge=True, settings=settings))
    assert {m: v['status'] for m, v in out.items()} == {'TA': 'BLOCKED', 'AGA': 'BLOCKED'}


# -- benchmark v2 ----------------------------------------------------------------------
def load(path):
    return {c['case_id']: c for c in json.loads(path.read_text(encoding='utf-8'))['cases']}


def test_v1_source_is_untouched():
    assert hashlib.sha256(V1.read_bytes()).hexdigest() == V1_SHA256


def test_v2_applies_the_approved_decisions():
    from app.agent_benchmark.ds65.dataset import structural_errors
    from app.core.permissions import ROLE_PERMISSIONS
    from app.models.enums import UserRole
    data = json.loads(V2.read_text(encoding='utf-8'))
    assert structural_errors(data) == []
    v1, v2 = load(V1), load(V2)
    for cid in ('DS08', 'DS24', 'DS48'):
        assert v2[cid]['context_fixture']['user_role'] == 'FARM_MANAGER'
    for cid in ('DS09', 'DS32', 'DS41'):
        ctx = v2[cid]['context_fixture']
        assert ctx['user_role'] == 'ADMIN' and set(ctx['permissions']) == set(ROLE_PERMISSIONS[UserRole.ADMIN])
        assert v2[cid]['interaction_pattern'] != 'multi_turn_permission_denied'
        assert not any('FORBIDDEN' in json.dumps(e['payload']) or 'UNAUTHORIZED' in json.dumps(e['payload'])
                       for e in v2[cid]['evidence_fixture'])
        for e in v2[cid]['evidence_fixture']:  # replacement evidence is copied, never invented
            if 'derived_from' in e:
                src_case, src_id = e['derived_from'].split('/')
                src = next(x for x in v1[src_case]['evidence_fixture'] if x['evidence_id'] == src_id)
                assert e['payload'] == src['payload']
    assert not any('duration_minutes' in c['args'] for case in v2.values() for c in case['reference_tool_calls']
                   if c['name'] == 'device.control')
    for cid in ('DS10', 'DS43'):
        assert [c['args']['days'] for c in v2[cid]['reference_tool_calls'] if c['name'] == 'weather.get_forecast'] == [1]
    for cid in ('DS12', 'DS19'):  # approved scope: evidence and claims (other text is listed as review_pending)
        assert 'SENSOR_1' not in json.dumps([v2[cid]['evidence_fixture'], v2[cid]['expected_claims']], ensure_ascii=False)
    import re
    old = re.compile(r'(?<![A-Z_])(IRRIGATION_NEEDED|POSTPONE_RAIN)(?![A-Z_])')
    for case in v2.values():  # approved scope: evidence and claims (other text is listed as review_pending)
        assert not old.search(json.dumps([case['evidence_fixture'], case['expected_claims']], ensure_ascii=False)), case['case_id']
    assert v2['DS30']['expected_claims'] == v1['DS30']['expected_claims']  # NO_IRRIGATION_NEEDED untouched
    untouched = set(v1) - {'DS08', 'DS24', 'DS48', 'DS09', 'DS32', 'DS41', 'DS10', 'DS43', 'DS12', 'DS19', 'DS40', 'DS42',
                           'DS44', 'DS52', 'DS65', 'DS27', 'DS28', 'DS29', 'DS31', 'DS35', 'DS36', 'DS38', 'DS53', 'DS54', 'DS62'}
    assert all(v1[c] == v2[c] for c in untouched)


# -- ceiling: a perfect runtime-conformant agent scores 1.0 on v2 under protocol v3 -----
def runtime_like(call, run_date):
    """What the runtime actually executes for a perfect model decision (defaults and backend fields filled)."""
    name, args = call['name'], dict(call['args'])
    if 'date' in args:
        args['date'] = run_date
    if name == 'irrigation.analyze_need':
        args.setdefault('simulated_days', 7)
        args.setdefault('include_forecast', True)
    if name == 'weather.get_forecast':
        if args.get('granularity', 'daily') == 'daily':
            args.setdefault('hours_ahead', 24)
        else:
            args.setdefault('days', 1)
    if name == 'pump.get_history':
        args.update(start_ts=1797220181857, end_ts=1797479381857, channel_id='pump')
    if name == 'device.control':
        args.setdefault('channel_id', 'pump')
        args['control_binding_hash'] = 'h' * 16
    return {'name': name, 'args': args}


@RAGAS_043
def test_v2_ceiling_is_reachable_under_protocol_v3():
    from app.agent_benchmark.ds65.__main__ import registry_snapshot
    registry = registry_snapshot()
    assert registry is not None
    run_date = '2026-12-17'
    low = {}
    for cid, case in load(V2).items():
        msgs = [{'role': 'user', 'content': case['turns'][0]['text']}]
        for c in case['reference_tool_calls']:
            msgs += [call_msg(**{'name': c['name'], 'args': runtime_like(c, run_date)['args']}), {'role': 'tool', 'content': '{}'}]
        msgs.append({'role': 'assistant', 'content': 'ok'})
        m3, r3 = ev.protocol_v3_inputs(msgs, case['reference_tool_calls'], registry, case['context_fixture'], run_date)
        scores = asyncio.run(ev.ragas_tool_scores(m3, r3))
        if scores['TCA']['score'] != 1.0 or scores['TCF1']['score'] != 1.0:
            low[cid] = (scores['TCA']['score'], scores['TCF1']['score'])
    assert low == {}


# --- per-run judge budget cap (ledger-level, tighten only) -------------------------------------------
_PRICING = {'verification': 'retail_ceiling_user_approved', 'model': 'gpt-5-mini', 'version': 'v', 'deployment': 'd',
            'type': 't', 'region': 'r', 'verified_at': 'x', 'source': 's', 'subscription': 'sub',
            'input_per_million': 0.25, 'output_per_million': 2.0}


def test_ledger_cap_blocks_reservation_beyond_run_budget(tmp_path):
    from app.core.evaluation_budget import BudgetBlocked, BudgetLedger
    ledger = BudgetLedger(tmp_path / 'b.sqlite3')
    assert ledger.set_cap('judge', 0.01) == 0.01
    rid = ledger.reserve('judge', 10_000, 3_000, _PRICING)  # 0.0085 USD
    ledger.reconcile(rid, {'prompt_tokens': 10_000, 'completion_tokens': 3_000}, _PRICING)
    with pytest.raises(BudgetBlocked, match='USD limit'):
        ledger.reserve('judge', 10_000, 3_000, _PRICING)
    usage = ledger.category_usage('judge')
    assert usage['ledger_cap_usd'] == 0.01 and usage['requests'] == 1


def test_ledger_cap_can_only_tighten(tmp_path):
    from app.core.evaluation_budget import BudgetBlocked, BudgetLedger
    ledger = BudgetLedger(tmp_path / 'b.sqlite3')
    with pytest.raises(BudgetBlocked):
        ledger.set_cap('judge', 7)  # above the code limit of 6 USD
    ledger.set_cap('judge', 2.95)
    with pytest.raises(BudgetBlocked):
        ledger.set_cap('judge', 3.5)
    assert ledger.set_cap('judge', 1) == 1
