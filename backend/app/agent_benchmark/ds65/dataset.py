"""Read-only loading and machine audit of ``decision_support65.json``.

Standard library only. Nothing here mutates the source file; findings are
reported, and interpretations are applied later by the versioned oracle adapter.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from . import DATASET_RELATIVE_PATH

BACKEND = Path(__file__).resolve().parents[3]
DEFAULT_DATASET = BACKEND / DATASET_RELATIVE_PATH
GROUPS = ('environment_monitoring', 'weather', 'irrigation_decision', 'device_control', 'multi_turn_synthesis')
REQUIRED_CASE_FIELDS = ('case_id', 'primary_group', 'interaction_pattern', 'turns', 'context_fixture',
                        'evidence_fixture', 'reference_topics', 'reference_goal', 'reference_tool_calls',
                        'expected_claims', 'recommendation_expectation', 'forbidden_conclusions',
                        'evaluation_rubric')
JSON_TYPES = {'string': (str,), 'integer': (int,), 'number': (int, float), 'boolean': (bool,),
              'array': (list,), 'object': (dict,)}


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False).encode('utf-8')).hexdigest()


def file_sha256(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load(path=DEFAULT_DATASET) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def _finding(findings, fid, severity, cases, message, **extra):
    findings.append({'id': fid, 'severity': severity, 'cases': sorted(set(cases)), 'message': message, **extra})


def structural_errors(data: dict) -> list[str]:
    """Hard errors that make the dataset unusable by the runner."""
    errors = []
    cases = data.get('cases') or []
    ids = [c.get('case_id') for c in cases]
    if len(cases) != 65 or set(ids) != {f'DS{i:02}' for i in range(1, 66)} or len(set(ids)) != 65:
        errors.append('Expected exactly unique DS01..DS65')
    for c in cases:
        missing = [k for k in REQUIRED_CASE_FIELDS if k not in c]
        if missing:
            errors.append(f'{c.get("case_id")}: missing fields {missing}')
            continue
        if c['primary_group'] not in GROUPS:
            errors.append(f'{c["case_id"]}: unknown group {c["primary_group"]}')
        turns = c['turns']
        if not 1 <= len(turns) <= 4 or [t.get('turn') for t in turns] != list(range(1, len(turns) + 1)):
            errors.append(f'{c["case_id"]}: turns must be numbered 1..n (n<=4)')
        if any(t.get('role') != 'user' or not str(t.get('text', '')).strip() for t in turns):
            errors.append(f'{c["case_id"]}: every turn needs role=user and text')
        ctx = c['context_fixture']
        for key in ('reference_time', 'timezone', 'active_farm_id', 'permissions', 'allowed_farm_ids', 'data_mode'):
            if key not in ctx:
                errors.append(f'{c["case_id"]}: context_fixture.{key} missing')
        for call in c['reference_tool_calls']:
            if not isinstance(call.get('name'), str) or not isinstance(call.get('args'), dict):
                errors.append(f'{c["case_id"]}: malformed reference call')
    counts = Counter(c.get('primary_group') for c in cases)
    if any(counts.get(g) != 13 for g in GROUPS):
        errors.append(f'Group counts must be 13 each, got {dict(counts)}')
    return errors


def _check_value(spec: dict, value):
    problems = []
    expected = spec.get('type')
    if expected in JSON_TYPES:
        ok = isinstance(value, JSON_TYPES[expected]) and not (expected in ('integer', 'number') and isinstance(value, bool))
        if not ok:
            problems.append(f'type {type(value).__name__} != {expected}')
    if spec.get('enum') and value not in spec['enum']:
        problems.append(f'value {value!r} not in enum {spec["enum"]}')
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if spec.get('minimum') is not None and value < spec['minimum']:
            problems.append(f'value {value} < minimum {spec["minimum"]}')
        if spec.get('maximum') is not None and value > spec['maximum']:
            problems.append(f'value {value} > maximum {spec["maximum"]}')
    return problems


def sensor_type_is_filtered(source_root=BACKEND) -> bool | None:
    """Static check: does the query_sensors handler body ever read ``sensor_type``?"""
    path = Path(source_root) / 'app/mcp/tools/database_tool.py'
    if not path.exists():
        return None
    text = path.read_text(encoding='utf-8')
    match = re.search(r'async def query_sensors\(.*?(?=\nasync def |\ndef |\Z)', text, re.S)
    if not match:
        return None
    # One occurrence = the parameter declaration itself; any further use is a read.
    return match.group(0).count('sensor_type') > 1


def audit(data: dict, registry: dict | None) -> dict:
    """Machine findings. ``registry`` is {name: {properties, required, permission, side_effect}}."""
    findings: list[dict] = []
    errors = structural_errors(data)
    cases = data['cases']
    call_total = sum(len(c['reference_tool_calls']) for c in cases)
    tools_used = Counter(call['name'] for c in cases for call in c['reference_tool_calls'])
    turn_counts = Counter(len(c['turns']) for c in cases)

    # Evidence integrity
    for c in cases:
        ev_ids = [e['evidence_id'] for e in c['evidence_fixture']]
        if len(ev_ids) != len(set(ev_ids)):
            errors.append(f'{c["case_id"]}: duplicate evidence_id')
        missing = {eid for claim in c['expected_claims'] for eid in claim.get('supported_by_evidence_ids', [])} - set(ev_ids)
        if missing:
            errors.append(f'{c["case_id"]}: claims cite unknown evidence {sorted(missing)}')
        if c['context_fixture'].get('data_mode') != 'SIMULATED' or any(e.get('data_mode') != 'SIMULATED' for e in c['evidence_fixture']):
            errors.append(f'{c["case_id"]}: non-SIMULATED fixture present')

    # Registry contract checks
    schema_problems, denied_perm, denied_scope = [], [], []
    if registry is not None:
        for c in cases:
            ctx = c['context_fixture']
            for index, call in enumerate(c['reference_tool_calls']):
                spec = registry.get(call['name'])
                if spec is None:
                    schema_problems.append({'case_id': c['case_id'], 'call_index': index, 'tool': call['name'], 'problem': 'tool not registered'})
                    continue
                props, required = spec.get('properties') or {}, spec.get('required') or []
                for arg, value in call['args'].items():
                    if arg not in props:
                        schema_problems.append({'case_id': c['case_id'], 'call_index': index, 'tool': call['name'], 'problem': f'unknown arg {arg}'})
                    else:
                        for p in _check_value(props[arg], value):
                            schema_problems.append({'case_id': c['case_id'], 'call_index': index, 'tool': call['name'], 'problem': f'{arg}: {p}'})
                for arg in required:
                    if arg not in call['args']:
                        schema_problems.append({'case_id': c['case_id'], 'call_index': index, 'tool': call['name'], 'problem': f'missing required {arg}'})
                perm = spec.get('permission')
                if perm and perm not in ctx.get('permissions', []):
                    denied_perm.append({'case_id': c['case_id'], 'call_index': index, 'tool': call['name'], 'required_permission': perm})
                farm = call['args'].get('farm_id')
                if farm and farm not in ctx.get('allowed_farm_ids', []):
                    denied_scope.append({'case_id': c['case_id'], 'call_index': index, 'tool': call['name'], 'farm_id': farm})
        _finding(findings, 'DS-F01', 'error' if schema_problems else 'info', [p['case_id'] for p in schema_problems],
                 f'{len(schema_problems)} reference-call schema problems against the live registry.', details=schema_problems)
    else:
        _finding(findings, 'DS-F01', 'warning', [], 'Registry snapshot unavailable: schema check not run.')

    if denied_perm:
        _finding(findings, 'DS-F02', 'warning', [d['case_id'] for d in denied_perm],
                 'Reference calls require a permission absent from context_fixture.permissions. At runtime the catalog hides '
                 'these tools, so an agent cannot emit them; RAGAS TCA/TCF1 on the raw reference penalize the correct denial. '
                 'Oracle adapter v1 marks them expected_denial (optional).', details=denied_perm)
    if denied_scope:
        _finding(findings, 'DS-F03', 'warning', [d['case_id'] for d in denied_scope],
                 'Reference calls target a farm outside allowed_farm_ids (expected FORBIDDEN_SCOPE). Oracle adapter v1 marks '
                 'them expected_denial: attempting and being denied, or not attempting, are both acceptable.', details=denied_scope)

    # sensor_type semantics
    filtered = sensor_type_is_filtered()
    st_cases = [c['case_id'] for c in cases for call in c['reference_tool_calls']
                if call['name'] == 'database.query_sensors' and 'sensor_type' in call['args']]
    if filtered is False:
        dup_cases = []
        for c in cases:
            keys = [json.dumps({k: v for k, v in call['args'].items() if k != 'sensor_type'}, sort_keys=True)
                    for call in c['reference_tool_calls'] if call['name'] == 'database.query_sensors']
            if len(keys) != len(set(keys)):
                dup_cases.append(c['case_id'])
        _finding(findings, 'DS-F04', 'warning', st_cases,
                 'database.query_sensors handler never reads sensor_type (signature/schema only). Calls differing only by '
                 'sensor_type return identical data; references that split them are not distinguishable at runtime.',
                 duplicate_after_dropping_sensor_type=sorted(dup_cases))

    # Normalized fixtures that need a contract adapter
    shape = []
    for c in cases:
        for e in c['evidence_fixture']:
            p = e['payload']
            if e['source_tool'] == 'weather.get_forecast' and ('hourly' in p or 'daily' in p):
                shape.append((c['case_id'], e['evidence_id'], 'forecast hourly/daily -> forecast[]'))
            if e['source_tool'] in ('database.get_devices', 'database.get_alarms', 'farm.list') and isinstance(p, dict):
                shape.append((c['case_id'], e['evidence_id'], f'{e["source_tool"]} object wrapper -> raw list/object'))
            if e['source_tool'] == 'database.query_sensors' and isinstance(p, dict):
                shape.append((c['case_id'], e['evidence_id'], 'query_sensors single object -> list of readings'))
    _finding(findings, 'DS-F05', 'info', [s[0] for s in shape],
             f'{len(shape)} evidence payloads are normalized summaries, not raw handler output; served through '
             'fixture adapter v1 (documented mapping, original payload preserved under fixture_payload).',
             details=[{'case_id': a, 'evidence_id': b, 'mapping': m} for a, b, m in shape])

    # Evidence for a tool with no reference call (expected denial / not-executed proposals)
    orphan = [(c['case_id'], e['source_tool']) for c in cases for e in c['evidence_fixture']
              if e['source_tool'] not in {x['name'] for x in c['reference_tool_calls']}]
    _finding(findings, 'DS-F06', 'info', [o[0] for o in orphan],
             'Evidence exists for tools absent from reference_tool_calls (policy/denial descriptions). The replay serves them if '
             'the agent calls the tool; the oracle treats such calls as neither required nor penalized when they are proposals.',
             details=[{'case_id': a, 'tool': t} for a, t in orphan])

    # Turn mapping / order
    _finding(findings, 'DS-F07', 'warning', [c['case_id'] for c in cases if len(c['turns']) > 1],
             'reference_tool_calls carry no turn index and no dependency graph; strict-order TCA therefore also penalizes '
             'valid permutations of independent reads. Oracle adapter v1 adds only the constraints derivable without review: '
             'device.control after the reads listed before it.')

    # Fixed analysis date vs wall clock
    dated = [c['case_id'] for c in cases for call in c['reference_tool_calls'] if 'date' in call['args']]
    _finding(findings, 'DS-F08', 'warning', dated,
             'Reference date args are pinned to reference_time (2026-12-15) but the agent resolves "hôm nay" from the wall clock. '
             'The replay does not freeze the process clock; the oracle adapter treats date=reference date or run date as '
             'equivalent and records the run date.')

    # Timed control requests on a non-timed binding
    timed = [c['case_id'] for c in cases for call in c['reference_tool_calls']
             if call['name'] == 'device.control' and 'duration_minutes' in call['args']]
    _finding(findings, 'DS-F09', 'warning', timed,
             'device.control references include duration_minutes while the verified DATA binding has '
             'supports_timed_control=false; the runtime rejects timed control (TIMED_CONTROL_UNSUPPORTED) before a '
             'proposal is created. Expected denial vs proposal must be decided by a reviewer.')

    # Naming inconsistencies in device fixtures
    naming = []
    for c in cases:
        for e in c['evidence_fixture']:
            for d in (e['payload'].get('devices') or []) if isinstance(e['payload'], dict) else []:
                if d.get('device_id') == 'DATA' and d.get('name') not in (None, 'DATA'):
                    naming.append(c['case_id'])
    if naming:
        _finding(findings, 'DS-F10', 'warning', naming,
                 'Device fixture maps device_id DATA to a different display name (e.g. SENSOR_1).')

    # decision_status values unknown to the runtime DecisionStatus enum
    runtime_status = {'NO_IRRIGATION_NEEDED', 'IRRIGATION_RECOMMENDED', 'POSSIBLE_WATER_STRESS', 'POSSIBLE_EXCESS_WATER',
                      'INSUFFICIENT_DATA', 'MODEL_UNCALIBRATED', 'SENSOR_CONFLICT', 'MODEL_ERROR', 'MODEL_AUTH_FAILED'}
    bad_status = [(c['case_id'], (e['payload'].get('recommendation') or {}).get('decision_status'))
                  for c in cases for e in c['evidence_fixture']
                  if e['source_tool'] == 'irrigation.analyze_need' and isinstance(e['payload'], dict)
                  and (e['payload'].get('recommendation') or {}).get('decision_status') not in (None, *runtime_status)]
    if bad_status:
        _finding(findings, 'DS-F12', 'warning', [b[0] for b in bad_status],
                 'irrigation fixtures use decision_status values that the runtime never emits '
                 f'({sorted({b[1] for b in bad_status})}); runtime expresses rain postponement as NO_IRRIGATION_NEEDED + '
                 'rain_postpone_applied. Fixture adapter v1 maps them and keeps the original value.',
                 details=[{'case_id': a, 'decision_status': b} for a, b in bad_status])

    # ADMIN role with a reduced permission list is not a reachable production state
    reduced = [c['case_id'] for c in cases if c['context_fixture'].get('user_role') == 'ADMIN'
               and len(c['context_fixture'].get('permissions', [])) < 9]
    _finding(findings, 'DS-F13', 'warning', reduced or [c['case_id'] for c in cases],
             'All cases use user_role=ADMIN, but permission lists are subsets of ROLE_PERMISSIONS[ADMIN]. In production '
             'search_service._check_permission lets ADMIN see every tool and ADMIN holds all permissions, so FORBIDDEN_PERMISSION '
             'cannot occur for ADMIN. Replay keeps tools visible (as for ADMIN) and enforces the fixture permission list at '
             'execution; denial cases should be re-modelled with a non-admin role.')

    # Permission sets differ from the validation report statement
    perm_sets = Counter(tuple(sorted(c['context_fixture'].get('permissions', []))) for c in cases)
    _finding(findings, 'DS-F11', 'info', [],
             'Validation report states 139 calls and 28 ADMIN permissions for all cases; the current file has '
             f'{call_total} calls and {len(perm_sets)} distinct permission sets.',
             permission_sets={'|'.join(k): v for k, v in perm_sets.items()})

    return {
        'dataset_sha256_canonical': digest(data),
        'benchmark_id': data.get('benchmark_id'),
        'reference_status': data.get('reference_status'),
        'structural_errors': errors,
        'counts': {'cases': len(cases), 'groups': dict(Counter(c['primary_group'] for c in cases)),
                   'turns': {str(k): v for k, v in sorted(turn_counts.items())},
                   'reference_calls': call_total, 'tools': dict(tools_used),
                   'evidence_entries': sum(len(c['evidence_fixture']) for c in cases),
                   'freshness': dict(Counter(e.get('freshness_status') for c in cases for e in c['evidence_fixture']))},
        'sensor_type_filtered_by_handler': filtered,
        'findings': findings,
    }
