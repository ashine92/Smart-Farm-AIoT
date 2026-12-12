"""
System Tool Search MCP Tool (Mode B: Model-Initiated Tool Discovery).
Enables the LLM to actively search and discover tools dynamically from the catalog.
"""

from typing import Any, Dict, List, Optional
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema, RiskLevel
from app.mcp.search import tool_search_service


async def search_tools_handler(
    query: str,
    top_k: int = 5,
    category: Optional[str] = None,
) -> MCPToolResult:
    """Discovers available tools in the Farm AIoT platform relevant to query."""
    ctx = current_tool_context.get()
    # Discovery returns usable Internal + External business tools, never recursive discovery or unready tools.
    from app.mcp.core.catalog import unified_tool_catalog
    snapshot = await unified_tool_catalog.build_snapshot(context=ctx, registry=tool_registry)
    all_tools = snapshot.get_usable_tools(include_system_search=False)
    top_k = max(1, min(top_k, 5))

    if category:
        all_tools = [t for t in all_tools if t.category.lower() == category.lower()]

    matched_tools, meta = await tool_search_service.search_tools_hybrid(
        query=query,
        all_tools=all_tools,
        context=ctx,
        top_k=top_k,
    )
    from app.citations.provenance import record_source
    record_source('tool_catalog','Registry/catalog đã lọc availability và quyền',provider='UnifiedToolCatalog',state='configured',
        fields=[{'parameter':'retrieval_metadata','value':meta}],limitations=['Mô tả tool không phải tài liệu chuyên môn đã kiểm chứng.'])

    results = []
    for t in matched_tools:
        results.append({
            "name": t.name,
            "description": t.description,
            "category": t.category,
            "risk_level": t.risk_level.value if hasattr(t.risk_level, "value") else str(t.risk_level),
            "requires_confirmation": t.requires_confirmation,
            "input_schema": t.inputSchema.model_dump() if hasattr(t.inputSchema, "model_dump") else t.inputSchema,
        })

    return MCPToolResult.json_result({
        "status": "success",
        "query": query,
        "count": len(results),
        "tools": results,
        "search_metadata": meta,
    })


def register_system_search_tool() -> None:
    """Registers system.search_tools tool with the registry."""
    tool_registry.register(
        name="system.search_tools",
        description="Khám phá và tra cứu công cụ hệ thống Farm AIoT phù hợp với câu hỏi của người dùng.",
        handler=search_tools_handler,
        input_schema=ToolInputSchema(
            type="object",
            properties={
                "query": {"type": "string", "description": "Mô tả hành động hoặc dữ liệu cần xử lý"},
                "top_k": {"type": "integer", "description": "Số lượng công cụ cần tìm", "default": 5},
                "category": {"type": "string", "description": "Lọc theo danh mục (iot, vietgap, research, weather...)"},
            },
            required=["query"],
        ),
        required_permission=None,  # Public discovery for authorized tool schemas
        risk_level=RiskLevel.L0,
        category="system",
        additional_search_text="tìm công cụ khám phá chức năng dynamic tool search catalog registry",
        tags=["system", "meta", "search", "discovery"],
        pin=True,
    )

