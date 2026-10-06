import pytest
from pathlib import Path
from app.rag.ingestion.document_processor import DocumentProcessor

def test_frontmatter_exclusion():
    # Create a processor
    processor = DocumentProcessor()
    
    # Create a dummy markdown file with frontmatter
    test_file = Path("storage/test_frontmatter.md")
    test_file.parent.mkdir(parents=True, exist_ok=True)
    
    content = """---
document_id: abc
uploaded_by: user123
approval_status: APPROVED
---

# Độ pH đất

Dứa MD2 phù hợp với...
"""
    test_file.write_text(content, encoding="utf-8")
    
    # Parse file
    parsed_doc = processor.parse_file(test_file)
    
    # Verify text does NOT contain frontmatter
    assert "document_id: abc" not in parsed_doc.text
    assert "uploaded_by: user123" not in parsed_doc.text
    assert "approval_status: APPROVED" not in parsed_doc.text
    
    # Verify text contains body
    assert "# Độ pH đất" in parsed_doc.text
    assert "Dứa MD2 phù hợp với..." in parsed_doc.text
    
    # Clean up
    test_file.unlink()
