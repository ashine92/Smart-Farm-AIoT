import pytest
from app.rag.normalization.markdown import MarkdownNormalizer
from app.rag.normalization.tracker import ChangeTracker

def test_markdown_heading_repair():
    normalizer = MarkdownNormalizer()
    tracker = ChangeTracker()
    text = "**## QUY TRÌNH**"
    normalized = normalizer.normalize(text, tracker)
    assert normalized == "## QUY TRÌNH"
    logs = tracker.get_logs()
    assert len(logs) == 1
    assert logs[0]["action"] == "APPLIED"
    
def test_markdown_no_repair():
    normalizer = MarkdownNormalizer()
    tracker = ChangeTracker()
    text = "**important**"
    normalized = normalizer.normalize(text, tracker)
    assert normalized == "**important**"
    assert len(tracker.get_logs()) == 0
