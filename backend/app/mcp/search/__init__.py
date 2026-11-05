"""
MCP Search Package (Dynamic Tool Discovery).
"""

from app.mcp.search.indexer import ToolCatalogIndexer
from app.mcp.search.search_service import ToolSearchService
from app.mcp.search.shortlist_builder import ToolShortlistBuilder, ToolSearchMode

tool_search_service = ToolSearchService()
tool_shortlist_builder = ToolShortlistBuilder(tool_search_service)

__all__ = [
    "ToolCatalogIndexer",
    "ToolSearchService",
    "ToolShortlistBuilder",
    "ToolSearchMode",
    "tool_search_service",
    "tool_shortlist_builder",
]

