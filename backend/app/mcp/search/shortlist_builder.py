"""
Tool Shortlist Builder (Pre-routed Mode A & Model-Initiated Mode B).
Manages dynamic tool shortlisting, context token reduction, and ablation modes.
"""

import logging
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from app.mcp.core.context import ToolExecutionContext
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPTool
from app.mcp.search.search_service import ToolSearchService

logger = logging.getLogger(__name__)


class ToolSearchMode(str, Enum):
    PRE_ROUTED = "pre_routed"        # Mode A: Backend discovers Top-K candidates before calling LLM
    MODEL_INITIATED = "model_initiated"  # Mode B: Model calls meta-tool `tool_search`
    FULL_CATALOG = "full_catalog"    # Baseline T0: All authorized tools


class ToolShortlistBuilder:
    """Constructs dynamic tool shortlists for Agent execution."""

    def __init__(self, search_service: Optional[ToolSearchService] = None):
        self.search_service = search_service or ToolSearchService()

    def get_shortlist(
        self,
        query: str,
        context: Optional[ToolExecutionContext] = None,
        mode: ToolSearchMode = ToolSearchMode.PRE_ROUTED,
        top_k: int = 5,
        all_tools: Optional[List[MCPTool]] = None,
    ) -> Tuple[List[MCPTool], Dict[str, Any]]:
        """
        Builds the active tool list according to the specified search mode.
        """
        tools = all_tools or tool_registry.list_tools()

        # Baseline T0: Full Catalog
        if mode == ToolSearchMode.FULL_CATALOG:
            authorized = [t for t in tools if self.search_service._check_permission(t, context)]
            return authorized, {
                "mode": mode.value,
                "candidates_count": len(authorized),
                "token_savings_pct": 0.0,
                "search_latency_ms": 0.0,
            }

        # Mode A: Pre-Routed Search (BM25 + Synonyms + RBAC)
        if mode == ToolSearchMode.PRE_ROUTED:
            ranked_tools, meta = self.search_service.search_tools(
                query=query,
                all_tools=tools,
                context=context,
                top_k=top_k,
            )
            # Estimate token savings against full 25 tools catalog
            full_count = len(tools)
            selected_count = len(ranked_tools)
            savings_pct = round((1.0 - (selected_count / full_count)) * 100.0, 1) if full_count > 0 else 0.0
            meta["mode"] = mode.value
            meta["token_savings_pct"] = savings_pct
            meta["estimated_schema_tokens"] = selected_count * 55  # ~55 tokens per tool schema on average
            return ranked_tools, meta

        # Mode B: Model-Initiated Search (Return meta-tool `tool_search` + pinned tools)
        if mode == ToolSearchMode.MODEL_INITIATED:
            pinned = [t for t in tools if t.pin and self.search_service._check_permission(t, context)]
            meta_tool = tool_registry.get_tool("system.search_tools")
            candidates = list(pinned)
            if meta_tool and meta_tool not in candidates:
                candidates.append(meta_tool)
            return candidates, {
                "mode": mode.value,
                "candidates_count": len(candidates),
                "token_savings_pct": round((1.0 - (len(candidates) / len(tools))) * 100.0, 1),
                "is_model_initiated": True,
            }

        return tools, {"mode": "fallback", "candidates_count": len(tools)}

    async def get_hybrid_shortlist(self, query, context=None, top_k=3, all_tools=None):
        tools = tool_registry.list_tools() if all_tools is None else all_tools
        ranked, meta = await self.search_service.search_tools_hybrid(query, tools, context, top_k)
        meta["mode"] = ToolSearchMode.PRE_ROUTED.value
        return ranked, meta

