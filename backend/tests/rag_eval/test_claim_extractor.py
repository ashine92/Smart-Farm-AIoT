import pytest
from app.rag.ingestion.claim_extractor import ClaimExtractor
from app.rag.models import ClaimType, EvidenceLevel

def test_extract_ph_claims():
    text = "Cây dứa MD2 sinh trưởng tốt nhất khi pH đất đạt 4.5 đến 5.5."
    metadata = {
        "source_title": "Test Source",
        "evidence_level": "B",
        "crop": "pineapple",
        "cultivar": "MD2"
    }
    
    claims = ClaimExtractor.extract(text, metadata)
    assert len(claims) >= 1
    
    ph_claim = claims[0]
    assert ph_claim.claim_type == ClaimType.RANGE
    assert ph_claim.parameter.name == "pH"
    assert ph_claim.parameter.min == 4.5
    assert ph_claim.parameter.max == 5.5
    assert ph_claim.evidence_level == EvidenceLevel.B
    assert ph_claim.cultivar == "MD2"

def test_extract_brix_claims():
    text = "Để thu hoạch xuất khẩu, độ Brix phải đạt từ 14 - 16."
    metadata = {
        "crop": "pineapple"
    }
    
    claims = ClaimExtractor.extract(text, metadata)
    assert len(claims) >= 1
    
    brix_claim = claims[0]
    assert brix_claim.parameter.name == "Brix"
    assert brix_claim.parameter.min == 14.0
    assert brix_claim.parameter.max == 16.0

def test_extract_warning_claims():
    text = "Tuyệt đối không phun thuốc khi trời đang mưa to."
    metadata = {}
    
    claims = ClaimExtractor.extract(text, metadata)
    assert claims[0].claim_type == ClaimType.WARNING

def test_extract_procedure_claims():
    text = "1. Làm đất\n2. Bón lót\n3. Cắm chồi"
    metadata = {}
    
    claims = ClaimExtractor.extract(text, metadata)
    assert claims[0].claim_type == ClaimType.PROCEDURE
