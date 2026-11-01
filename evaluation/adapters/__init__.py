"""
Evaluation Adapters Package (v2.1).
Exposes `RagasAdapterV21`, `JudgeConfig`, and `inspect_ragas_installation`.
"""

from evaluation.adapters.ragas_adapter import (
    JudgeConfig,
    RagasAdapterV21,
    inspect_ragas_installation,
)

__all__ = [
    "JudgeConfig",
    "RagasAdapterV21",
    "inspect_ragas_installation",
]

