"""Offline checks for the proposed four-metric dataset, not reference approval."""
import json
from pathlib import Path

from app.agent_benchmark.dataset import validate
from app.agent_benchmark.four_metric_dataset import REPLACEMENTS, draft


def test_four_metric_draft_has_positive_support_and_preserves_source(tmp_path):
    root = Path(__file__).resolve().parents[2]
    source = root / 'data/agent_benchmark/v2-draft-20261213/scenarios65.draft.json'
    before = source.read_bytes()
    target = tmp_path / 'new.json'
    data = draft(source, target)
    assert source.read_bytes() == before
    assert len(validate(data)['cases']) == 65
    assert {c['case_id'] for c in data['cases']} == {f'AG{i:02}' for i in range(1, 66)}
    assert all(c['reference_tool_calls'] for c in data['cases'])
    assert {m['case_id'] for m in data['replacement_mapping']} == set(REPLACEMENTS)
    assert all(m['approval_status'] == 'PENDING' and m['comparison'] == 'NOT_DIRECTLY_COMPARABLE'
               for m in data['replacement_mapping'])
    old = {c['case_id']: c for c in json.loads(before)['cases']}
    new = {c['case_id']: c for c in data['cases']}
    assert all(new[cid] == old[cid] for cid in old if cid not in REPLACEMENTS)
    assert all(not new[cid]['requires_live_rpc'] for cid in REPLACEMENTS)
