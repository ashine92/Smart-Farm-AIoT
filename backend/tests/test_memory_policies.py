"""
Tests for Agent Memory policies (validation, scoping, single/multi value).
"""

from app.memory.policies import validate_scope, is_single_value_subject, validate_candidate
from app.memory.schemas import MemoryCandidate
from app.models.enums import MemoryType

def test_user_global_scope():
    """user.* must be global (no farm_id)."""
    valid, reason = validate_scope("user.preference.language", has_farm_id=False)
    assert valid is True
    
    valid, reason = validate_scope("user.profile.name", has_farm_id=True)
    assert valid is False
    assert "must be user-global" in reason

def test_farm_scope():
    """farm.* and crop.* must have farm_id."""
    valid, reason = validate_scope("farm.greenhouse.2.crop", has_farm_id=True)
    assert valid is True
    
    valid, reason = validate_scope("crop.growth_stage", has_farm_id=False)
    assert valid is False
    assert "must be farm-scoped" in reason

def test_event_scope():
    """event.* scoping."""
    # Farm event requires farm_id
    valid, reason = validate_scope("event.pest_outbreak", has_farm_id=True)
    assert valid is True
    
    valid, reason = validate_scope("event.pest_outbreak", has_farm_id=False)
    assert valid is False
    
    # User event requires no farm_id
    valid, reason = validate_scope("event.user.login", has_farm_id=False)
    assert valid is True
    
    valid, reason = validate_scope("event.user.login", has_farm_id=True)
    assert valid is False

def test_single_value_subject():
    assert is_single_value_subject("farm.greenhouse.1.crop") is True
    assert is_single_value_subject("user.profile.name") is True
    assert is_single_value_subject("crop.variety") is True

def test_multi_value_subject():
    assert is_single_value_subject("user.preference.notification.channels") is False
    assert is_single_value_subject("event.pest_outbreak") is False

def test_validate_candidate_low_confidence():
    candidate = MemoryCandidate(
        memory_type=MemoryType.FARM_FACT,
        subject="farm.name",
        content="Farm A",
        confidence=0.5
    )
    valid, reason = validate_candidate(candidate, has_farm_id=True, min_confidence=0.7)
    assert valid is False
    assert "confidence" in reason

def test_validate_candidate_empty_content():
    candidate = MemoryCandidate(
        memory_type=MemoryType.FARM_FACT,
        subject="farm.name",
        content="  ",
        confidence=0.9
    )
    valid, reason = validate_candidate(candidate, has_farm_id=True)
    assert valid is False
    assert "empty content" in reason

def test_validate_candidate_success():
    candidate = MemoryCandidate(
        memory_type=MemoryType.FARM_FACT,
        subject="farm.name",
        content="Farm A",
        confidence=0.9
    )
    valid, reason = validate_candidate(candidate, has_farm_id=True)
    assert valid is True
