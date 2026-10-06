import pytest
import uuid
from pathlib import Path
from unittest.mock import patch, MagicMock

from app.services import knowledge_storage as storage

def test_save_original_to_review(tmp_path):
    with patch("app.services.knowledge_storage._resolve_review_dir", return_value=tmp_path):
        doc_id = str(uuid.uuid4())
        content = b"fake pdf content"
        
        path = storage.save_original_to_review(doc_id, content, ".pdf")
        
        assert path.endswith(".pdf")
        assert Path(path).exists()
        assert Path(path).read_bytes() == content


def test_save_normalized_to_review(tmp_path):
    with patch("app.services.knowledge_storage._resolve_review_dir", return_value=tmp_path):
        doc_id = str(uuid.uuid4())
        content = "# Normalized\n\nContent"
        
        path = storage.save_normalized_to_review(doc_id, content)
        
        assert path.endswith("content.md")
        assert Path(path).exists()
        assert Path(path).read_text(encoding="utf-8") == content


def test_promote_to_shared(tmp_path):
    review_dir = tmp_path / "review"
    shared_dir = tmp_path / "shared"
    
    review_dir.mkdir()
    shared_dir.mkdir()
    
    # Create mock review artifacts
    doc_id = str(uuid.uuid4())
    doc_review_dir = review_dir / doc_id
    doc_review_dir.mkdir()
    
    original_path = doc_review_dir / "original.pdf"
    original_path.write_bytes(b"pdf data")
    
    normalized_path = doc_review_dir / "content.md"
    normalized_path.write_text("markdown data")
    
    with patch("app.services.knowledge_storage._resolve_shared_dir", return_value=shared_dir):
        shared_orig, shared_content = storage.promote_to_shared(
            doc_id, str(original_path), str(normalized_path)
        )
        
        assert Path(shared_orig).exists()
        assert Path(shared_content).exists()
        
        assert Path(shared_orig).read_bytes() == b"pdf data"
        assert Path(shared_content).read_text() == "markdown data"


def test_promote_missing_files_raises(tmp_path):
    shared_dir = tmp_path / "shared"
    
    with patch("app.services.knowledge_storage._resolve_shared_dir", return_value=shared_dir):
        with pytest.raises(FileNotFoundError):
            storage.promote_to_shared("123", "nonexistent.pdf", "nonexistent.md")
