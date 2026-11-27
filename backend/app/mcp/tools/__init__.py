"""
MCP Tool implementations - registration module.
"""

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema


def register_all_tools() -> None:
    """Register all available MCP tools."""
    from app.mcp.tools.database_tool import register_database_tools
    from app.mcp.tools.rag_tool import register_rag_tools
    from app.mcp.tools.weather_tool import register_weather_tools

    from app.mcp.tools.notification_tool import register_notification_tools
    from app.mcp.tools.filesystem_tool import register_filesystem_tools
    from app.mcp.tools.web_search import register_web_search_tools
    from app.mcp.tools.system_tool import register_system_tools
    from app.mcp.tools.vision_tool import register_vision_tools
    from app.mcp.tools.forecast_tool import register_forecast_tools
    from app.mcp.tools.irrigation_tool import register_irrigation_tools

    from app.mcp.core.tool_registry import load_dynamic_tools

    register_database_tools()
    register_rag_tools()
    register_weather_tools()

    register_notification_tools()
    register_filesystem_tools()
    register_web_search_tools()
    register_system_tools()
    
    # New Tools
    register_vision_tools()
    register_forecast_tools()
    register_irrigation_tools()
    
    # VietGAP Annex C Tools (TCVN 11892-1:2026)
    from app.mcp.tools.vietgap_tool import register_vietgap_tools
    register_vietgap_tools()
    
    # Table QA & Document Intelligence Tools
    from app.mcp.tools.table_tool import register_table_tools
    register_table_tools()
    from app.mcp.tools.toc_tool import register_toc_tools
    register_toc_tools()
    
    # Dynamic Tool Search (Mode B)
    from app.mcp.tools.system_search_tool import register_system_search_tool
    register_system_search_tool()

    # Farm & Plot Tools
    from app.mcp.tools.farm_tool import register_farm_tools
    register_farm_tools()

    # User & Staff Administration Tools
    from app.mcp.tools.user_tool import register_user_tools
    register_user_tools()

    # Knowledge Document & Chunk Tools
    from app.mcp.tools.document_tool import register_document_tools
    register_document_tools()

    # QR Code Generation Tool (S07: vietgap-traceability)
    from app.mcp.tools.qr_tool import register_qr_tools
    register_qr_tools()

    # Load dynamically generated tools
    load_dynamic_tools()

