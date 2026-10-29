"""
Filesystem Tool - File operations through MCP.
"""

import logging
import os
from pathlib import Path
from typing import Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

REPORTS_DIR = os.getenv("REPORTS_DIR", "./reports")


async def write_report(
    filename: str,
    content: str,
) -> MCPToolResult:
    """Write a report file to the filesystem."""
    try:
        reports_path = Path(REPORTS_DIR)
        reports_path.mkdir(parents=True, exist_ok=True)

        filepath = reports_path / filename
        filepath.write_text(content, encoding="utf-8")

        return MCPToolResult.json_result({
            "status": "written",
            "path": str(filepath),
            "size": len(content),
        })
    except Exception as e:
        return MCPToolResult.error(f"File write failed: {str(e)}")


async def read_file(
    filepath: str,
) -> MCPToolResult:
    """Read a file from the filesystem."""
    try:
        path = Path(filepath)
        if not path.exists():
            return MCPToolResult.error(f"File not found: {filepath}")

        content = path.read_text(encoding="utf-8")
        return MCPToolResult.text(content)
    except Exception as e:
        return MCPToolResult.error(f"File read failed: {str(e)}")


async def list_reports() -> MCPToolResult:
    """List all report files."""
    try:
        reports_path = Path(REPORTS_DIR)
        if not reports_path.exists():
            return MCPToolResult.json_result({"files": []})

        files = []
        for f in sorted(reports_path.iterdir()):
            if f.is_file():
                files.append({
                    "name": f.name,
                    "size": f.stat().st_size,
                    "modified": f.stat().st_mtime,
                })

        return MCPToolResult.json_result({"files": files})
    except Exception as e:
        return MCPToolResult.error(f"List failed: {str(e)}")


def register_filesystem_tools() -> None:
    """Register filesystem tools."""
    tool_registry.register(
        name="filesystem.write_report",
        description="Write a report file to the filesystem",
        handler=write_report,
        input_schema=ToolInputSchema(
            properties={
                "filename": {"type": "string", "description": "Output filename"},
                "content": {"type": "string", "description": "File content"},
            },
            required=["filename", "content"],
        ),
        required_permission="farm_log.create",
        side_effect=True,
        requires_confirmation=False,  # L1 conditional approval
        risk_level="L1",
        category="reporting",
        aliases=["report.write"],
    )
    tool_registry.register(
        name="filesystem.read_file",
        description="Read a file from the filesystem",
        handler=read_file,
        input_schema=ToolInputSchema(
            properties={
                "filepath": {"type": "string", "description": "Path to file"},
            },
            required=["filepath"],
        ),
        required_permission="farm_log.view",
    )
    tool_registry.register(
        name="filesystem.list_reports",
        description="List all generated report files",
        handler=list_reports,
        input_schema=ToolInputSchema(),
        required_permission="farm_log.view",
    )
