"""
Unit tests for Phase 7 & Phase 8:
- `redact_secrets` (API key & credential redaction in manifests)
- `RunIntegrityChecker` (`COMPARISON_BLOCKED` on dataset/hash/case_id/model mismatch)
- `ReportGenerator` (8-file bundle + `Expected`, `Actual`, `Arm` rendering in `report.md`)
- `OfflineReplayEngine` (read-only recomputation of `RUN_20261031_161901` and `RUN_20261031_163613`)
"""

import json
from pathlib import Path
import shutil
import tempfile

from evaluation.reports.report_generator import ReportGenerator
from evaluation.run_integrity import (
    OfflineReplayEngine,
    RunIntegrityChecker,
    redact_secrets,
)


def test_redact_secrets_strips_sensitive_keys():
    raw_config = {
        "model": "gpt-5",
        "azure_api_key": "secret123",
        "nested": {
            "auth_token": "tok_abc",
            "safe_param": 42,
            "raw_long_key": "A" * 52,
        },
    }
    cleaned = redact_secrets(raw_config)
    assert cleaned["azure_api_key"] == "***REDACTED***"
    assert cleaned["nested"]["auth_token"] == "***REDACTED***"
    assert cleaned["nested"]["safe_param"] == 42
    assert cleaned["nested"]["raw_long_key"] == "***REDACTED_KEY***"


def test_run_integrity_checker_blocks_incompatible_runs():
    manifest_a = {
        "run_id": "RUN_A",
        "dataset": "agricultural_qa.jsonl",
        "dataset_sha256": "hash_v2",
        "model": "qwen2.5:1.5b",
    }
    manifest_b = {
        "run_id": "RUN_B",
        "dataset": "agricultural_qa.jsonl",
        "dataset_sha256": "hash_v2",
        "model": "qwen2.5:1.5b",
    }
    ids = ["QA_001", "QA_002", "QA_003"]

    # 1. Compatible
    res_ok = RunIntegrityChecker.check_compatibility(manifest_a, manifest_b, ids, ids)
    assert res_ok["status"] == "COMPATIBLE"
    assert res_ok["compatible"] is True

    # 2. Mismatched dataset
    res_ds = RunIntegrityChecker.check_compatibility(
        manifest_a, {**manifest_b, "dataset": "other.jsonl"}, ids, ids
    )
    assert res_ds["status"] == "COMPARISON_BLOCKED"

    # 3. Mismatched dataset hash without override
    res_hash = RunIntegrityChecker.check_compatibility(
        manifest_a, {**manifest_b, "dataset_sha256": "hash_v1"}, ids, ids
    )
    assert res_hash["status"] == "COMPARISON_BLOCKED"

    # 4. Duplicate case_ids
    res_dup = RunIntegrityChecker.check_compatibility(
        manifest_a, manifest_b, ["QA_001", "QA_001", "QA_002"], ids
    )
    assert res_dup["status"] == "COMPARISON_BLOCKED"

    # 5. Mismatched case_ids
    res_ids = RunIntegrityChecker.check_compatibility(
        manifest_a, manifest_b, ["QA_001", "QA_002"], ["QA_001", "QA_003"]
    )
    assert res_ids["status"] == "COMPARISON_BLOCKED"

    # 6. Cross-model blocked unless allow_cross_model=True
    res_mod_blocked = RunIntegrityChecker.check_compatibility(
        manifest_a, {**manifest_b, "model": "gpt-5"}, ids, ids, allow_cross_model=False
    )
    assert res_mod_blocked["status"] == "COMPARISON_BLOCKED"

    res_mod_allowed = RunIntegrityChecker.check_compatibility(
        manifest_a, {**manifest_b, "model": "gpt-5"}, ids, ids, allow_cross_model=True
    )
    assert res_mod_allowed["status"] == "COMPATIBLE"


def test_report_generator_populates_expected_and_actual_columns():
    tmp_run_id = "TEST_TMP_REPORT_BUNDLE"
    gen = ReportGenerator(run_id=tmp_run_id)
    try:
        predictions = [
            {
                "case_id": "QA_001",
                "condition": "BASIC_RAG",
                "status": "PASS",
                "passed": True,
                "reference_answer": "Độ pH thích hợp từ 5.6 - 6.0, đất thịt nhẹ thoát nước tốt.",
                "response": "Độ pH đất thích hợp nhất là 5.6 - 6.0, đất tơi xốp thoát nước tốt [Tài liệu 1].",
                "factual_correctness": 0.92,
                "entity_coverage": 1.0,
                "faithfulness": 1.0,
                "retrieved_chunks": [{"chunk_id": "DOC-003_001", "score": 0.9}],
            }
        ]
        run_dir = gen.save_run_artifacts(
            experiment_type="EXP-01_NO_RAG_VS_BASIC_RAG",
            config={"model": "qwen2.5:1.5b", "api_key": "must_be_redacted"},
            dataset_hashes={"agricultural_qa": "abc12345"},
            predictions=predictions,
            metrics={"factual_correctness": 0.92, "faithfulness": None},
            statistical_significance={},
        )
        for fname in (
            "manifest.json",
            "predictions.jsonl",
            "retrieval_results.jsonl",
            "metrics.json",
            "statistics.json",
            "failures.jsonl",
            "diagnostics.jsonl",
            "report.md",
            "summary.md",
        ):
            assert (run_dir / fname).exists(), f"Missing artifact file: {fname}"

        manifest_data = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        assert manifest_data["config"]["api_key"] == "***REDACTED***"

        report_md = (run_dir / "report.md").read_text(encoding="utf-8")
        assert "Độ pH thích hợp từ 5.6 - 6.0" in report_md
        assert "Độ pH đất thích hợp nhất là 5.6 - 6.0" in report_md
        assert "`BASIC_RAG`" in report_md
        assert "| `QA_001` | `BASIC_RAG` | ✅ PASS | - | - |" not in report_md
    finally:
        if gen.run_dir.exists():
            shutil.rmtree(gen.run_dir, ignore_errors=True)


def test_offline_replay_engine_recomputes_historical_runs_read_only():
    replay = OfflineReplayEngine()
    r1 = replay.audit_and_recompute_historical_run("RUN_20261031_161901")
    r2 = replay.audit_and_recompute_historical_run("RUN_20261031_163613")

    # Run 1: Model identity confirmed as qwen2.5:1.5b; No-RAG Faithfulness is NOT_APPLICABLE
    assert r1["model"] == "qwen2.5:1.5b"
    assert r1["v2_summary"]["no_rag"]["faithfulness"]["mean"] is None
    assert r1["v2_summary"]["no_rag"]["faithfulness"]["not_applicable_count"] == 5
    # Recomputed v2 entity coverage & factual correctness for Basic RAG > No-RAG in Run 1
    assert (
        r1["v2_summary"]["basic_rag"]["entity_coverage"]["mean"]
        > r1["v2_summary"]["no_rag"]["entity_coverage"]["mean"]
    )

    # Run 2: GPT-5 No-RAG had 3 empty responses -> flagged as ERROR (valid_sample_count = 2)
    assert r2["model"] == "gpt-5"
    assert r2["v2_summary"]["no_rag"]["outcomes"]["error_count"] == 3
    assert r2["v2_summary"]["no_rag"]["outcomes"]["pass_count"] == 2
    assert r2["v2_summary"]["no_rag"]["outcomes"]["evaluation_completion_rate"] == 0.4
    assert r2["v2_summary"]["no_rag"]["factual_correctness"]["valid_sample_count"] == 2
    assert r2["v2_summary"]["no_rag"]["factual_correctness"]["error_count"] == 3
    # Paired comparison between No-RAG and Basic RAG in Run 2 drops the 3 errored cases
    boot_r2 = r2["v2_summary"]["statistical_tests"]["paired_bootstrap_factual_correctness"]
    assert boot_r2["valid_pair_count"] == 2
    assert set(boot_r2["dropped_case_ids"]) == {"QA_002", "QA_003", "QA_004"}
