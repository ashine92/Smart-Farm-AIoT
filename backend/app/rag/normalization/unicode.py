import unicodedata
import re
from .tracker import ChangeTracker

class UnicodeNormalizer:
    @staticmethod
    def normalize(text: str, tracker: ChangeTracker) -> str:
        """
        Normalize Unicode to NFC.
        Logs any suspicious characters or malformed UTF-8.
        """
        # Check for replacement characters \ufffd
        if "\ufffd" in text:
            tracker.add_change(
                change_type="UNICODE_NORMALIZATION",
                before="\ufffd",
                after="",
                rule="REPLACEMENT_CHARACTER",
                confidence=1.0,
                severity="WARNING",
                action="NOT_APPLIED" # We don't remove them automatically, just warn
            )
            
        normalized = unicodedata.normalize("NFC", text)
        if normalized != text:
            tracker.add_change(
                change_type="UNICODE_NORMALIZATION",
                before="<non-NFC text>",
                after="<NFC text>",
                rule="NFC_CONVERSION",
                confidence=1.0
            )
            
        return normalized
