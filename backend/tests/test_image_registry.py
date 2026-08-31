import os
import json
import pytest
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory

from app.rag.knowledge_base.registry import ImageRegistry

@pytest.fixture
def temp_env():
    with TemporaryDirectory() as temp_dir:
        registry_file = Path(temp_dir) / "images.jsonl"
        source_file = Path(temp_dir) / "test_image.jpg"
        with open(source_file, "wb") as f:
            f.write(b"fake image content")
            
        dup_source_file = Path(temp_dir) / "dup_image.jpg"
        with open(dup_source_file, "wb") as f:
            f.write(b"fake image content")
            
        field_source = Path(temp_dir) / "field.jpg"
        with open(field_source, "wb") as f:
            f.write(b"field image content")
            
        yield {
            "registry_file": registry_file,
            "source_file": source_file,
            "dup_source_file": dup_source_file,
            "field_source": field_source
        }

def test_image_registry_id_generation(temp_env):
    registry = ImageRegistry(temp_env["registry_file"])
    
    img = registry.register_image(temp_env["source_file"], image_type="reference")
    assert img["image_id"] == "IMG-000001"
    assert img["source_filename"] == "test_image.jpg"
    assert img["image_type"] == "reference"

def test_image_registry_field_id_generation(temp_env):
    registry = ImageRegistry(temp_env["registry_file"])
    
    img = registry.register_image(temp_env["field_source"], image_type="field_observation")
    assert img["image_id"] == "IMG-FIELD-000001"
    assert img["source_filename"] == "field.jpg"
    assert img["image_type"] == "field_observation"

def test_image_registry_duplicate_rejection(temp_env):
    registry = ImageRegistry(temp_env["registry_file"])
    
    img1 = registry.register_image(temp_env["source_file"])
    img2 = registry.register_image(temp_env["dup_source_file"])
    
    assert img1["image_id"] == "IMG-000001"
    assert img2["image_id"] == "IMG-000001"
    assert len(registry.images) == 1

def test_image_registry_preserves_filename(temp_env):
    registry = ImageRegistry(temp_env["registry_file"])
    img = registry.register_image(temp_env["source_file"])
    
    # Internal ID is strictly decoupled from physical filename
    assert img["image_id"] == "IMG-000001"
    assert img["source_filename"] == "test_image.jpg"
