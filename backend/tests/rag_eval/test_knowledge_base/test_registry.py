import pytest
from pathlib import Path
from app.rag.knowledge_base.registry import DocumentRegistry

def test_registry_duplicate_detection(tmp_path):
    registry_file = tmp_path / "documents.jsonl"
    registry = DocumentRegistry(registry_file)
    
    # Create mock source file
    source_file = tmp_path / "mock.pdf"
    source_file.write_text("dummy content")
    
    # Register first time
    doc1 = registry.register_document(source_file, "Test 1")
    assert doc1["document_id"] == "DOC-001"
    
    # Register second time with same file
    doc2 = registry.register_document(source_file, "Test 2")
    assert doc2["document_id"] == "DOC-001" # Should return the exact same document
    
    # Create another file with different content
    source2 = tmp_path / "mock2.pdf"
    source2.write_text("different content")
    doc3 = registry.register_document(source2, "Test 3")
    assert doc3["document_id"] == "DOC-002"

def test_registry_metadata_schema(tmp_path):
    registry_file = tmp_path / "documents.jsonl"
    registry = DocumentRegistry(registry_file)
    
    source_file = tmp_path / "mock.pdf"
    source_file.write_text("dummy")
    
    doc = registry.register_document(
        source_file, 
        "Sổ tay VietGAP",
        taxonomy=["agronomy", "regulation"],
        tags=["VietGAP", "pineapple"],
        authority={"authority_type": "government_official", "organization": "Cục Trồng trọt"},
        agriculture={"crop": ["pineapple"], "variety": ["MD2"]}
    )
    
    assert doc["taxonomy"] == ["agronomy", "regulation"]
    assert doc["tags"] == ["VietGAP", "pineapple"]
    assert doc["evidence"]["source_type"] == "government_official"
    assert doc["evidence"]["authority"] == "Cục Trồng trọt"
    assert doc["evidence"]["applicability"]["crop"] == ["pineapple"]
