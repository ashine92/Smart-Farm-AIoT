import hashlib
from typing import Dict, Any

class IntegrityValidator:
    @staticmethod
    def validate(raw_text: str, normalized_text: str) -> Dict[str, Any]:
        """
        Calculates SHA-256 hashes to verify integrity.
        """
        raw_hash = hashlib.sha256(raw_text.encode('utf-8')).hexdigest()
        normalized_hash = hashlib.sha256(normalized_text.encode('utf-8')).hexdigest()
        
        return {
            "raw_hash": f"sha256:{raw_hash}",
            "normalized_hash": f"sha256:{normalized_hash}",
            "content_changed": raw_hash != normalized_hash,
            "unexpected_data_loss": False # Will be updated by data_loss validator
        }
