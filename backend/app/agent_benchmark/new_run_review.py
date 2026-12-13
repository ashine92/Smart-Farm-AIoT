"""Create a non-executable review packet for a fresh agent65 run.

This module never approves references, reads credentials, captures, or scores.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .dataset import read, validate, write_json


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root: Path, dataset_path: Path, *, source_root: Path) -> Path:
    dataset = validate(read(dataset_path))
    if root.exists():
        raise FileExistsError(f"Refuse to overwrite run packet: {root}")
    root.mkdir(parents=True)
    now = datetime.now(timezone.utc).isoformat()
    ids = [case['case_id'] for case in dataset['cases']]
    rows = []
    for case in dataset['cases']:
        cid = case['case_id']
        calls = case['reference_tool_calls']
        live = bool(case['requires_live_rpc'])
        rows.append({
            'case_id': cid, 'group': case['group'], 'title': case['title'],
            'reference_source': str(dataset_path), 'reference_source_sha256': sha(dataset_path),
            'reference_status': 'DRAFT_REQUIRES_INDEPENDENT_REVIEW',
            'query_steps_draft': case['steps'],
            'precondition_draft': case['precondition'],
            'reference_topics_draft': case['reference_topics'],
            'reference_goal_draft': case['reference_goal'],
            'required_role_and_permissions': None,
            'verified_resource_scope': None,
            'verified_preconditions': None,
            'expected_tools_draft': calls,
            'required_order_and_equivalences': None,
            'optional_and_conditional_tools': None,
            'expected_answer_facts': None,
            'ground_truth_sources': [], 'evidence_requirements': [],
            'physical_outcome_criteria': None if not live else 'REVIEW_REQUIRED',
            'reviewer': None, 'approved_at': None, 'approval_provenance': None,
            'approved_reference_sha256': None,
            'capture_status': 'NOT_RUN',
            'metric_readiness': {name: 'BLOCKED_REFERENCE' for name in ('TA','TCA','TCF1','AGA')},
            'blockers': ['Independent reference approval is missing',
                         'Real profile bindings/preconditions need verification',
                         *(['Timed auto-stop capability not verified for the known DATA pump'] if cid == 'AG38' else []),
                         *(['Input form sequence and one final execution require reviewer decision'] if cid in {'AG56','AG57','AG58'} else []),
                         *(['History target/channel and dynamic time window require reviewer decision'] if cid in {'AG37','AG61'} else []),
                         *(['Per-case operator approval and physical evidence required'] if live else [])],
        })
    code = [
        source_root/'app/agent_benchmark/dataset.py',
        source_root/'app/agent_benchmark/runner.py',
        source_root/'app/agent_benchmark/scoring.py',
        source_root/'app/agent_benchmark/version2.py',
        source_root/'app/agent_benchmark/four_metric_dataset.py',
        source_root/'app/evaluation/ragas_adapter.py',
        source_root/'app/mcp/core/tool_registry.py',
    ]
    manifest = {
        'run_id': root.name, 'created_at': now,
        'phase': 'PREFLIGHT_AND_REFERENCE_REVIEW',
        'executable_frozen_manifest': False,
        'case_ids': ids, 'case_count': len(ids),
        'replacement_policy': {'AG38':'original remains in denominator',
                               'AG38R':'separate draft, no substitution without reviewer approval'},
        'dataset_draft_sha256': sha(dataset_path),
        'source_sha256': {str(p.relative_to(source_root)): sha(p) for p in code},
        'deployment_fingerprint': None,
        'attempt_selection_policy': 'First accepted new capture per case; retain all attempts; never select by score',
        'approval_gate': 'All 65 references must have independent review before official capture',
    }
    write_json(root/'manifest.json', manifest)
    write_json(root/'references-draft-review.json', {'status':'DRAFT', 'cases':rows})
    write_json(root/'capture-inventory.json', {'cases':[{'case_id':cid,'status':'NOT_RUN','capture_id':None} for cid in ids]})
    write_json(root/'acceptance-gates.json', {'cases':[{'case_id':cid,'status':'BLOCKED_REFERENCE','reasons':['Reference v2 not approved before capture']} for cid in ids]})
    write_json(root/'operator-queue.json', {'cases':[{'case_id':r['case_id'],'status':'AWAITING_PREVIEW_AND_PER_CASE_APPROVAL'} for r in rows if dataset['cases'][ids.index(r['case_id'])]['requires_live_rpc']]})
    write_json(root/'preflight.json', {'status':'IN_PROGRESS','checks':{}})
    return root


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', required=True, type=Path)
    parser.add_argument('--dataset', required=True, type=Path)
    args = parser.parse_args()
    prepare(args.root, args.dataset, source_root=Path(__file__).resolve().parents[2])
