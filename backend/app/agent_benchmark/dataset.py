"""Portable scenarios. References are frozen BEFORE contacting the agent."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

from app.rag_benchmark.dataset import digest, write_json

TOOLS = (
    'database.query_sensors', 'database.get_devices', 'database.get_alarms',
    'weather.get_current', 'weather.get_forecast', 'irrigation.analyze_need',
    'device.control', 'pump.get_history',
)
GROUPS = {'environment': 12, 'weather': 12, 'irrigation': 13, 'control': 13, 'multi_turn': 15}
DEFAULT_DATASET = Path(__file__).resolve().parents[2] / 'data/agent_benchmark/scenarios65.json'


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def render(value, bindings):
    if isinstance(value, dict):
        return {k: render(v, bindings) for k, v in value.items()}
    if isinstance(value, list):
        return [render(v, bindings) for v in value]
    if not isinstance(value, str):
        return value
    full = re.fullmatch(r'\{\{(\w+)\}\}', value)
    if full:
        return copy.deepcopy(bindings[full[1]])
    return re.sub(r'\{\{(\w+)\}\}', lambda m: str(bindings[m[1]]), value)


def validate(data):
    cases = data['cases']
    if len(cases) != 65 or {c['case_id'] for c in cases} != {f'AG{i:02}' for i in range(1, 66)}:
        raise ValueError('Expected exactly AG01..AG65')
    for group, count in GROUPS.items():
        if sum(c['group'] == group for c in cases) != count:
            raise ValueError(f'Wrong group count: {group}')
    for c in cases:
        if not c['reference_topics'] or not c['reference_goal'] or not c['precondition']:
            raise ValueError('Missing reference/precondition')
        if not c['steps'] or not any(s['kind'] == 'query' for s in c['steps']):
            raise ValueError('Every scenario needs at least one actual query')
        if c['group'] == 'multi_turn' and not 2 <= len(c['steps']) <= 5:
            raise ValueError('Multi-turn scenario must have 2..5 steps')
        for call in c['reference_tool_calls']:
            if call['name'] not in TOOLS or not isinstance(call['args'], dict):
                raise ValueError('Reference contains an out-of-scope tool')
        if any(s['kind'] not in ('query', 'interaction') for s in c['steps']):
            raise ValueError('Unknown step kind')
    return data


def freeze(dataset, profile):
    """Review is a human oracle attestation, never inferred from actual calls."""
    validate(dataset)
    if dataset.get('benchmark_version'):
        if (profile.get('reference_review_status')!='APPROVED_BY_INDEPENDENT_REVIEWER'
                or not profile.get('review_record') or not profile.get('reviewed_by')):
            raise ValueError('v2 draft requires an independent reviewer and review_record before freeze')
    if not profile.get('reviewed_by') or not profile.get('reviewed_at'):
        raise ValueError('Review target inventory, references and conditions before freeze')
    if profile.get('model') != 'qwen2.5:7b':
        raise ValueError('Target model must be qwen2.5:7b')
    if set(profile['cases']) != {c['case_id'] for c in dataset['cases']}:
        raise ValueError('Declare availability for all 65 cases')
    bound = []
    for original in dataset['cases']:
        config = profile['cases'][original['case_id']]
        if not isinstance(config.get('available'), bool):
            raise ValueError('Each case needs explicit real-world availability')
        if not config.get('condition_evidence'):
            raise ValueError('Each availability decision needs a real evidence note')
        if config['available']:
            source = {**original, **{k:v for k,v in config.items() if k in ('steps', 'reference_tool_calls')}}
            names = set(re.findall(r'\{\{(\w+)\}\}', json.dumps(source)))
            if any(profile['bindings'].get(k) is None for k in names):
                raise ValueError(f'{original["case_id"]}: fill real bindings before declaring available')
        case = render(original, profile['bindings'])
        for key in ('reference_tool_calls', 'reference_goal', 'reference_topics', 'steps'):
            if key in config:
                case[key] = render(config[key], profile['bindings'])
        case['runtime'] = render(config, profile['bindings'])
        if config['available'] and case['requires_live_rpc']:
            expected = config.get('rpc_expected')
            if not isinstance(expected, bool):
                raise ValueError('Available hardware cases require rpc_expected true/false')
            required = {'observed_state', 'rpc_receipt' if expected else 'rpc_absence'}
            kinds = {p.get('evidence_kind') for p in case['runtime'].get('outcome_probes', [])}
            if not required <= kinds:
                raise ValueError('Hardware outcome probes must verify RPC and observed state separately')
            if not any(ch.get('after_start') and 'max_age_seconds' in ch
                       for p in case['runtime']['outcome_probes'] if p.get('evidence_kind') == 'observed_state'
                       for ch in p.get('checks', [])):
                raise ValueError('Observed-state evidence must be fresh and after scenario start')
        # Hash supporting inventory/config files, not credentials.
        case['evidence_files'] = []
        for filename in config.get('evidence_files', []):
            p = Path(filename)
            case['evidence_files'].append({'path': str(p), 'sha256': digest(p.read_text(encoding='utf-8'))})
        bound.append(case)
    result = {'schema_version': 1, 'model': profile['model'], 'judge': 'gpt-5-mini',
              'dataset_sha256': digest(dataset), 'reviewed_by': profile['reviewed_by'],
              'reviewed_at': profile['reviewed_at'], 'api_base': profile['api_base'].rstrip('/'),
              'ollama_base': profile.get('ollama_base', 'http://127.0.0.1:11434'),
              'cases': bound}
    if dataset.get('benchmark_version'):
        result.update(benchmark_version=dataset['benchmark_version'],
            reference_review_status=profile['reference_review_status'],review_record=profile['review_record'],
            evidence_policy=dataset['evidence_policy'])
    validate(result)
    result['manifest_sha256'] = digest(result)
    return result


def freeze_exploratory(dataset, profile):
    """Freeze a clearly unreviewed synthetic, read-only evaluation.

    This is deliberately separate from the independent-review path above.
    It cannot authorize live RPC or produce an approved-v2 manifest.
    """
    validate(dataset)
    if dataset.get('reference_status') != 'EXPLORATORY_SYNTHETIC_UNREVIEWED':
        raise ValueError('Only a labelled synthetic exploratory dataset is accepted')
    if profile.get('model') != 'qwen2.5:7b' or not profile.get('user_authorization_record'):
        raise ValueError('Target model and explicit user authorization record required')
    if set(profile['cases']) != {c['case_id'] for c in dataset['cases']}:
        raise ValueError('Declare all 65 cases')
    bound=[]
    for original in dataset['cases']:
        cid=original['case_id']; config=profile['cases'][cid]
        if original['requires_live_rpc'] or any(c['name']=='device.control' for c in original['reference_tool_calls']):
            raise ValueError(f'{cid}: exploratory path forbids live control')
        if config.get('available') is not True:
            raise ValueError(f'{cid}: synthetic run requires an explicit available=True binding')
        names=set(re.findall(r'\{\{(\w+)\}\}',json.dumps(original)))
        if any(profile['bindings'].get(k) is None for k in names):
            raise ValueError(f'{cid}: missing binding')
        case=render(original,profile['bindings'])
        case['runtime']=render(config,profile['bindings'])
        bound.append(case)
    result={'schema_version':1,'model':'qwen2.5:7b','judge':'gpt-5-mini',
        'dataset_sha256':digest(dataset),'api_base':profile['api_base'].rstrip('/'),
        'ollama_base':profile['ollama_base'], 'cases':bound,
        'benchmark_version':dataset['benchmark_version'],
        'reference_review_status':'EXPLORATORY_SYNTHETIC_UNREVIEWED',
        'evaluation_scope':'exploratory_read_only_synthetic_inputs',
        'user_authorization_record':profile['user_authorization_record'],
        'evidence_policy':dataset['evidence_policy'],
        'synthetic_inputs':dataset['synthetic_inputs'],
        'comparison_policy':dataset['comparison_policy']}
    validate(result)
    result['manifest_sha256']=digest(result)
    return result


def checked_manifest(path):
    result = read(path)
    if result.get('manifest_sha256') != digest({k: v for k, v in result.items() if k != 'manifest_sha256'}):
        raise ValueError('Frozen manifest checksum mismatch')
    validate(result)
    if result.get('benchmark_version'):
        status=result.get('reference_review_status')
        approved=status=='APPROVED_BY_INDEPENDENT_REVIEWER' and bool(result.get('review_record'))
        exploratory=(status=='EXPLORATORY_SYNTHETIC_UNREVIEWED'
            and result.get('evaluation_scope')=='exploratory_read_only_synthetic_inputs'
            and bool(result.get('user_authorization_record'))
            and all(not c['requires_live_rpc'] and all(call['name']!='device.control' for call in c['reference_tool_calls']) for c in result['cases']))
        if not (approved or exploratory):
            raise ValueError('Benchmark reference approval or explicit read-only exploratory scope required')
    return result
