"""
Context quality evaluator for RAG evaluation.
Assesses sufficiency, relevance, information coverage, and noise ratio
of retrieved context using text matching (no LLM for core computation).
"""

import re
import unicodedata
from typing import Dict, List, Optional

from tests.rag_eval.eval_models import (
    ContextRelevance,
    ContextReport,
    ContextSufficiency,
    RetrievedChunkEval,
)


def _normalize_vietnamese(text: str) -> str:
    """Lowercase and normalize Vietnamese text for comparison."""
    text = unicodedata.normalize("NFC", text.lower().strip())
    # Remove extra whitespace
    text = re.sub(r"\s+", " ", text)
    return text


def _extract_ngrams(text: str, n: int = 2) -> set:
    """Extract character n-grams from text."""
    words = _normalize_vietnamese(text).split()
    if len(words) < n:
        return set(words)
    return {" ".join(words[i : i + n]) for i in range(len(words) - n + 1)}


def _keyword_overlap(needle: str, haystack: str) -> float:
    """
    Compute keyword overlap ratio between needle and haystack.
    Returns ratio of needle keywords found in haystack.
    """
    needle_norm = _normalize_vietnamese(needle)
    haystack_norm = _normalize_vietnamese(haystack)

    needle_words = set(needle_norm.split())
    if not needle_words:
        return 0.0

    # Direct substring match first
    if needle_norm in haystack_norm:
        return 1.0

    # Word-level overlap
    haystack_words = set(haystack_norm.split())
    overlap = needle_words & haystack_words
    word_ratio = len(overlap) / len(needle_words)

    # Bigram overlap for phrase matching
    needle_bigrams = _extract_ngrams(needle, 2)
    haystack_bigrams = _extract_ngrams(haystack, 2)
    bigram_ratio = 0.0
    if needle_bigrams:
        bigram_overlap = needle_bigrams & haystack_bigrams
        bigram_ratio = len(bigram_overlap) / len(needle_bigrams)

    # Combined score (weighted toward bigram for phrase detection)
    return max(word_ratio, bigram_ratio)


class ContextEvaluator:
    """Evaluates quality of retrieved context for answering the query."""

    COVERAGE_THRESHOLD = 0.45  # Minimum keyword overlap to count as "covered"

    def evaluate(
        self,
        query: str,
        retrieved_chunks: List[RetrievedChunkEval],
        expected_information: List[str],
        reference_answer: Optional[str] = None,
    ) -> ContextReport:
        """
        Evaluate context sufficiency, relevance, and information coverage.

        Args:
            query: The user query.
            retrieved_chunks: List of retrieved chunks with relevance annotations.
            expected_information: List of expected information items.
            reference_answer: Optional reference answer for additional comparison.

        Returns:
            ContextReport with sufficiency, relevance, coverage, and noise metrics.
        """
        if not retrieved_chunks:
            return ContextReport(
                sufficiency=ContextSufficiency.INSUFFICIENT,
                relevance=ContextRelevance.LOW,
                coverage={info: False for info in expected_information},
                coverage_ratio=0.0,
                noise_ratio=1.0,
                missing_information=list(expected_information),
            )

        # Concatenate all retrieved text
        all_text = " ".join(c.text_preview for c in retrieved_chunks)

        # 1. Information Coverage
        coverage: Dict[str, bool] = {}
        missing: List[str] = []

        for info_item in expected_information:
            overlap = _keyword_overlap(info_item, all_text)
            is_covered = overlap >= self.COVERAGE_THRESHOLD
            coverage[info_item] = is_covered
            if not is_covered:
                missing.append(info_item)

        covered_count = sum(1 for v in coverage.values() if v)
        coverage_ratio = covered_count / len(expected_information) if expected_information else 1.0

        # 2. Noise Ratio (% of chunks with no ground truth relevance)
        annotated_chunks = [c for c in retrieved_chunks if c.ground_truth_relevance is not None]
        if annotated_chunks:
            irrelevant_count = sum(
                1 for c in annotated_chunks if c.ground_truth_relevance == 0
            )
            noise_ratio = irrelevant_count / len(annotated_chunks)
        else:
            # No ground truth annotations available - cannot determine noise
            noise_ratio = 0.0

        # 3. Context Relevance
        relevant_count = sum(
            1 for c in retrieved_chunks
            if (c.ground_truth_relevance or 0) >= 2
        )
        if relevant_count >= len(retrieved_chunks) * 0.6:
            relevance = ContextRelevance.HIGH
        elif relevant_count >= len(retrieved_chunks) * 0.3:
            relevance = ContextRelevance.MEDIUM
        else:
            relevance = ContextRelevance.LOW

        # 4. Sufficiency Classification
        sufficiency = self._classify_sufficiency(
            coverage_ratio=coverage_ratio,
            noise_ratio=noise_ratio,
            has_contradictions=False,  # Set by contradiction_detector separately
        )

        return ContextReport(
            sufficiency=sufficiency,
            relevance=relevance,
            coverage=coverage,
            coverage_ratio=round(coverage_ratio, 4),
            noise_ratio=round(noise_ratio, 4),
            missing_information=missing,
        )

    def _classify_sufficiency(
        self,
        coverage_ratio: float,
        noise_ratio: float,
        has_contradictions: bool,
    ) -> ContextSufficiency:
        """Classify context sufficiency based on coverage and noise metrics."""
        if has_contradictions:
            return ContextSufficiency.CONTRADICTORY
        if coverage_ratio >= 0.8 and noise_ratio <= 0.4:
            return ContextSufficiency.SUFFICIENT
        if coverage_ratio >= 0.4:
            return ContextSufficiency.PARTIALLY_SUFFICIENT
        return ContextSufficiency.INSUFFICIENT
