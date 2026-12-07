"""
Policies for Agent Memory validation, deduplication, and lifecycle.
"""

from app.memory.schemas import MemoryCandidate


# ---------------------------------------------------------------------------
# Scope Invariants
# ---------------------------------------------------------------------------

USER_GLOBAL_PREFIXES = [
    "user.preference.",
    "user.profile.",
]

FARM_SCOPED_PREFIXES = [
    "farm.",
    "crop.",
]

def validate_scope(subject: str, has_farm_id: bool) -> tuple[bool, str]:
    """
    Enforce invariants for farm_id based on subject namespace.
    Returns (is_valid, error_reason).
    """
    # 1. user.* must be global (farm_id = NULL)
    for prefix in USER_GLOBAL_PREFIXES:
        if subject.startswith(prefix):
            if has_farm_id:
                return False, f"Subject '{subject}' must be user-global (farm_id=NULL)"
            return True, ""

    # 2. farm.* and crop.* must be farm-scoped (farm_id != NULL)
    for prefix in FARM_SCOPED_PREFIXES:
        if subject.startswith(prefix):
            if not has_farm_id:
                return False, f"Subject '{subject}' must be farm-scoped (farm_id required)"
            return True, ""

    # 3. event.* must not be ambiguous (enforce explicit scoping)
    # If the event is about a farm, it must have farm_id. 
    # If it's about the user, it should probably be user-global.
    # We will enforce that event.* requires farm_id unless it's explicitly user-level,
    # but to prevent ambiguity, let's just require farm_id for now unless the subject 
    # is specifically 'event.user.*'.
    if subject.startswith("event."):
        if subject.startswith("event.user."):
            if has_farm_id:
                return False, f"Subject '{subject}' must be user-global (farm_id=NULL)"
        else:
            if not has_farm_id:
                return False, f"Subject '{subject}' must be farm-scoped (farm_id required)"
        return True, ""

    # Default fallback: safe to allow either, but strict mode might want to reject unknown.
    return True, ""


# ---------------------------------------------------------------------------
# Cardinality (Single vs Multi)
# ---------------------------------------------------------------------------

SINGLE_VALUE_PREFIXES = [
    "farm.greenhouse.",
    "farm.area.",
    "crop.growth_stage",
    "crop.variety",
    "user.profile.",
]

MULTI_VALUE_PREFIXES = [
    "user.preference.notification.channels",
    "event.",
]

def is_single_value_subject(subject: str) -> bool:
    """Determine if a subject should have at most one active memory."""
    for prefix in SINGLE_VALUE_PREFIXES:
        if subject.startswith(prefix):
            return True
    for prefix in MULTI_VALUE_PREFIXES:
        if subject.startswith(prefix):
            return False
    # Default to single-valued for safety
    return True


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def validate_candidate(
    candidate: MemoryCandidate,
    has_farm_id: bool,
    min_confidence: float = 0.7,
) -> tuple[bool, str]:
    """
    Validate a candidate against rules and thresholds.
    Returns (is_valid, rejection_reason).
    """
    if candidate.confidence < min_confidence:
        return False, f"confidence {candidate.confidence} < threshold {min_confidence}"
    
    if not candidate.content or not candidate.content.strip():
        return False, "empty content"
    
    if len(candidate.content) < 3:
        return False, "content too short"

    # Enforce scope invariants
    is_scope_valid, scope_reason = validate_scope(candidate.subject, has_farm_id)
    if not is_scope_valid:
        return False, scope_reason

    return True, ""


def should_extract(user_message: str, assistant_response: str) -> bool:
    """
    Quick heuristic to skip memory extraction for trivial messages or fallback/error replies.
    Reduces unnecessary background LLM calls that contend for CPU slots on Ollama.
    """
    msg = (user_message or "").strip()
    resp = (assistant_response or "").strip()

    # Too short
    if len(msg.split()) < 3:
        return False

    # Common trivial greetings / acknowledgments
    trivial_patterns = {
        "xin chào", "chào bạn", "hi", "hello",
        "cảm ơn", "thank you", "ok", "được rồi", "hiểu rồi",
    }
    if msg.lower() in trivial_patterns:
        return False

    # Skip failed, clarification, or out-of-domain fallback responses
    fallback_markers = (
        "Mình chưa xử lý được yêu cầu tra cứu lúc này",
        "Bạn muốn tìm hiểu hoặc kiểm tra vấn đề gì trong nông nghiệp",
        "Mình là trợ lý chuyên về nông nghiệp và vận hành nông trại, nên chưa hỗ trợ câu hỏi này",
        "Đã hoàn thành xử lý nhưng hệ thống không nhận được nội dung phản hồi",
        "Đã dừng suy luận theo yêu cầu",
    )
    if not resp or any(marker in resp for marker in fallback_markers):
        return False

    return True
