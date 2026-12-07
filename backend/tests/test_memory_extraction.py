"""
Tests for Memory Extractor and Trivial rejection.
"""

import pytest
from app.memory.policies import should_extract
from app.memory.extractor import OllamaMemoryExtractor
from app.core.config import Settings

def test_trivial_message_rejection():
    # Trivial greetings
    assert should_extract("Xin chào", "Chào bạn, tôi có thể giúp gì?") is False
    assert should_extract("ok", "Được rồi") is False
    
    # Meaningful message
    assert should_extract("Nhiệt độ nhà kính 1 đang là 35 độ", "Vâng tôi đã ghi nhận") is True

    # Failed or clarification fallback replies should not trigger background LLM extraction
    assert should_extract(
        "Trồng dứa có cần lên luống cao không, hay cứ cày bằng rồi cắm chồi xuống?",
        "Mình chưa xử lý được yêu cầu tra cứu lúc này. Bạn vui lòng thử lại.",
    ) is False
    
def test_invalid_extraction_output():
    extractor = OllamaMemoryExtractor(Settings())
    # Test valid JSON but missing fields
    invalid_json = '{"memories": [{"subject": "farm.name"}]}'
    candidates = extractor._parse_and_validate(invalid_json)
    assert len(candidates) == 0

    # Test valid memory
    valid_json = '''{
        "memories": [{
            "memory_type": "farm_fact",
            "subject": "farm.name",
            "content": "Trang trại A",
            "confidence": 0.9,
            "source_excerpt": "Tên trang trại"
        }]
    }'''
    candidates = extractor._parse_and_validate(valid_json)
    assert len(candidates) == 1
    assert candidates[0].subject == "farm.name"
