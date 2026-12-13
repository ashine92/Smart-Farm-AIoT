"""Offline safety checks; no agent, judge, network or RPC is called."""
from pathlib import Path

from app.agent_benchmark.dataset import checked_manifest, freeze_exploratory, read


def test_synthetic_manifest_is_read_only_and_f1_applicable():
    root=Path(__file__).resolve().parents[2]
    dataset=read(root/'data/agent_benchmark/v4-synthetic-readonly-20261213/scenarios65.json')
    profile=read(root/'reports/agent65-v4-synthetic-20261213/profile.json')
    manifest=freeze_exploratory(dataset,profile)
    assert len(manifest['cases'])==65
    assert manifest['reference_review_status']=='EXPLORATORY_SYNTHETIC_UNREVIEWED'
    assert all(c['reference_tool_calls'] and not c['requires_live_rpc'] for c in manifest['cases'])
    assert all(step['kind']=='query' for c in manifest['cases'] for step in c['steps'])
    assert all(call['name']!='device.control' for c in manifest['cases'] for call in c['reference_tool_calls'])
    assert all(c['runtime']['token_env']=='AGENT_BENCH_TOKEN' for c in manifest['cases'])
    for c in manifest['cases']:
        if c['group']=='irrigation' or c['case_id'] in {'AG56','AG57','AG58','AG59'}:
            assert any('1000 m²' in s['text'] and '2 m³/giờ' in s['text'] for s in c['steps'])
    assert manifest['synthetic_inputs']['provenance'].startswith('user_authorized_fixed_simulation')


def test_exploratory_freeze_rejects_control_tool():
    root=Path(__file__).resolve().parents[2]
    dataset=read(root/'data/agent_benchmark/v4-synthetic-readonly-20261213/scenarios65.json')
    profile=read(root/'reports/agent65-v4-synthetic-20261213/profile.json')
    dataset['cases'][0]['reference_tool_calls']=[{'name':'device.control','args':{}}]
    try:
        freeze_exploratory(dataset,profile)
    except ValueError as exc:
        assert 'forbids live control' in str(exc)
    else:
        raise AssertionError('Synthetic freeze accepted a control tool')
