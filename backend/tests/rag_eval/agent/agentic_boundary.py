"""
Agentic boundary checker for RAG evaluation.
Determines if a query strictly falls within the RAG boundary or requires
external tools (weather, sensors, models).
"""

from typing import List

from tests.rag_eval.eval_models import BoundaryReport, EvalTestCase, QueryType


class AgenticBoundaryChecker:
    """Verifies that queries are routed to the correct agent capabilities."""

    def check(self, test_case: EvalTestCase) -> BoundaryReport:
        """
        Check if the test case is correctly categorized regarding tool usage.

        Args:
            test_case: The evaluation test case.

        Returns:
            BoundaryReport with boundary assessment.
        """
        is_tool_req = test_case.query_type == QueryType.TOOL_REQUIRED
        req_tools = test_case.requires_tools
        
        is_pure_rag = not is_tool_req and not req_tools
        requires_realtime = False
        notes = []

        # Heuristic checks based on query text
        query_lower = test_case.query.lower()
        
        if any(w in query_lower for w in ["hiện tại", "hôm nay", "thời tiết", "đang"]):
            requires_realtime = True
            if not is_tool_req:
                notes.append("Query asks for real-time data but is not marked as TOOL_REQUIRED.")

        if any(w in query_lower for w in ["dự báo", "tương lai", "ngày mai"]):
            requires_realtime = True
            if not is_tool_req:
                notes.append("Query asks for forecast but is not marked as TOOL_REQUIRED.")

        if is_tool_req and not req_tools:
            notes.append("Query is TOOL_REQUIRED but no specific tools are listed.")

        return BoundaryReport(
            query_id=test_case.id,
            required_capabilities=req_tools,
            is_pure_rag=is_pure_rag,
            requires_realtime_data=requires_realtime,
            boundary_notes="; ".join(notes) if notes else "OK",
        )
