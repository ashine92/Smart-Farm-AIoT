"""
MCP Server implementation using the official mcp Python SDK.
"""

import logging
from typing import Any

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import Tool, TextContent

from app.mcp.core.tool_registry import tool_registry

logger = logging.getLogger(__name__)


def create_mcp_server() -> Server:
    """Create and configure the MCP server."""
    server = Server("smartfarm-mcp")

    @server.list_tools()
    async def list_tools() -> list[Tool]:
        """List all available tools."""
        tools = []
        for mcp_tool in await tool_registry.get_active_tools():
            tools.append(Tool(
                name=mcp_tool.name,
                description=mcp_tool.description,
                inputSchema=mcp_tool.inputSchema.model_dump(),
            ))
        return tools

    @server.call_tool()
    async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
        """Execute a tool call."""
        result = await tool_registry.execute(name, arguments)
        contents = []
        for item in result.content:
            contents.append(TextContent(
                type="text",
                text=item.get("text", ""),
            ))
        return contents

    return server


async def run_server() -> None:
    """Run the MCP server with stdio transport."""
    server = create_mcp_server()

    # Register all tools
    from app.mcp.tools import register_all_tools
    register_all_tools()

    logger.info(f"Starting MCP server with {tool_registry.count} tools")

    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream,
            write_stream,
            server.create_initialization_options(),
        )
