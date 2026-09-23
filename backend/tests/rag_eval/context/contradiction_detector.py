"""
Contradiction detector for retrieved context.
Extends the regex-based conflict detection from EvidenceAggregator
for evaluation purposes (pH, Brix, temperature ranges).
"""

import re
from typing import List


# Domain-specific numerical parameter patterns
_PH_REGEX = re.compile(
    r"pH\s*(?:đất|nước)?\s*(?:từ|là|:)?\s*([\d\.]+)\s*(?:-|đến|–)\s*([\d\.]+)",
    re.IGNORECASE,
)
_BRIX_REGEX = re.compile(
    r"(?:độ\s*)?Brix\s*(?:đạt|từ|>|<|>=|<=)?\s*([\d\.]+)\s*(?:-|đến)?\s*([\d\.]+)?",
    re.IGNORECASE,
)
_TEMP_REGEX = re.compile(
    r"nhiệt\s*độ\s*(?:từ|là|:)?\s*([\d\.]+)\s*(?:-|đến|–)\s*([\d\.]+)\s*(?:°?\s*C|o\s*C)",
    re.IGNORECASE,
)
_DOSE_REGEX = re.compile(
    r"(?:liều\s*lượng|lượng\s*bón)\s*(?:từ|:)?\s*([\d\.]+)\s*(?:-|đến)?\s*([\d\.]+)?\s*(?:kg|g|ml|lít|tấn)",
    re.IGNORECASE,
)


class ContradictionDetector:
    """Detects conflicting quantitative information across retrieved chunks."""

    PARAMETER_PATTERNS = {
        "pH": (_PH_REGEX, 0.8),
        "Brix": (_BRIX_REGEX, 2.0),
        "Nhiệt độ": (_TEMP_REGEX, 5.0),
        "Liều lượng": (_DOSE_REGEX, None),  # Dynamic threshold
    }

    def detect(self, chunk_texts: List[str]) -> List[str]:
        """
        Scan chunk texts for contradictory quantitative values.

        Args:
            chunk_texts: List of chunk text contents.

        Returns:
            List of contradiction description strings.
        """
        contradictions: List[str] = []
        observations = {param: [] for param in self.PARAMETER_PATTERNS}

        for idx, text in enumerate(chunk_texts):
            for param_name, (pattern, _) in self.PARAMETER_PATTERNS.items():
                for match in pattern.finditer(text):
                    try:
                        low = float(match.group(1))
                        high_str = match.group(2) if match.lastindex >= 2 else None
                        high = float(high_str) if high_str else low
                        observations[param_name].append({
                            "low": low,
                            "high": high,
                            "chunk_index": idx,
                            "context": text[max(0, match.start() - 30): match.end() + 30],
                        })
                    except (ValueError, TypeError, IndexError):
                        continue

        # Compare pairs for each parameter
        for param_name, obs_list in observations.items():
            _, threshold = self.PARAMETER_PATTERNS[param_name]
            for i in range(len(obs_list)):
                for j in range(i + 1, len(obs_list)):
                    a, b = obs_list[i], obs_list[j]
                    diff = abs(a["low"] - b["low"]) + abs(a["high"] - b["high"])

                    # Dynamic threshold for doses (50% relative difference)
                    if threshold is None:
                        avg_val = (a["low"] + b["low"]) / 2
                        effective_threshold = max(avg_val * 0.5, 1.0)
                    else:
                        effective_threshold = threshold

                    if diff > effective_threshold:
                        contradictions.append(
                            f"Possible {param_name} contradiction: "
                            f"chunk {a['chunk_index']} reports {a['low']}-{a['high']} "
                            f"vs chunk {b['chunk_index']} reports {b['low']}-{b['high']} "
                            f"(Δ={diff:.2f}, threshold={effective_threshold:.2f})"
                        )

        return contradictions
