import pytest
from app.rag.normalization.vietnamese import VietnameseNormalizer
from app.rag.normalization.tracker import ChangeTracker

def test_vietnamese_spacing_repair_high_confidence():
    normalizer = VietnameseNormalizer()
    tracker = ChangeTracker()
    text = "K ỹ thuật trồng Dứa."
    normalized = normalizer.normalize(text, tracker)
    assert normalized == "Kỹ thuật trồng Dứa."
    logs = tracker.get_logs()
    assert len(logs) == 1
    assert logs[0]["action"] == "APPLIED"

def test_vietnamese_spacing_repair_low_confidence():
    normalizer = VietnameseNormalizer()
    tracker = ChangeTracker()
    text = "A b c"
    normalized = normalizer.normalize(text, tracker)
    assert normalized == "A b c"
    assert len(tracker.get_logs()) == 0
