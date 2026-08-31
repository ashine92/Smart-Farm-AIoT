import re
from .tracker import ChangeTracker

class VietnameseNormalizer:
    def __init__(self):
        # A lightweight set of valid Vietnamese syllables (simplified for POC)
        # In a real production system, use a full Vietnamese dictionary/lexicon.
        self.valid_syllables = {
            "kỹ", "thuật", "mục", "tiêu", "thời", "kỳ", "kinh", "tế", "năng", "suất", 
            "quyết", "định", "nông", "nghiệp", "cây", "dứa", "kiến", "thiết", "cơ", "bản"
        }
        # Common extraction artifacts: standalone single character + space + diacritic or similar
        self.suspicious_pattern = re.compile(r'\b([A-Za-zĐđĂăÂâÊêÔôƠơƯư])\s+([A-Za-zĐđĂăÂâÊêÔôƠơƯư]*[áàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ]+[A-Za-zĐđĂăÂâÊêÔôƠơƯư]*)\b', re.IGNORECASE)

    def calculate_confidence(self, token_before: str, token_after: str) -> float:
        """
        Calculate confidence for joining a broken Vietnamese token.
        """
        token_after_lower = token_after.lower()
        
        # Exact match in lexicon
        if token_after_lower in self.valid_syllables:
            return 0.95
            
        # If it looks like a valid Vietnamese syllable (heuristic)
        # e.g., starts with a consonant, has a vowel with diacritic
        vowels = set("aeiouyáàảãạăắằẳẵặâấầẩẫậéèẻẽẹêếềểễệíìỉĩịóòỏõọôốồổỗộơớờởỡợúùủũụưứừửữựýỳỷỹỵ")
        if any(v in token_after_lower for v in vowels):
            # If the original had a space after a single letter, it's highly suspicious (e.g. "K ỹ", "M ụ")
            if len(token_before.split(" ")[0]) == 1:
                return 0.90
            
            # Less certain
            return 0.75
            
        return 0.50

    def normalize(self, text: str, tracker: ChangeTracker, min_confidence: float = 0.90) -> str:
        """
        Repairs broken Vietnamese character spacing.
        """
        result = text
        
        # Iterate over matches
        # Note: we need to handle overlapping or repeated matches carefully.
        # A safe approach is to find all, evaluate, and replace individually.
        
        # For simplicity, we split into words/tokens and check adjacent pairs, 
        # or use regex to find specific broken patterns.
        
        # E.g., "K ỹ thuật" -> "K ỹ" -> "Kỹ"
        def replacer(match):
            original = match.group(0)
            p1 = match.group(1)
            p2 = match.group(2)
            joined = p1 + p2
            
            confidence = self.calculate_confidence(original, joined)
            
            if confidence >= min_confidence:
                tracker.add_change(
                    change_type="VIETNAMESE_SPACING_REPAIR",
                    before=original,
                    after=joined,
                    rule="VIETNAMESE_CHAR_SPACING",
                    confidence=confidence,
                    action="APPLIED"
                )
                return joined
            elif confidence >= 0.70:
                tracker.add_change(
                    change_type="VIETNAMESE_SPACING_REPAIR",
                    before=original,
                    after=joined,
                    rule="VIETNAMESE_CHAR_SPACING",
                    confidence=confidence,
                    severity="WARNING",
                    action="NOT_APPLIED"
                )
                return original
            else:
                return original

        # Apply the regex multiple times to catch cascading spaces if needed, 
        # but usually one pass is enough for "K ỹ"
        result = self.suspicious_pattern.sub(replacer, result)
        
        return result
