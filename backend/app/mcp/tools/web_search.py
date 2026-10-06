"""
Web Search Tool - DuckDuckGo integration through MCP.
"""

import logging
from typing import Optional

from ddgs import DDGS

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def search_web(
    query: str,
    max_results: int = 5,
) -> MCPToolResult:
    """Search the internet using DuckDuckGo. Always returns structured JSON."""
    try:
        results = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": r.get("title", ""),
                    "snippet": r.get("body", ""),
                    "url": r.get("href", ""),
                })
        
        if not results:
            return MCPToolResult.json_result({
                "status": "success",
                "message": "Không tìm thấy kết quả.",
                "results": [],
                "query": query,
            })
            
        return MCPToolResult.json_result({
            "status": "success",
            "results": results,
            "count": len(results),
            "query": query,
        })
    except Exception as e:
        logger.error(f"Web search error: {e}")
        # Return structured JSON error instead of free-text for Qwen 1.5B
        return MCPToolResult.json_result({
            "status": "error",
            "message": f"Tìm kiếm web thất bại: {str(e)}",
            "results": [],
            "query": query,
        })


def register_web_search_tools() -> None:
    """Register web search tools."""
    tool_registry.register(
        name="web.search",
        description="Search the internet for real-time information or documentation",
        handler=search_web,
        input_schema=ToolInputSchema(
            properties={
                "query": {"type": "string", "description": "Search query"},
                "max_results": {"type": "integer", "description": "Maximum number of results to return", "default": 5},
            },
            required=["query"],
        ),
        required_permission="ai.web_search.use",
    )
