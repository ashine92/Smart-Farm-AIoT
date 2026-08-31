import re
from typing import Dict, Any, List

class StructureValidator:
    @staticmethod
    def validate(raw_text: str, normalized_text: str) -> Dict[str, Any]:
        """
        Validates page markers, table integrity, and heading hierarchy.
        """
        page_pattern = re.compile(r'<!--\s*page:\s*(\d+)\s*-->', re.IGNORECASE)
        
        raw_pages = page_pattern.findall(raw_text)
        norm_pages = page_pattern.findall(normalized_text)
        
        warnings = []
        
        if len(raw_pages) != len(norm_pages):
            warnings.append({
                "type": "PAGE_PROVENANCE_LOSS",
                "severity": "ERROR",
                "message": f"Lost {len(raw_pages) - len(norm_pages)} page markers during normalization."
            })
            
        # Basic Table check (just count tables to ensure they didn't disappear)
        table_pattern = re.compile(r'^\s*\|.*\|', re.MULTILINE)
        raw_tables_lines = len(table_pattern.findall(raw_text))
        norm_tables_lines = len(table_pattern.findall(normalized_text))
        
        if raw_tables_lines != norm_tables_lines:
            warnings.append({
                "type": "TABLE_INTEGRITY_WARNING",
                "severity": "WARNING",
                "message": "Table row count changed during normalization."
            })
            
        # Basic Heading check
        heading_pattern = re.compile(r'^#{1,6}\s+.*$', re.MULTILINE)
        raw_headings = len(heading_pattern.findall(raw_text))
        norm_headings = len(heading_pattern.findall(normalized_text))
        
        # We expect norm_headings to potentially be higher if we repaired malformed ones,
        # but if it's much lower, something is wrong.
        if norm_headings < raw_headings:
            warnings.append({
                "type": "HEADING_LOSS",
                "severity": "WARNING",
                "message": "Fewer valid Markdown headings in normalized text than raw text."
            })
            
        return {
            "provenance": {
                "page_markers_detected": len(raw_pages),
                "page_markers_preserved": len(norm_pages),
                "missing_page_information": len(raw_pages) - len(norm_pages)
            },
            "structure_warnings": warnings
        }
