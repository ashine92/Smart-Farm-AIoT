"""
RAG Tool - Vector database search through MCP.
"""

import logging
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.agents.rag import RAGPipeline

logger = logging.getLogger(__name__)

# Initialize pipeline lazily to avoid loading heavy models during import
_rag_pipeline = None


def get_rag_pipeline() -> RAGPipeline:
    global _rag_pipeline
    if _rag_pipeline is None:
        _rag_pipeline = RAGPipeline()
    return _rag_pipeline


async def search_knowledge(
    query: str,
    limit: int = 3,
) -> MCPToolResult:
    """Search the knowledge base for farming techniques and manuals."""
    try:
        pipeline = get_rag_pipeline()
        results = await pipeline.search(query, limit)
        
        if not results:
            return MCPToolResult.json_result({"message": "No relevant knowledge found."})
            
        return MCPToolResult.json_result(results)
    except Exception as e:
        logger.error(f"RAG search error: {e}")
        return MCPToolResult.error(f"Knowledge search failed: {str(e)}")


def register_rag_tools() -> None:
    """Register RAG tools with the MCP tool registry."""
    tool_registry.register(
        name="knowledge.search",
        description="Search the vector database for agricultural knowledge, manuals, or specific guidelines.",
        handler=search_knowledge,
        input_schema=ToolInputSchema(
            properties={
                "query": {"type": "string", "description": "The question or topic to search for"},
                "limit": {"type": "integer", "description": "Number of results to return", "default": 3},
            },
            required=["query"],
        ),
    )
