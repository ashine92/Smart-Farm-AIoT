"""
Error taxonomy classifier for RAG pipeline evaluation.
Classifies errors into RETRIEVAL_ERROR, GENERATION_ERROR, TOOL_ERROR,
DECISION_ERROR, BOTH, or NO_ERROR based on metrics and context reports.
"""

from typing import Optional

from tests.rag_eval.eval_models import (
    AnswerReport,
    ContextSufficiency,
    ErrorClass,
    QueryEvalResult,
)


class ErrorClassifier:
    """Classifies the primary source of error for a given query evaluation."""

    def classify(
        self,
        query_result: QueryEvalResult,
    ) -> ErrorClass:
        """
        Classify the error based on retrieval and generation metrics.

        Args:
            query_result: The query evaluation result object.

        Returns:
            The determined ErrorClass.
        """
        is_tool_req = query_result.test_case.is_tool_required
        
        # Determine retrieval success
        # We consider retrieval successful if Recall@5 > 0 OR Context is sufficient
        recall_at_5 = query_result.recall.get(5, 0.0)
        retrieval_success = (
            recall_at_5 > 0.0 or 
            query_result.context_report.sufficiency in (
                ContextSufficiency.SUFFICIENT, ContextSufficiency.PARTIALLY_SUFFICIENT
            )
        )

        # In Retrieval-only mode, we don't have generation metrics
        if query_result.answer_report is None:
            if is_tool_req:
                return ErrorClass.NO_ERROR  # Retrieval eval doesn't cover tools
            return ErrorClass.NO_ERROR if retrieval_success else ErrorClass.RETRIEVAL_ERROR

        # Agent mode: We have generation metrics
        ans_report: AnswerReport = query_result.answer_report
        
        # Generation success heuristic
        generation_success = (
            ans_report.faithfulness >= 0.8 and
            ans_report.completeness >= 0.8 and
            not ans_report.hallucination_detected
        )

        # Tool required logic
        if is_tool_req:
            # If answer is irrelevant/incomplete for a tool query, and it's not a retrieval task
            if not generation_success:
                # We can't definitively tell if it was decision or tool without deep trace inspection,
                # but we can guess based on traces if we had them. For now, default to TOOL_ERROR.
                # In a full implementation, you'd check if the agent called the right tool (DECISION)
                # and if the tool returned data (TOOL).
                return ErrorClass.TOOL_ERROR
            return ErrorClass.NO_ERROR

        # Standard RAG logic
        if not retrieval_success and not generation_success:
            return ErrorClass.BOTH
        elif not retrieval_success and generation_success:
            # Answered correctly despite poor retrieval (perhaps hallucinated correctly or memorized)
            return ErrorClass.RETRIEVAL_ERROR 
        elif retrieval_success and not generation_success:
            return ErrorClass.GENERATION_ERROR
        
        return ErrorClass.NO_ERROR
