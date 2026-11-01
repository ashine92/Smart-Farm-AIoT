"""
Unit Tests for Independent Held-Out Benchmark & Freeze Manifest (P1-01).
Verifies:
1. held_out_independent_qa.jsonl exists, parses correctly, and has exactly 15 cases.
2. Cryptographic freeze manifest sha256 matches actual file bytes.
3. Strict zero-leakage guarantee against agricultural_qa.jsonl (0 ID overlap, 0 question overlap).
4. Mandatory provenance fields are populated.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import pytest

DATASETS_DIR = Path(__file__).resolve().parent.parent / "datasets" / "gold"


def test_held_out_independent_qa_schema_and_count():
    data_file = DATASETS_DIR / "held_out_independent_qa.jsonl"
    assert data_file.exists(), f"Missing dataset file: {data_file}"

    lines = [json.loads(l) for l in data_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == 15

    for case in lines:
        assert "id" in case
        assert "case_id" in case
        assert "question" in case
        assert "reference_answer" in case
        assert "category" in case
        assert "expected_abstention" in case
        assert "verification_status" in case
        assert case["verification_status"] == "GOLD_HELD_OUT"
        assert case["qa_verification_state"] == "VERIFIED_BY_SOURCE"


def test_held_out_freeze_manifest_integrity():
    data_file = DATASETS_DIR / "held_out_independent_qa.jsonl"
    manifest_file = DATASETS_DIR / "held_out_freeze_manifest.json"

    assert manifest_file.exists(), f"Missing manifest: {manifest_file}"
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    actual_bytes = data_file.read_text(encoding="utf-8").replace("\r\n", "\n").encode("utf-8")
    actual_hash = hashlib.sha256(actual_bytes).hexdigest()
    assert manifest["sha256"] == actual_hash, f"Hash mismatch! Manifest: {manifest['sha256']}, Actual: {actual_hash}"
    assert manifest["total_cases"] == 15


def test_no_data_leakage_with_golden_qa():
    gold_file = DATASETS_DIR / "agricultural_qa.jsonl"
    held_out_file = DATASETS_DIR / "held_out_independent_qa.jsonl"

    gold = [json.loads(l) for l in gold_file.read_text(encoding="utf-8").splitlines() if l.strip()]
    held = [json.loads(l) for l in held_out_file.read_text(encoding="utf-8").splitlines() if l.strip()]

    gold_ids = {c["id"] for c in gold}
    held_ids = {c["id"] for c in held}
    assert len(gold_ids & held_ids) == 0, f"Overlapping IDs found: {gold_ids & held_ids}"

    gold_qs = {c["question"].strip().lower() for c in gold}
    held_qs = {c["question"].strip().lower() for c in held}
    assert len(gold_qs & held_qs) == 0, f"Overlapping questions found: {gold_qs & held_qs}"

