import re
from typing import Dict, Any

class DataLossValidator:
    @staticmethod
    def validate(raw_text: str, normalized_text: str) -> Dict[str, Any]:
        """
        Calculates character, word, and number loss.
        """
        raw_chars = len(raw_text)
        norm_chars = len(normalized_text)
        
        raw_words = len(raw_text.split())
        norm_words = len(normalized_text.split())
        
        raw_numbers = len(re.findall(r'\d+', raw_text))
        norm_numbers = len(re.findall(r'\d+', normalized_text))
        
        char_delta_percent = ((norm_chars - raw_chars) / raw_chars * 100) if raw_chars > 0 else 0
        word_delta_percent = ((norm_words - raw_words) / raw_words * 100) if raw_words > 0 else 0
        number_delta = norm_numbers - raw_numbers
        
        unexpected_loss = False
        # If we lose more than 2% of characters, it's highly suspicious unless it was trailing spaces
        # Or if we lost numbers!
        if number_delta < 0:
            unexpected_loss = True
            
        # For words, since we are merging words (e.g. "K ỹ" -> "Kỹ"), word count decreases.
        # But if it drops by a huge amount (e.g. > 10%), it's suspicious.
        if word_delta_percent < -10.0:
            unexpected_loss = True
            
        return {
            "statistics": {
                "raw_characters": raw_chars,
                "normalized_characters": norm_chars,
                "raw_words": raw_words,
                "normalized_words": norm_words,
                "raw_numbers": raw_numbers,
                "normalized_numbers": norm_numbers
            },
            "deltas": {
                "character_delta_percent": round(char_delta_percent, 2),
                "word_delta_percent": round(word_delta_percent, 2),
                "number_delta": number_delta
            },
            "unexpected_data_loss": unexpected_loss
        }
