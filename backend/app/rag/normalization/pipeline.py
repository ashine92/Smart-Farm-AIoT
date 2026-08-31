from typing import Dict, Any, Tuple
import re

from .tracker import ChangeTracker
from .unicode import UnicodeNormalizer
from .whitespace import WhitespaceNormalizer
from .token_protection import TokenProtector
from .vietnamese import VietnameseNormalizer
from .markdown import MarkdownNormalizer

class DocumentNormalizationPipeline:
    def __init__(self):
        self.unicode_norm = UnicodeNormalizer()
        self.whitespace_norm = WhitespaceNormalizer()
        self.vietnamese_norm = VietnameseNormalizer()
        self.markdown_norm = MarkdownNormalizer()
        
    def run(self, raw_text: str, min_confidence: float = 0.90) -> Tuple[str, ChangeTracker]:
        tracker = ChangeTracker()
        
        # Split document into page blocks to track provenance
        # The page marker is usually like <!-- page: 12 -->
        page_pattern = re.compile(r'(<!--\s*page:\s*(\d+)\s*-->)', re.IGNORECASE)
        
        parts = page_pattern.split(raw_text)
        # parts will be [text_before_first_page, marker_1, page_num_1, text_1, marker_2, page_num_2, text_2, ...]
        
        normalized_parts = []
        current_page = None
        
        # Helper to process a block of text
        def process_block(text_block: str, page: int = None) -> str:
            if not text_block:
                return text_block
                
            tracker.set_context(page=page)
            
            # 1. Unicode Normalization
            text = self.unicode_norm.normalize(text_block, tracker)
            
            # 2. Token Protection
            protector = TokenProtector()
            text = protector.protect(text)
            
            # 3. Whitespace Normalization
            text = self.whitespace_norm.normalize(text, tracker)
            
            # 4. Vietnamese Character-Spacing Repair
            text = self.vietnamese_norm.normalize(text, tracker, min_confidence=min_confidence)
            
            # 5. Markdown Structure Normalization
            text = self.markdown_norm.normalize(text, tracker)
            
            # Restore protected tokens
            text = protector.restore(text)
            
            return text

        if len(parts) == 1:
            # No page markers found
            normalized_parts.append(process_block(parts[0]))
        else:
            # Process text before first page marker
            normalized_parts.append(process_block(parts[0]))
            
            # Process each page marker and its subsequent text
            for i in range(1, len(parts), 3):
                marker = parts[i]
                page_num = int(parts[i+1])
                text_block = parts[i+2]
                
                # Preserve the marker exactly
                normalized_parts.append(marker)
                
                # Process the text belonging to this page
                normalized_parts.append(process_block(text_block, page=page_num))
                
        # Final joined text
        final_text = "".join(normalized_parts)
        
        # Reset tracker context
        tracker.set_context(page=None)
        
        return final_text, tracker
