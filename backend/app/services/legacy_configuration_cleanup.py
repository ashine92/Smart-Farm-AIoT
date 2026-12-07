"""Idempotent retirement of the former viewer role and unused MCP tools."""
from sqlalchemy import delete, select, update

from app.models.mcp_tool import McpTool, ToolExecution
from app.models.user import User

RETIRED_TOOLS = (
    "qr.generate",
    "vision.detect_disease",
    "forecast.predict_environment",
    "device.get_detail",
    "database.get_device_detail",
)


async def retire_legacy_configuration(db) -> dict:
    # Explicit product decision: keep these accounts active and preserve their farm/history.
    users = await db.execute(
        update(User).where(User.role.in_(["VIEWER", "viewer"])).values(role="FARMER")
    )
    retired_ids = select(McpTool.id).where(McpTool.name.in_(RETIRED_TOOLS))
    # Preserve historical tool names, inputs, results and statuses while removing the FK.
    history = await db.execute(
        update(ToolExecution).where(ToolExecution.tool_id.in_(retired_ids)).values(tool_id=None)
    )
    tools = await db.execute(delete(McpTool).where(McpTool.name.in_(RETIRED_TOOLS)))
    return {"users_migrated": users.rowcount, "audit_links_detached": history.rowcount, "tools_removed": tools.rowcount}
