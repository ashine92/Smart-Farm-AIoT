"""
MCP Tool registry for managing and executing tools.
"""

import asyncio
import logging
from typing import Any, Callable, Coroutine, Dict, List, Optional

from app.mcp.core.types import MCPTool, MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

ToolHandler = Callable[..., Coroutine[Any, Any, MCPToolResult]]
DEFAULT_TOOL_TIMEOUT_SECONDS = 15.0


class ToolRegistry:
    """Registry for MCP tools with execution support, guardrails, and timeouts."""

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

    def _validate_and_sanitize(self, tool: MCPTool, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """Validate required arguments and sanitize types according to schema."""
        if not isinstance(arguments, dict):
            arguments = {}

        schema = tool.inputSchema
        required_fields = getattr(schema, "required", []) or []
        properties = getattr(schema, "properties", {}) or {}

        # Check required fields
        missing = [field for field in required_fields if field not in arguments or arguments[field] is None]
        if missing:
            raise ValueError(
                f"Thiếu tham số bắt buộc cho công cụ '{tool.name}': {', '.join(missing)}. "
                f"Các tham số khả dụng: {list(properties.keys())}"
            )

        # Basic type coercion
        sanitized = dict(arguments)
        for key, val in sanitized.items():
            prop_def = properties.get(key)
            if prop_def and isinstance(prop_def, dict):
                expected_type = prop_def.get("type")
                if expected_type == "integer" and isinstance(val, str) and val.isdigit():
                    sanitized[key] = int(val)
                elif expected_type == "number" and isinstance(val, str):
                    try:
                        sanitized[key] = float(val)
                    except ValueError:
                        pass
                elif expected_type == "boolean" and isinstance(val, str):
                    sanitized[key] = val.lower() in ("true", "1", "yes")

        return sanitized

    async def execute(
        self,
        name: str,
        arguments: Dict[str, Any],
        timeout: float = DEFAULT_TOOL_TIMEOUT_SECONDS,
    ) -> MCPToolResult:
        """Execute a tool by name with timeout guard and schema validation."""
        handler = self._handlers.get(name)
        tool = self._tools.get(name)

        if handler is None or tool is None:
            # Fuzzy matching: suggest similar tool names
            suggestions = self._find_similar_tools(name)
            if suggestions:
                suggestion_text = ", ".join([f"'{s}'" for s in suggestions[:3]])
                return MCPToolResult.error(
                    f"Không tìm thấy công cụ '{name}'. "
                    f"Có phải bạn muốn dùng: {suggestion_text}?"
                )
            available = list(self._tools.keys())
            return MCPToolResult.error(
                f"Không tìm thấy công cụ '{name}'. Danh sách công cụ khả dụng: {', '.join(available)}"
            )

        try:
            # Validate and sanitize inputs
            sanitized_args = self._validate_and_sanitize(tool, arguments)

            # Execute with timeout guardrail
            result = await asyncio.wait_for(
                handler(**sanitized_args),
                timeout=timeout,
            )

            if isinstance(result, MCPToolResult):
                return result
            return MCPToolResult.json_result(result)

        except asyncio.TimeoutError:
            logger.error(f"Tool execution timeout ({timeout}s) for '{name}'")
            return MCPToolResult.error(
                f"Lỗi: Quá thời gian thực thi ({timeout}s) cho công cụ '{name}'. Dịch vụ phản hồi quá chậm."
            )
        except ValueError as ve:
            logger.warning(f"Tool validation error for '{name}': {ve}")
            return MCPToolResult.error(f"Lỗi tham số: {str(ve)}")
        except Exception as e:
            logger.error(f"Tool execution error for '{name}': {e}", exc_info=True)
            return MCPToolResult.error(f"Lỗi thực thi công cụ '{name}': {str(e)}")

    def has_tool(self, name: str) -> bool:
        """Check if a tool is registered."""
        return name in self._tools

    def _find_similar_tools(self, name: str, max_suggestions: int = 3) -> list:
        """Find tools with similar names using prefix match and substring similarity.
        Helps when LLM misspells tool names (e.g., 'weather.current' → 'weather.get_current')."""
        if not name:
            return []

        name_lower = name.lower().strip()
        name_parts = name_lower.replace(".", " ").replace("_", " ").split()
        scored: list = []

        for tool_name in self._tools:
            tool_lower = tool_name.lower()
            tool_parts = tool_lower.replace(".", " ").replace("_", " ").split()
            score = 0

            # Exact prefix match (e.g., "weather" matches "weather.get_current")
            if tool_lower.startswith(name_lower.split(".")[0]):
                score += 3

            # Substring match (e.g., "current" in "weather.get_current")
            for part in name_parts:
                if part in tool_lower:
                    score += 2

            # Shared word parts
            shared = set(name_parts) & set(tool_parts)
            score += len(shared)

            if score > 0:
                scored.append((tool_name, score))

        # Sort by score descending, return top N
        scored.sort(key=lambda x: x[1], reverse=True)
        return [name for name, _ in scored[:max_suggestions]]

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

