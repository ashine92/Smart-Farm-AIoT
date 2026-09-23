"""
Generation answer evaluator for agent mode.
Evaluates faithfulness and hallucination using heuristic text matching.
(Can be extended to use an LLM-as-a-judge if needed later).
"""

import re
from typing import List, Optional

from tests.rag_eval.eval_models import AnswerReport
from tests.rag_eval.context.context_evaluator import _normalize_vietnamese, _keyword_overlap


class AnswerEvaluator:
    """Evaluates the final generated answer against the retrieved context."""

    def evaluate(
        self,
        query: str,
        answer: str,
        context_texts: List[str],
        expected_information: List[str],
    ) -> AnswerReport:
        """
        Evaluate faithfulness, completeness, and hallucination.

        Args:
            query: The user query.
            answer: The generated answer from the agent.
            context_texts: List of strings representing retrieved context.
            expected_information: List of expected information items.

        Returns:
            AnswerReport with metrics.
        """
        if not answer.strip():
            return AnswerReport()

        answer_norm = _normalize_vietnamese(answer)
        full_context = " ".join(context_texts)
        
        # 1. Completeness (Coverage of expected info in the answer)
        covered = 0
        for info in expected_information:
            if _keyword_overlap(info, answer) >= 0.45:
                covered += 1
        
        completeness = covered / len(expected_information) if expected_information else 1.0

        # 2. Faithfulness & Hallucination
        # Split answer into sentences (rough heuristic for Vietnamese)
        sentences = [s.strip() for s in re.split(r'[.!?\n]', answer_norm) if len(s.strip()) > 15]
        
        supported_sentences = 0
        hallucination_evidence = []
        
        if not sentences:
            faithfulness = 1.0
        else:
            for sentence in sentences:
                # Does this sentence have keyword overlap with the context?
                overlap = _keyword_overlap(sentence, full_context)
                if overlap > 0.3:  # Lower threshold for sentence-to-document match
                    supported_sentences += 1
                else:
                    # Potential hallucination - sentence not supported by context
                    # Ignore common conversational filler
                    if not any(filler in sentence for filler in ["xin chào", "cảm ơn", "như vậy", "tóm lại", "vui lòng"]):
                        hallucination_evidence.append(sentence)

            faithfulness = supported_sentences / len(sentences)

        # If answer is just a conversational response with no factual claims, faithfulness is 1.0
        if len(sentences) == 0:
             faithfulness = 1.0
             
        hallucination_detected = len(hallucination_evidence) > 0 and faithfulness < 0.7

        # 3. Relevance (Does it look like it answers the query?)
        # Simple heuristic: overlap between query terms and answer
        relevance = _keyword_overlap(query, answer)

        return AnswerReport(
            faithfulness=round(faithfulness, 4),
            relevance=round(relevance, 4),
            completeness=round(completeness, 4),
            hallucination_detected=hallucination_detected,
            hallucination_evidence=hallucination_evidence[:3],  # Keep top 3
        )
