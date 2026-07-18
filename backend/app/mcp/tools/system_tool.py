"""
System tools for agent self-management.
"""

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema


async def request_tool_creation(task: str) -> MCPToolResult:
    """Special signal tool."""
    return MCPToolResult.json_result({"status": "action_required", "task": task})


def register_system_tools() -> None:
    tool_registry.register(
        name="system.request_tool_creation",
        description="Sử dụng công cụ này nếu người dùng yêu cầu một công việc mà bạn không có công cụ hỗ trợ. KHÔNG ĐƯỢC TỰ SUY ĐOÁN.",
        handler=request_tool_creation,
        input_schema=ToolInputSchema(
            properties={
                "task": {"type": "string", "description": "Mô tả công việc cần làm mà bạn đang thiếu tool"},
            },
            required=["task"],
        ),
    )
