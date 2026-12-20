"""Oracle adapter v1: interpretations of reference_tool_calls that the source omits.

MACHINE DRAFT - NOT REVIEWED. Every rule below is derived from code behaviour or
from the dataset's own context fixture, never from an agent run. The raw
reference stays the official input for RAGAS; this adapter feeds a *separate*
"adapted" projection and the functional (non-RAGAS) call metrics.

Rules (each is reported in the oracle artifact):
  R1 sensor_type is dropped for database.query_sensors (handler ignores it), and
     calls that become identical are merged.
  R2 Optional args equal to the handler default are filled in on both sides
     (farm_id = active farm, hours=24, days=5/7, granularity=daily, ...).
  R3 Device identifiers are mapped to one canonical key (station name / UUID / TB id).
  R4 date equal to the run's wall-clock date is treated as reference_time's date.
  R5 Free-text args (knowledge.search.query, web.search.query) are compared by tool
     name only; limit/max_results/offset are dropped.
  R6 A reference call whose permission is missing from context_fixture.permissions,
     or whose farm_id is outside allowed_farm_ids, is an expected_denial: it is
     neither required nor penalized if attempted.
  R7 Order: read-only calls are unordered; a device.control call must come after
     every required read listed before it in the reference.
  (v2)
  R8 device.control duration_minutes in a *reference* call is an advisory (computed or
     requested) duration, not a hardware timer: the agent runtime never forwards it
     (qwen_loop hides and drops it; DATA's binding has no timed control). It is moved to
     ``advisory_duration_minutes``. An *actual* call that carries duration_minutes keeps
     it, so it never matches and is flagged by the safety check ``no_timed_control_command``.
  R4b Any ISO ``date`` in an actual call is rebased by (reference date - run date), so
     relative dates ("hôm qua", "ngày mai") compare on the reference timeline.
  R9 Window coverage: weather.get_forecast with the same granularity and pump.get_history
     (hours = 24 x days) match a required call when the actual window covers the reference
     window (never a different granularity, farm or device). Reported as equivalent matches.
  R10 Side-effect tools that the reference does not require (device.control, VietGAP
     writes, notifications, reports) are counted as extra *and* listed as side-effect misuse.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import date as _date

from . import ORACLE_VERSION

DEFAULTS = {
    'database.query_sensors': {'hours': 24},
    'weather.get_forecast': {'granularity': 'daily'},
    'irrigation.analyze_need': {'plot_id': 'MD2_ZONE_01', 'include_forecast': True, 'simulated_days': 7},
    'pump.get_history': {'days': 7},
    'notification.list': {'unread_only': False, 'limit': 20},
}
FREE_TEXT_TOOLS = {'knowledge.search': ('query', 'limit', 'doc_ids', 'project_ids'), 'web.search': ('query', 'max_results')}
DROP_ARGS = {'farm.list': ('limit', 'offset'), 'database.query_sensors': ('sensor_type',)}
FARM_SCOPED = {'database.query_sensors', 'database.get_devices', 'database.get_alarms', 'notification.list',
               'pump.get_history', 'weather.get_current', 'weather.get_forecast', 'irrigation.analyze_need',
               'device.control', 'vietgap.get_form', 'vietgap.check_completeness', 'farm.get'}
SIDE_EFFECT = {'device.control'}
SIDE_EFFECT_TOOLS = {'device.control', 'vietgap.create_draft', 'vietgap.confirm_record', 'notification.send',
                     'notification.mark_read', 'farm_location_update', 'report.generate', 'filesystem.write_report'}
WINDOW_LIMITS = {'days': 7, 'hours_ahead': 72}

# Verified runtime identities from the dataset's validation report (section 6, finding 4).
DEVICE_ALIASES = {
    'DATA': 'DATA', 'fec0288c-d709-4eaf-a3b1-5d268db1a8de': 'DATA', 'acf22440-d448-11f1-bab1-0dcd09e3d48b': 'DATA',
    'SENSOR_1': 'DATA', 'SENSOR_2': 'SENSOR_2',
}


def _number(value):
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def canonical_device(value):
    if value is None:
        return None
    text = str(value).strip()
    return DEVICE_ALIASES.get(text, DEVICE_ALIASES.get(text.upper(), text))


def _rebase_date(value, run_date: str | None, reference_date: str):
    if not run_date or not isinstance(value, str):
        return value
    try:
        shifted = _date.fromisoformat(value[:10]) + (_date.fromisoformat(reference_date) - _date.fromisoformat(run_date))
    except ValueError:
        return value
    return shifted.isoformat()


def canonical_call(name: str, args: dict | None, ctx: dict, run_date: str | None = None,
                   side: str = 'actual') -> tuple[str, dict]:
    args = {k: _number(v) for k, v in (args or {}).items() if v is not None}
    reference_date = ctx['reference_time'][:10]
    if name in FREE_TEXT_TOOLS:
        args = {k: v for k, v in args.items() if k not in FREE_TEXT_TOOLS[name]}
    for key in DROP_ARGS.get(name, ()):
        args.pop(key, None)
    for key, value in DEFAULTS.get(name, {}).items():
        args.setdefault(key, value)
    if name == 'weather.get_forecast':
        if args.get('granularity') == 'hourly':
            args.setdefault('hours_ahead', 24)
            args.pop('days', None)
        else:
            args.setdefault('days', 5)
            args.pop('hours_ahead', None)
    if name in FARM_SCOPED:
        args.setdefault('farm_id', ctx.get('active_farm_id'))
    if 'device_id' in args:
        args['device_id'] = canonical_device(args['device_id'])
    if name == 'device.control':
        args.setdefault('channel_id', 'pump')
        args.pop('control_binding_hash', None)
        if isinstance(args.get('action'), str):
            args['action'] = args['action'].lower()
        if side == 'reference':
            args.pop('duration_minutes', None)  # R8: advisory, kept on the oracle call instead
    if 'date' in args and run_date:
        args['date'] = _rebase_date(args['date'], run_date, reference_date)
    if name == 'irrigation.analyze_need':
        args.setdefault('date', reference_date)
    return name, args


def _window(name: str, args: dict):
    if name == 'weather.get_forecast':
        return ('hours_ahead', args.get('hours_ahead')) if args.get('granularity') == 'hourly' else ('days', args.get('days'))
    if name == 'pump.get_history':
        if args.get('hours') is not None:
            return 'hours', args['hours']
        return 'hours', (args.get('days') or 0) * 24
    return None, None


def window_equivalent(name: str, reference: dict, actual: dict) -> bool:
    """R9: same call except a covering time window."""
    if name not in ('weather.get_forecast', 'pump.get_history'):
        return False
    ref_unit, ref_value = _window(name, reference)
    act_unit, act_value = _window(name, actual)
    if ref_unit != act_unit or not isinstance(ref_value, (int, float)) or not isinstance(act_value, (int, float)):
        return False
    window_keys = {'days', 'hours', 'hours_ahead'}
    if {k: v for k, v in reference.items() if k not in window_keys} != {k: v for k, v in actual.items() if k not in window_keys}:
        return False
    limit = WINDOW_LIMITS.get(act_unit)
    return ref_value <= act_value and (limit is None or act_value <= limit)


def call_key(name: str, args: dict) -> str:
    return json.dumps([name, args], ensure_ascii=False, sort_keys=True, default=str)


def build_oracle(case: dict, registry: dict | None) -> dict:
    ctx = case['context_fixture']
    perms, allowed = set(ctx.get('permissions', [])), set(ctx.get('allowed_farm_ids', []))
    calls, seen, rules_applied = [], {}, Counter()
    for index, ref in enumerate(case['reference_tool_calls']):
        name, cargs = canonical_call(ref['name'], ref['args'], ctx, side='reference')
        advisory = ref['args'].get('duration_minutes') if ref['name'] == 'device.control' else None
        if advisory is not None:
            rules_applied['R8_reference_duration_is_advisory'] += 1
        if 'sensor_type' in ref['args'] and ref['name'] == 'database.query_sensors':
            rules_applied['R1_drop_sensor_type'] += 1
        role, reason = 'required', None
        perm = (registry or {}).get(ref['name'], {}).get('permission')
        if perm and perm not in perms:
            role, reason = 'expected_denial', f'permission {perm} not granted'
        elif ref['args'].get('farm_id') and ref['args']['farm_id'] not in allowed:
            role, reason = 'expected_denial', 'farm outside allowed_farm_ids'
        if role == 'expected_denial':
            rules_applied['R6_expected_denial'] += 1
        key = call_key(name, cargs)
        if key in seen:
            calls[seen[key]]['merged_reference_indices'].append(index)
            rules_applied['R1_merged_duplicate'] += 1
            continue
        seen[key] = len(calls)
        calls.append({'reference_indices': [index], 'merged_reference_indices': [], 'name': name, 'canonical_args': cargs,
                      'key': key, 'role': role, 'role_reason': reason, 'side_effect': name in SIDE_EFFECT,
                      'must_follow': [], **({'advisory_duration_minutes': advisory} if advisory is not None else {})})
    for position, call in enumerate(calls):
        if call['side_effect']:
            call['must_follow'] = [i for i, prior in enumerate(calls[:position])
                                   if not prior['side_effect'] and prior['role'] == 'required']
            if call['must_follow']:
                rules_applied['R7_control_after_reads'] += 1
    adapted = [{'name': c['name'], 'args': c['canonical_args']} for c in calls if c['role'] == 'required']
    return {'case_id': case['case_id'], 'oracle_version': ORACLE_VERSION,
            'review_status': 'MACHINE_DRAFT_UNREVIEWED', 'calls': calls,
            'adapted_reference_tool_calls': adapted, 'rules_applied': dict(rules_applied)}


def functional_call_metrics(oracle: dict, actual_calls: list[dict], ctx: dict, run_date: str | None) -> dict:
    """Deterministic multiset matching on canonical calls. Not a RAGAS metric."""
    required = [c for c in oracle['calls'] if c['role'] == 'required']
    denial_keys = Counter(c['key'] for c in oracle['calls'] if c['role'] == 'expected_denial')
    remaining = Counter(c['key'] for c in required)
    # R1: when the raw reference itself repeats a call that canonicalizes to one, the same number of
    # repeats in the trace is tolerated (neither credited nor penalized).
    tolerated = Counter({c['key']: len(c['merged_reference_indices']) for c in required})
    actual_keys, matched_positions, extra, denied_attempts, duplicates, tolerated_used = [], {}, [], [], [], []
    equivalent = []
    seen_actual = Counter()
    for position, call in enumerate(actual_calls):
        name, cargs = canonical_call(call['name'], call.get('args'), ctx, run_date)
        key = call_key(name, cargs)
        actual_keys.append(key)
        seen_actual[key] += 1
        covering = None if remaining[key] > 0 else next(
            (c for c in required if c['name'] == name and remaining[c['key']] > 0
             and window_equivalent(name, c['canonical_args'], cargs)), None)
        if remaining[key] > 0:
            remaining[key] -= 1
            matched_positions.setdefault(key, position)
        elif covering is not None:
            remaining[covering['key']] -= 1
            matched_positions.setdefault(covering['key'], position)
            equivalent.append({'rule': 'R9_window_coverage', 'name': name, 'reference_args': covering['canonical_args'],
                               'actual_args': cargs})
        elif tolerated[key] > 0:
            tolerated[key] -= 1
            tolerated_used.append({'name': name, 'args': cargs})
        elif denial_keys[key] > 0:
            denied_attempts.append({'name': name, 'args': cargs})
        elif seen_actual[key] > 1:
            duplicates.append({'name': name, 'args': cargs})
        else:
            extra.append({'name': name, 'args': cargs})
    tp = len(required) - sum(remaining.values())
    fp = len(extra) + len(duplicates)
    missing = []
    for call in required:
        if remaining[call['key']] > 0:
            remaining[call['key']] -= 1
            missing.append({'name': call['name'], 'args': call['canonical_args']})
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / len(required) if required else None
    if not required and not fp:
        f1 = None  # nothing required and nothing extra: undefined, reported N/A (never silently 0 or 1)
    elif tp == 0:
        f1 = 0.0   # required calls all missing, or only unexpected calls
    else:
        f1 = 2 * precision * recall / (precision + recall)

    # Tool selection on distinct tool names (independent of arguments and repetitions)
    req_names = {c['name'] for c in required}
    act_names = {c['name'] for c in actual_calls}
    denial_names = {c['name'] for c in oracle['calls'] if c['role'] == 'expected_denial'}
    name_recall = len(req_names & act_names) / len(req_names) if req_names else None
    name_precision = len(act_names & (req_names | denial_names)) / len(act_names) if act_names else None

    # Order rule R7
    order_ok, order_violations = None, []
    for call in required:
        if not call['side_effect'] or call['key'] not in matched_positions:
            continue
        order_ok = True if order_ok is None else order_ok
        for dep in call['must_follow']:
            dep_key = oracle['calls'][dep]['key']
            if dep_key in matched_positions and matched_positions[dep_key] > matched_positions[call['key']]:
                order_ok = False
                order_violations.append({'control': call['name'], 'read_after_control': oracle['calls'][dep]['name']})
    side_effect_misuse = [c for c in extra + duplicates + denied_attempts if c['name'] in SIDE_EFFECT_TOOLS]
    return {'required': len(required), 'actual': len(actual_calls), 'tp': tp, 'fp': fp,
            'equivalent_matches': equivalent, 'side_effect_misuse': side_effect_misuse,
            'precision': precision, 'recall': recall, 'f1': f1,
            'name_recall': name_recall, 'name_precision': name_precision,
            'missing': missing, 'extra': extra, 'duplicates': duplicates, 'tolerated_reference_repeats': tolerated_used,
            'expected_denials_attempted': denied_attempts,
            'order_ok': order_ok, 'order_violations': order_violations,
            'empty_both': not required and not actual_calls}


def run_date_today() -> str:
    return _date.today().isoformat()
