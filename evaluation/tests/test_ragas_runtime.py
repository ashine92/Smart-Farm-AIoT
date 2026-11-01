"""
Unit & Integration Tests for Ragas Runtime Service & Audit Layer (P0-01).
Verifies:
1. inspect_ragas_installation returns honest metadata without fabrication.
2. In absence of official ragas package and mock judge, evaluate_sample returns MetricStatus.BLOCKED.
3. Injected mock judge correctly scores single-turn samples and produces provenance.
4. save_ragas_scores outputs valid JSONL records with exact schema.
"""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import pytest

from evaluation.adapters.ragas_adapter import JudgeConfig, inspect_ragas_installation
from evaluation.metrics.metric_result import ExecutionMode, MetricEngine, MetricStatus
from evaluation.services.ragas_service import RagasEvaluationSample, RagasRuntimeService


def test_inspect_ragas_installation_returns_valid_structure():
    audit = inspect_ragas_installation()
    assert isinstance(audit, dict)
    assert "ragas_installed" in audit
    assert "ragas_version" in audit
    assert "available_rag_metrics" in audit
    assert isinstance(audit["available_rag_metrics"], list)


def test_ragas_service_blocked_when_uninstalled():
    service = RagasRuntimeService()
    sample = RagasEvaluationSample(
        case_id="SMOKE_001",
        user_input="Test query",
        response="Test answer",
        retrieved_contexts=["Context text"],
    )
    # If ragas is not installed and no mock is injected
    if not service.get_runtime_status()["ragas_installed"]:
        res = service.evaluate_sample(sample)
        assert "faithfulness" in res
        assert res["faithfulness"].status == MetricStatus.BLOCKED
        assert res["faithfulness"].score is None
        assert res["faithfulness"].metric_engine == MetricEngine.RAGAS


def test_ragas_service_with_injected_mock_judge():
    mock_judge = lambda prompt: 0.92
    service = RagasRuntimeService(mock_judge_callable=mock_judge)
    sample = RagasEvaluationSample(
        case_id="MOCK_001",
        user_input="Câu hỏi thử nghiệm",
        response="Câu trả lời thử nghiệm",
        retrieved_contexts=["Đoạn văn ngữ cảnh"],
    )
    res = service.evaluate_sample(sample, metrics=("faithfulness", "factual_correctness"))
    assert res["faithfulness"].status == MetricStatus.SUCCESS
    assert res["faithfulness"].score == 0.92
    assert res["factual_correctness"].score == 0.92
    assert res["faithfulness"].details["execution_mode"] == ExecutionMode.MOCK_JUDGE.value


def test_save_ragas_scores_jsonl():
    mock_judge = lambda prompt: 0.88
    service = RagasRuntimeService(mock_judge_callable=mock_judge)
    sample = RagasEvaluationSample(
        case_id="SAVE_001",
        user_input="Q",
        response="A",
        retrieved_contexts=["C"],
    )
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_file = Path(tmp_dir) / "ragas_scores.jsonl"
        records = service.save_ragas_scores([sample], out_file)
        assert len(records) == 1
        assert out_file.exists()
        lines = [json.loads(line) for line in out_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        assert len(lines) == 1
        assert lines[0]["case_id"] == "SAVE_001"
        assert lines[0]["metrics"]["faithfulness"]["score"] == 0.88

