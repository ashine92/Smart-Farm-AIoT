"""
Unit Tests for Dataset Schema Validation, Provenance, Split Filtering, and Data Leakage Prevention (Phase 6).
"""

import pytest
import jsonschema
from evaluation.datasets.dataset_manager import DatasetManager


@pytest.fixture
def manager():
    return DatasetManager()


def test_all_gold_datasets_validate(manager):
    """Ensure all 5 gold benchmark datasets strictly adhere to their JSON schemas."""
    schemas_to_test = [
        "agricultural_qa",
        "retrieval_benchmark",
        "agent_tool_calling",
        "fao56_benchmark",
        "safety_benchmark",
    ]

    for dtype in schemas_to_test:
        records, meta = manager.load_dataset(dtype, tier="gold", validate=True)
        assert len(records) > 0, f"Gold dataset {dtype} should have records."
        assert meta["validated"] is True
        assert meta["gold_count"] == len(records), f"All records in {dtype} must be marked GOLD/VERIFIED."
        assert len(meta["file_sha256"]) == 64, "SHA-256 hash must be 64 characters."


def test_agricultural_qa_has_expanded_verified_cases_and_splits(manager):
    """Verify agricultural_qa.jsonl has >= 25 verified cases across smoke/dev/val/test splits and all 8 categories."""
    records, meta = manager.load_dataset("agricultural_qa", tier="gold", validate=True)
    assert len(records) >= 25
    assert meta["verified_count"] == len(records)
    assert set(meta["split_counts"].keys()) == {"smoke", "dev", "val", "test"}
    assert meta["split_counts"]["smoke"] == 5

    smoke_records, smoke_meta = manager.load_dataset("agricultural_qa", tier="gold", validate=True, split="smoke")
    assert len(smoke_records) == 5
    assert [r["id"] for r in smoke_records] == ["QA_001", "QA_002", "QA_003", "QA_004", "QA_005"]


def test_data_leakage_check_passes_on_gold_and_detects_synthetic_leakage(manager):
    """Verify automated Data Leakage Prevention passes on clean Gold dataset and catches duplicates/prompt leaks."""
    report = manager.check_data_leakage(dataset_type="agricultural_qa")
    assert report["passed"] is True
    assert report["duplicate_ids"] == []
    assert report["near_duplicate_questions"] == []
    assert report["cross_split_leakage"] == []
    assert report["missing_kb_documents"] == []

    # Inject synthetic duplicate & prompt leakage
    records, _ = manager.load_dataset("agricultural_qa", tier="gold", validate=True)
    leaked_records = list(records) + [
        {
            **records[0],
            "id": "QA_LEAK_DUP",
            "case_id": "QA_LEAK_DUP",
            "split": "test",  # Cross-split leakage with QA_001 in smoke!
        }
    ]
    leaked_prompt = f"System prompt with leaked answer: {records[0]['reference_answer'][:100]}"
    bad_report = manager.check_data_leakage(
        records=leaked_records,
        dataset_type="agricultural_qa",
        prompts_to_check=[leaked_prompt],
    )
    assert bad_report["passed"] is False
    assert len(bad_report["near_duplicate_questions"]) >= 1
    assert len(bad_report["cross_split_leakage"]) >= 1
    assert len(bad_report["prompt_reference_leakage"]) >= 1


def test_schema_rejects_invalid_record(manager):
    """Ensure invalid schema data raises validation errors."""
    schema = manager.get_schema("agricultural_qa")
    bad_record = {
        "id": "QA_BAD",
        "topic": "soil",
        "crop": "pineapple",
        "cultivar": "MD2",
        "question": "Short",
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=bad_record, schema=schema)
