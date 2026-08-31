import re
from typing import List, Tuple, Callable
import uuid

class TokenProtector:
    def __init__(self):
        self.protected_tokens: List[Tuple[str, str]] = []
        
        # Regex patterns for protected tokens
        self.patterns = [
            # Legal identifiers (e.g., 75/2025/TT-BNNMT, QĐ-UBND)
            re.compile(r'\b\d{1,4}/\d{4}/[A-ZĐ]+-[A-ZĐ]+\b'),
            re.compile(r'\b\d{1,4}/QĐ-[A-ZĐ]+\b'),
            re.compile(r'\bNĐ-CP\b'),
            re.compile(r'\bQĐ-[A-Z]+\b'),
            
            # Units with numbers (e.g. 30 - 50 tấn/ha/vụ, kg/ha)
            re.compile(r'\b\d+(?:\.\d+)?(?:(?:\s*-\s*|\s*đến\s*)\d+(?:\.\d+)?)?\s*(?:tấn/ha(?:/vụ)?|kg/ha|kg N/ha|mg/L|%|°C|pH)\b', re.IGNORECASE),
            
            # Scientific names (simple heuristics, usually italicized or known lists)
            re.compile(r'\b(?:Ananas comosus)\b', re.IGNORECASE),
            
            # Cultivar names
            re.compile(r'\b(?:MD2|MD-2|Smooth Cayenne)\b', re.IGNORECASE),
            
            # URLs
            re.compile(r'https?://(?:[-\w.]|(?:%[\da-fA-F]{2}))+'),
            
            # Markdown syntax (don't break table markers, etc. though this is done via whitespace mostly)
            # We protect page markers explicitly
            re.compile(r'<!--\s*page:\s*\d+\s*-->'),
        ]

    def protect(self, text: str) -> str:
        """
        Replaces protected tokens with a UUID placeholder.
        """
        protected_text = text
        for pattern in self.patterns:
            for match in pattern.finditer(protected_text):
                token = match.group(0)
                # Check if already a placeholder
                if not token.startswith("PROTECTED_"):
                    placeholder = f"PROTECTED_{uuid.uuid4().hex}"
                    self.protected_tokens.append((placeholder, token))
                    # Replace only this specific occurrence
                    # Since we are modifying during iteration, safer to do string replacement
                    # But regex substitution with a function is cleaner
                    pass

        # Cleaner approach:
        def repl(match):
            token = match.group(0)
            placeholder = f"PROTECTED_{uuid.uuid4().hex}"
            self.protected_tokens.append((placeholder, token))
            return placeholder

        for pattern in self.patterns:
            protected_text = pattern.sub(repl, protected_text)

        return protected_text

    def restore(self, text: str) -> str:
        """
        Restores UUID placeholders back to their original tokens.
        """
        restored_text = text
        # Restore in reverse order in case of nested replacements (unlikely but safe)
        for placeholder, token in reversed(self.protected_tokens):
            restored_text = restored_text.replace(placeholder, token)
            
        self.protected_tokens = [] # Reset after restore
        return restored_text
