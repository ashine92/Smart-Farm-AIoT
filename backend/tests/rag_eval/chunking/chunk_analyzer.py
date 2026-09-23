"""
Analyzes retrieved chunks for potential quality anomalies (length, formatting).
Uses cautious language (possible anomaly) rather than definitive errors.
"""

from typing import List

from tests.rag_eval.eval_models import (
    ChunkAnomaly,
    ChunkAnomalySeverity,
    RetrievedChunkEval,
)


class ChunkAnalyzer:
    """Detects potential quality issues in chunked text."""

    def analyze(self, chunks: List[RetrievedChunkEval]) -> List[ChunkAnomaly]:
        """
        Scan chunks for potential length, truncation, or structural anomalies.

        Args:
            chunks: List of retrieved chunks.

        Returns:
            List of detected ChunkAnomaly objects.
        """
        anomalies: List[ChunkAnomaly] = []

        for chunk in chunks:
            text = chunk.text_preview.strip()
            if not text:
                continue

            # 1. Short chunk (too little context)
            if len(text) < 50:
                anomalies.append(ChunkAnomaly(
                    chunk_id=chunk.chunk_id,
                    anomaly_type="short_chunk",
                    description=f"Chunk is unusually short ({len(text)} chars). May lack sufficient context.",
                    severity=ChunkAnomalySeverity.INFO,
                ))

            # 2. Long chunk (might cause lost-in-the-middle)
            elif len(text) > 2000:
                anomalies.append(ChunkAnomaly(
                    chunk_id=chunk.chunk_id,
                    anomaly_type="long_chunk",
                    description=f"Chunk is unusually long ({len(text)} chars). May reduce retrieval precision.",
                    severity=ChunkAnomalySeverity.INFO,
                ))

            # 3. Possible truncation (ends mid-sentence)
            if len(text) > 50 and not text[-1] in {'.', '!', '?', ':', '"', "'", '”'}:
                # If it doesn't end with typical punctuation and isn't obviously a list item or table row
                if not text.endswith('|') and not text.split('\n')[-1].strip().startswith('-'):
                    anomalies.append(ChunkAnomaly(
                        chunk_id=chunk.chunk_id,
                        anomaly_type="possible_truncation",
                        description="Chunk ends abruptly without terminal punctuation. Possible semantic split issue.",
                        severity=ChunkAnomalySeverity.WARNING,
                    ))

            # 4. Header only (contains heading but body is empty or too short)
            if "###" in text and len(text.split("###", 1)[-1].strip()) < 30:
                anomalies.append(ChunkAnomaly(
                    chunk_id=chunk.chunk_id,
                    anomaly_type="header_only",
                    description="Chunk appears to consist mostly of a heading with minimal body text.",
                    severity=ChunkAnomalySeverity.WARNING,
                ))

            # 5. Multi-topic (contains multiple subheadings)
            if text.count("###") >= 3 or text.count("\n- ") >= 10:
                anomalies.append(ChunkAnomaly(
                    chunk_id=chunk.chunk_id,
                    anomaly_type="multi_topic",
                    description="Chunk contains multiple headings or long lists. Might lack focus.",
                    severity=ChunkAnomalySeverity.INFO,
                ))

        # 6. Near duplicates across the retrieved set
        for i in range(len(chunks)):
            for j in range(i + 1, len(chunks)):
                a, b = chunks[i].text_preview, chunks[j].text_preview
                # Simple Jaccard similarity approximation
                a_words = set(a.lower().split())
                b_words = set(b.lower().split())
                if a_words and b_words:
                    intersection = len(a_words & b_words)
                    union = len(a_words | b_words)
                    jaccard = intersection / union if union > 0 else 0
                    
                    if jaccard > 0.8:
                        anomalies.append(ChunkAnomaly(
                            chunk_id=chunks[i].chunk_id,
                            anomaly_type="near_duplicate",
                            description=f"Chunk is highly similar (Jaccard {jaccard:.2f}) to {chunks[j].chunk_id}.",
                            severity=ChunkAnomalySeverity.WARNING,
                        ))

        return anomalies
