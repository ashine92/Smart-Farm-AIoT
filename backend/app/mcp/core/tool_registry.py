"""
MCP Tool registry for managing and executing tools.
"""

import logging
from typing import Any, Callable, Coroutine, Dict, List, Optional

from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

ToolHandler = Callable[..., Coroutine[Any, Any, MCPToolResult]]


class ToolRegistry:
    """Registry for MCP tools with execution support."""

    def __init__(self) -> None:
        self._tools: Dict[str, MCPTool] = {}
        self._handlers: Dict[str, ToolHandler] = {}

    def register(
        self,
        name: str,
        description: str,
        handler: ToolHandler,
        input_schema: Optional[ToolInputSchema] = None,
    ) -> None:
        """Register a new tool."""
        tool = MCPTool(
            name=name,
            description=description,
            inputSchema=input_schema or ToolInputSchema(),
        )
        self._tools[name] = tool
        self._handlers[name] = handler
        logger.info(f"Registered MCP tool: {name}")

    def get_tool(self, name: str) -> Optional[MCPTool]:
        """Get a tool definition by name."""
        return self._tools.get(name)

    def list_tools(self) -> List[MCPTool]:
        """List all registered tools."""
        return list(self._tools.values())

    async def execute(
        self, name: str, arguments: Dict[str, Any]
    ) -> Any:
        """Execute a tool by name with the given arguments."""
        handler = self._handlers.get(name)
        if handler is None:
            raise ValueError(f"Tool '{name}' not found")

        try:
            result = await handler(**arguments)
            if isinstance(result, MCPToolResult):
                return result
            return MCPToolResult.json_result(result)
        except Exception as e:
            logger.error(f"Tool execution error for '{name}': {e}")
            return MCPToolResult.error(f"Tool execution failed: {str(e)}")

    def has_tool(self, name: str) -> bool:
        """Check if a tool is registered."""
        return name in self._tools

    @property
    def count(self) -> int:
        return len(self._tools)


# Global tool registry
tool_registry = ToolRegistry()

def load_dynamic_tools() -> None:
    """Load all dynamically generated tools."""
    import os
    import importlib.util
    import sys

    base_dir = os.path.dirname(os.path.dirname(__file__))
    dynamic_dir = os.path.join(base_dir, "tools", "dynamic_tools")
    
    if not os.path.exists(dynamic_dir):
        return
        
    for filename in os.listdir(dynamic_dir):
        if filename.endswith(".py") and not filename.startswith("__"):
            file_path = os.path.join(dynamic_dir, filename)
            module_name = f"dynamic_tools.{filename[:-3]}"
            
            try:
                spec = importlib.util.spec_from_file_location(module_name, file_path)
                if spec and spec.loader:
                    module = importlib.util.module_from_spec(spec)
                    sys.modules[module_name] = module
                    spec.loader.exec_module(module)
                    if hasattr(module, "register_dynamic_tool"):
                        module.register_dynamic_tool()
                        logger.info(f"Loaded dynamic tool from {filename}")
            except Exception as e:
                logger.error(f"Failed to load dynamic tool {filename}: {e}")

