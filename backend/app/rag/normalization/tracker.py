import uuid
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field, asdict

@dataclass
class NormalizationChange:
    change_type: str
    before: str
    after: str
    rule: str
    confidence: float
    severity: str = "INFO"
    page: Optional[int] = None
    section: Optional[str] = None
    context_before: Optional[str] = None
    context_after: Optional[str] = None
    action: str = "APPLIED"  # Can be "APPLIED", "NOT_APPLIED" (for low/medium confidence)
    change_id: str = field(default_factory=lambda: f"chg-{uuid.uuid4().hex[:8]}")

class ChangeTracker:
    def __init__(self):
        self.changes: List[NormalizationChange] = []
        self._current_page: Optional[int] = None
        self._current_section: Optional[str] = None
        
    def set_context(self, page: Optional[int] = None, section: Optional[str] = None):
        if page is not None:
            self._current_page = page
        if section is not None:
            self._current_section = section
            
    def get_current_page(self) -> Optional[int]:
        return self._current_page
        
    def add_change(
        self,
        change_type: str,
        before: str,
        after: str,
        rule: str,
        confidence: float,
        severity: str = "INFO",
        context_before: Optional[str] = None,
        context_after: Optional[str] = None,
        action: str = "APPLIED",
        page: Optional[int] = None,
        section: Optional[str] = None
    ):
        change = NormalizationChange(
            change_type=change_type,
            before=before,
            after=after,
            rule=rule,
            confidence=confidence,
            severity=severity,
            context_before=context_before,
            context_after=context_after,
            action=action,
            page=page if page is not None else self._current_page,
            section=section if section is not None else self._current_section
        )
        self.changes.append(change)
        
    def get_logs(self) -> List[Dict[str, Any]]:
        return [asdict(c) for c in self.changes]
        
    def get_statistics(self) -> Dict[str, Any]:
        stats = {
            "total_changes": 0,
            "auto_repairs": 0,
            "not_applied": 0,
            "unicode_changes": 0,
            "whitespace_changes": 0,
            "vietnamese_spacing_repairs": 0,
            "markdown_repairs": 0,
            "header_footer_removals": 0
        }
        
        for c in self.changes:
            stats["total_changes"] += 1
            if c.action == "APPLIED":
                stats["auto_repairs"] += 1
            else:
                stats["not_applied"] += 1
                
            if c.change_type == "UNICODE_NORMALIZATION":
                stats["unicode_changes"] += 1
            elif c.change_type == "WHITESPACE_NORMALIZATION":
                stats["whitespace_changes"] += 1
            elif c.change_type == "VIETNAMESE_SPACING_REPAIR":
                stats["vietnamese_spacing_repairs"] += 1
            elif c.change_type == "MARKDOWN_HEADING_REPAIR":
                stats["markdown_repairs"] += 1
            elif c.change_type == "HEADER_FOOTER_REMOVAL":
                stats["header_footer_removals"] += 1
                
        return stats
