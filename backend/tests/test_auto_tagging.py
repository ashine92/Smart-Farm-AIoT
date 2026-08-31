import pytest
from pathlib import Path
from tempfile import TemporaryDirectory
import yaml
import json

from app.rag.knowledge_base.sampling import DocumentSampler
from app.rag.knowledge_base.classification import TaxonomyValidator, TagCanonicalizer, ClassificationValidator

@pytest.fixture
def temp_env():
    with TemporaryDirectory() as td:
        tax_file = Path(td) / "taxonomy.yaml"
        tax_data = {
            "domain": {
                "agronomy": {},
                "disease": {}
            },
            "document_type": {
                "research": {}
            },
            "source_type": {
                "academic": {}
            },
            "crop": {
                "pineapple": {}
            },
            "disease": {
                "wilt": {}
            },
            "pest": {
                "mealybug": {}
            }
        }
        with open(tax_file, "w") as f:
            yaml.dump(tax_data, f)
            
        tags_file = Path(td) / "tags.json"
        tags_data = {
            "tags": {
                "MD2": ["md-2", "dứa md2"],
                "NPK": ["phân npk"]
            }
        }
        with open(tags_file, "w") as f:
            json.dump(tags_data, f)
            
        yield {"taxonomy": tax_file, "tags": tags_file}

def test_document_sampler_short_text():
    sampler = DocumentSampler(max_tokens=50) # 200 chars
    text = "Short text without headers."
    res = sampler.sample(text)
    assert res["strategy"] == "full_document"
    assert text in res["sample"]

def test_document_sampler_long_text():
    sampler = DocumentSampler(max_tokens=25) # 100 chars
    text = "# Header 1\n" + "A" * 200 + "\n## Header 2\n" + "B" * 200
    res = sampler.sample(text)
    
    assert res["strategy"] == "representative_bme_headers"
    assert "# Header 1" in res["sample"]
    assert "### BEGINNING ###" in res["sample"]
    assert "### ENDING ###" in res["sample"]

def test_taxonomy_validator(temp_env):
    validator = TaxonomyValidator(temp_env["taxonomy"])
    assert "agronomy" in validator.valid_domains
    assert "research" in validator.valid_doc_types
    assert "academic" in validator.valid_source_types
    assert "pineapple" in validator.valid_crops
    assert "wilt" in validator.valid_diseases
    assert "mealybug" in validator.valid_pests
    
    assert "non.existent" not in validator.valid_domains
    
    valid, invalid = validator.validate_paths(["pineapple", "invalid.path"], validator.valid_crops)
    assert "pineapple" in valid
    assert "invalid.path" in invalid

def test_tag_canonicalizer(temp_env):
    canonicalizer = TagCanonicalizer(temp_env["tags"])
    assert canonicalizer.canonicalize("MD-2") == "MD2"
    assert canonicalizer.canonicalize("dứa md2") == "MD2"
    assert canonicalizer.canonicalize("phân npk") == "NPK"
    assert canonicalizer.canonicalize("new_tag") == "new_tag"
    
    # Test auto-harvesting
    added = canonicalizer.add_tags(["new_tag", " MD-2 ", "Another_Tag"])
    assert added is True
    assert "new_tag" in canonicalizer.canonical_tags
    assert "Another_Tag" in canonicalizer.canonical_tags
    assert canonicalizer.canonicalize("another_tag") == "Another_Tag"
    
    # Re-test reading
    canonicalizer2 = TagCanonicalizer(temp_env["tags"])
    assert "new_tag" in canonicalizer2.canonical_tags
    assert "Another_Tag" in canonicalizer2.canonical_tags

def test_classification_validator(temp_env):
    validator = ClassificationValidator(temp_env["taxonomy"], temp_env["tags"])
    
    llm_output = {
        "domain": ["agronomy", "hallucinated.domain"],
        "crop": ["pineapple"],
        "disease": ["wilt"],
        "pest": ["mealybug"],
        "document_type": ["research"],
        "source_type": ["academic"],
        "tags": ["MD-2", "NPK", "unknown_tag"]
    }
    
    result = validator.validate(llm_output)
    assert not result["is_valid"]
    assert "agronomy" in result["validated_domain"]
    assert "pineapple" in result["validated_crop"]
    assert "wilt" in result["validated_disease"]
    assert "mealybug" in result["validated_pest"]
    assert "research" in result["validated_doc_type"]
    assert "academic" in result["validated_source_type"]
    assert "hallucinated.domain" in result["invalid_taxonomy"]
    assert "MD2" in result["validated_tags"]
    assert "unknown_tag" in result["validated_tags"]
