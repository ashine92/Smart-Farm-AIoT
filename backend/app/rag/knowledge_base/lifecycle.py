from typing import Dict, Any, List
from pathlib import Path

class KnowledgeBaseLifecycle:
    # State transition mapping: Current State -> Allowed Next States
    # Note: FAILED can be transitioned from any state
    TRANSITIONS = {
        "INGESTED": ["EXTRACTED", "FAILED"],
        "EXTRACTED": ["NORMALIZED", "FAILED"],
        "NORMALIZED": ["VALIDATED", "FAILED"],
        "VALIDATED": ["CURATED", "REVIEW_REQUIRED", "FAILED"],
        "REVIEW_REQUIRED": ["CURATED", "FAILED"], # Must be explicitly approved
        "CURATED": ["CHUNKED", "FAILED"],
        "CHUNKED": ["INDEXED", "FAILED"],
        "INDEXED": ["FAILED"],
        "FAILED": ["EXTRACTED", "NORMALIZED", "VALIDATED", "CURATED", "CHUNKED", "INDEXED"] # Retry logic
    }
    
    @staticmethod
    def can_transition(current_status: str, next_status: str) -> bool:
        if current_status not in KnowledgeBaseLifecycle.TRANSITIONS:
            return False
        return next_status in KnowledgeBaseLifecycle.TRANSITIONS[current_status]
        
    @staticmethod
    def assert_transition(current_status: str, next_status: str):
        if not KnowledgeBaseLifecycle.can_transition(current_status, next_status):
            raise ValueError(f"Invalid state transition: {current_status} -> {next_status}")
