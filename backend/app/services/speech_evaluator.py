"""
Vietnamese Speech-to-Text Evaluation Engine (WS-04).
Implements standardized Word Error Rate (WER), Character Error Rate (CER),
Intent Accuracy, and Entity Recognition metrics with Vietnamese Unicode normalization.
"""

import re
import unicodedata
from typing import Dict, List, Any, Tuple


class VietnameseSpeechEvaluator:
    """Evaluates transcription accuracy against ground truth utterances."""

    @staticmethod
    def normalize_vietnamese_text(text: str) -> str:
        """
        Normalizes Vietnamese text for objective acoustic and linguistic scoring.
        - Decomposes & recomposes Unicode (NFC)
        - Lowercases
        - Removes punctuation and extra whitespace
        - Standardizes common technical number representations
        """
        if not text:
            return ""
        # NFC standard composition
        text = unicodedata.normalize("NFC", text.strip().lower())
        # Replace hyphens in compound words or codes: N-P-K -> n p k, FAO-56 -> fao 56
        text = text.replace("-", " ")
        # Remove punctuation marks
        text = re.sub(r"[^\w\s\d]", " ", text)
        # Collapse multiple spaces
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @staticmethod
    def calculate_levenshtein_distance(ref_tokens: List[str], hyp_tokens: List[str]) -> int:
        """Computes minimum edit distance (Levenshtein) between reference and hypothesis token sequences."""
        n = len(ref_tokens)
        m = len(hyp_tokens)

        dp = [[0] * (m + 1) for _ in range(n + 1)]
        for i in range(n + 1):
            dp[i][0] = i
        for j in range(m + 1):
            dp[0][j] = j

        for i in range(1, n + 1):
            for j in range(1, m + 1):
                if ref_tokens[i - 1] == hyp_tokens[j - 1]:
                    dp[i][j] = dp[i - 1][j - 1]
                else:
                    dp[i][j] = min(
                        dp[i - 1][j] + 1,      # Deletion
                        dp[i][j - 1] + 1,      # Insertion
                        dp[i - 1][j - 1] + 1,  # Substitution
                    )
        return dp[n][m]

    @classmethod
    def calculate_wer(cls, reference: str, hypothesis: str) -> float:
        """Computes Word Error Rate (WER = EditDistance / ReferenceWords)."""
        ref_norm = cls.normalize_vietnamese_text(reference)
        hyp_norm = cls.normalize_vietnamese_text(hypothesis)

        ref_words = ref_norm.split()
        hyp_words = hyp_norm.split()

        if not ref_words:
            return 0.0 if not hyp_words else 1.0

        dist = cls.calculate_levenshtein_distance(ref_words, hyp_words)
        return min(dist / len(ref_words), 1.0)

    @classmethod
    def calculate_cer(cls, reference: str, hypothesis: str) -> float:
        """Computes Character Error Rate (CER = EditDistance / ReferenceCharacters)."""
        ref_norm = cls.normalize_vietnamese_text(reference).replace(" ", "")
        hyp_norm = cls.normalize_vietnamese_text(hypothesis).replace(" ", "")

        ref_chars = list(ref_norm)
        hyp_chars = list(hyp_norm)

        if not ref_chars:
            return 0.0 if not hyp_chars else 1.0

        dist = cls.calculate_levenshtein_distance(ref_chars, hyp_chars)
        return min(dist / len(ref_chars), 1.0)

    @classmethod
    def evaluate_intent_and_entities(
        cls,
        expected_intent: str,
        predicted_intent: str,
        expected_entities: List[str],
        hypothesis: str,
    ) -> Tuple[bool, float]:
        """
        Calculates Intent match and Entity Recall on hypothesis transcript.
        Returns: (intent_match_bool, entity_recall_ratio)
        """
        intent_match = expected_intent.strip().upper() == predicted_intent.strip().upper()

        if not expected_entities:
            return intent_match, 1.0

        hyp_norm = cls.normalize_vietnamese_text(hypothesis)
        found_entities = 0
        for ent in expected_entities:
            ent_norm = cls.normalize_vietnamese_text(ent)
            if ent_norm in hyp_norm:
                found_entities += 1

        entity_recall = found_entities / len(expected_entities)
        return intent_match, entity_recall
