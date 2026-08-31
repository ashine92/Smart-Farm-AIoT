import hashlib
import re
from typing import Dict, Any, List

class DocumentSampler:
    """Samples a document deterministically for LLM processing."""
    
    def __init__(self, max_tokens: int = 2000):
        # We roughly estimate 1 token = 4 characters
        self.max_chars = max_tokens * 4
        
    def sample(self, text: str) -> Dict[str, Any]:
        """
        Extracts representative content:
        - All headers
        - Beginning (intro)
        - Middle (anchor)
        - Ending
        """
        if not text:
            return {"sample": "", "hash": "", "strategy": "empty"}
            
        if len(text) <= self.max_chars:
            content_hash = hashlib.sha256(text.encode('utf-8')).hexdigest()
            return {
                "sample": text,
                "hash": content_hash,
                "strategy": "full_document"
            }
            
        # 1. Extract headers (up to 20% of budget)
        headers = []
        header_budget = int(self.max_chars * 0.2)
        header_chars = 0
        for line in text.split('\n'):
            if line.startswith('#'):
                if header_chars + len(line) > header_budget:
                    break
                headers.append(line)
                header_chars += len(line)
                
        # 2. Extract sections (beginning, middle, end)
        remaining_budget = self.max_chars - header_chars
        section_size = remaining_budget // 3
        
        beginning = text[:section_size]
        
        middle_start = len(text) // 2 - section_size // 2
        middle = text[middle_start:middle_start + section_size]
        
        ending = text[-section_size:]
        
        # Assemble sample
        parts = []
        if headers:
            parts.append("### DOCUMENT STRUCTURE (HEADERS) ###")
            parts.append('\n'.join(headers))
            parts.append("### END STRUCTURE ###\n")
            
        parts.append("### BEGINNING ###")
        parts.append(beginning)
        
        parts.append("\n### MIDDLE ###")
        parts.append(middle)
        
        parts.append("\n### ENDING ###")
        parts.append(ending)
        
        final_sample = '\n'.join(parts)
        sample_hash = hashlib.sha256(final_sample.encode('utf-8')).hexdigest()
        
        return {
            "sample": final_sample,
            "hash": sample_hash,
            "strategy": "representative_bme_headers"
        }
