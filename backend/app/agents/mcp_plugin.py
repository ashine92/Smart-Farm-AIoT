"""
Semantic Kernel MCP Plugin Bridge.
Bridges our internal MCP tool registry with Semantic Kernel Plugins.
"""

import json
import logging
from typing import Any, Callable

from semantic_kernel.functions import kernel_function
from semantic_kernel.functions.kernel_plugin import KernelPlugin

from app.mcp.core.tool_registry import tool_registry

logger = logging.getLogger(__name__)


class MCPBridgePlugin:
    """A Semantic Kernel Plugin that bridges to our MCP tool registry."""

    def __init__(self):
        self.tools = tool_registry.list_tools()
        
    @kernel_function(
        name="call_mcp_tool",
        description="Call a tool registered in the MCP Tool Registry. You must provide the tool name and its arguments as a JSON string.",
    )
    async def call_mcp_tool(
        self, 
        tool_name: str, 
        arguments_json: str
    ) -> str:
        """Execute an MCP tool and return the result as a string."""
        try:
            logger.info(f"SK Agent calling MCP tool: {tool_name}")
            arguments = json.loads(arguments_json) if arguments_json else {}
            
            result = await tool_registry.execute(tool_name, arguments)
            
            # Extract content from MCPToolResult
            contents = []
            for item in result.content:
                if item.get("type") == "text":
                    text_val = item.get("text", "")
                    contents.append(text_val)
                    
            joined_content = "\n".join(contents)
            
            # Check if it's a pending confirmation
            if "pending_confirmation" in joined_content and "action_id" in joined_content:
                try:
                    data = json.loads(joined_content)
                    if data.get("status") == "pending_confirmation":
                        return f"[ACTION_REQUIRED] {joined_content} [/ACTION_REQUIRED]"
                except:
                    pass
            
            return joined_content
        except json.JSONDecodeError:
            return "Error: arguments_json must be a valid JSON string"
        except Exception as e:
            logger.error(f"Error executing MCP tool {tool_name}: {e}")
            return f"Error executing tool: {str(e)}"
