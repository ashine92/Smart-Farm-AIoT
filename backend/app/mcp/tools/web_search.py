"""
Web Search Tool - DuckDuckGo integration through MCP.
"""

import logging
from typing import Optional

from duckduckgo_search import DDGS

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def search_web(
    query: str,
    max_results: int = 5,
) -> MCPToolResult:
    """Search the internet using DuckDuckGo."""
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
            return MCPToolResult.json_result({"message": "No results found.", "results": []})
            
        return MCPToolResult.json_result({"results": results})
    except Exception as e:
        logger.error(f"Web search error: {e}")
        return MCPToolResult.error(f"Web search failed: {str(e)}")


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
    )
