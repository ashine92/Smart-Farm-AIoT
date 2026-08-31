import pytest
from app.rag.normalization.pipeline import DocumentNormalizationPipeline

def test_pipeline_end_to_end():
    pipeline = DocumentNormalizationPipeline()
    
    raw = """<!-- page: 12 -->
**## QUY TRÌNH**
K ỹ thuật trồng Dứa.
Mật độ 40.000 cây/ha.
Theo Thông tư 75/2025/TT-BNNMT."""

    expected = """<!-- page: 12 -->
## QUY TRÌNH
Kỹ thuật trồng Dứa.
Mật độ 40.000 cây/ha.
Theo Thông tư 75/2025/TT-BNNMT."""
    
    normalized, tracker = pipeline.run(raw)
    
    assert normalized == expected
    logs = tracker.get_logs()
    
    # Expect Markdown Heading repair and Vietnamese spacing repair
    assert len(logs) == 2
    
    # Check page tracking
    for log in logs:
        assert log["page"] == 12
        
def test_pipeline_idempotency():
    pipeline = DocumentNormalizationPipeline()
    raw = "K ỹ thuật"
    
    # First pass
    norm1, tracker1 = pipeline.run(raw)
    assert norm1 == "Kỹ thuật"
    assert len(tracker1.get_logs()) == 1
    
    # Second pass
    norm2, tracker2 = pipeline.run(norm1)
    assert norm2 == "Kỹ thuật"
    # No changes should be logged on second pass
    assert len(tracker2.get_logs()) == 0
