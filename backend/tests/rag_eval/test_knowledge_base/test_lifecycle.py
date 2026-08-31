import pytest
from app.rag.knowledge_base.lifecycle import KnowledgeBaseLifecycle

def test_lifecycle_transitions():
    assert KnowledgeBaseLifecycle.can_transition("INGESTED", "EXTRACTED") == True
    assert KnowledgeBaseLifecycle.can_transition("INGESTED", "CURATED") == False
    
    assert KnowledgeBaseLifecycle.can_transition("NORMALIZED", "VALIDATED") == True
    
    assert KnowledgeBaseLifecycle.can_transition("VALIDATED", "CURATED") == True
    assert KnowledgeBaseLifecycle.can_transition("VALIDATED", "REVIEW_REQUIRED") == True
    
    # Review Required must explicitly go to CURATED, cannot skip
    assert KnowledgeBaseLifecycle.can_transition("REVIEW_REQUIRED", "CHUNKED") == False
    assert KnowledgeBaseLifecycle.can_transition("REVIEW_REQUIRED", "CURATED") == True
    
def test_lifecycle_assert_transition():
    with pytest.raises(ValueError):
        KnowledgeBaseLifecycle.assert_transition("INGESTED", "CURATED")
