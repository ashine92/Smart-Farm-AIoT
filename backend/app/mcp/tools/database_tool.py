"""
Database Tool - PostgreSQL queries through MCP.
"""

import json
import logging
import os
from typing import Any, Dict, List, Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def query_sensors(
    farm_id: str,
    hours: int = 24,
    sensor_type: Optional[str] = None,
) -> MCPToolResult:
    """Query sensor data from PostgreSQL."""
    try:
        import asyncpg

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url)

        query = """
            SELECT id, device_id, farm_id, temperature, humidity,
                   soil_moisture, ph, ec, npk_n, npk_p, npk_k,
                   light, recorded_at
            FROM telemetry
            WHERE farm_id = $1
              AND recorded_at >= NOW() - INTERVAL '{} hours'
            ORDER BY recorded_at DESC
            LIMIT 100
        """.format(hours)

        rows = await conn.fetch(query, farm_id)
        await conn.close()

        results = [dict(row) for row in rows]
        # serialize datetime/UUID properly
        def _serialize(obj):
            from datetime import datetime
            from uuid import UUID
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        clean_results = [{k: _serialize(v) for k, v in r.items()} for r in results]
        return MCPToolResult.json_result(clean_results)
    except Exception as e:
        logger.error(f"Database query error: {e}")
        return MCPToolResult.error(f"Database query failed: {str(e)}")


async def get_devices(
    farm_id: str,
    status: Optional[str] = None,
) -> MCPToolResult:
    """Get device list from PostgreSQL."""
    try:
        import asyncpg

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url)

        query = "SELECT * FROM devices WHERE farm_id = $1"
        params: list = [farm_id]
        if status:
            query += " AND status = $2"
            params.append(status)
        query += " ORDER BY name"

        rows = await conn.fetch(query, *params)
        await conn.close()
        
        def _serialize(obj):
            from datetime import datetime
            from uuid import UUID
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        results = [{k: _serialize(v) for k, v in dict(r).items()} for r in rows]
        return MCPToolResult.json_result(results)
    except Exception as e:
        return MCPToolResult.error(f"Database query failed: {str(e)}")


async def get_alarms(
    farm_id: str,
    severity: Optional[str] = None,
) -> MCPToolResult:
    """Get active alarms from PostgreSQL."""
    try:
        import asyncpg

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url)

        query = """
            SELECT * FROM alarms
            WHERE farm_id = $1 AND resolved_at IS NULL
        """
        params: list = [farm_id]
        if severity:
            query += " AND severity = $2"
            params.append(severity)
        query += " ORDER BY triggered_at DESC"

        rows = await conn.fetch(query, *params)
        await conn.close()
        
        def _serialize(obj):
            from datetime import datetime
            from uuid import UUID
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        results = [{k: _serialize(v) for k, v in dict(r).items()} for r in rows]
        return MCPToolResult.json_result(results)
    except Exception as e:
        return MCPToolResult.error(f"Database query failed: {str(e)}")


def register_database_tools() -> None:
    """Register database tools with the MCP tool registry."""
    tool_registry.register(
        name="database.query_sensors",
        description="Query sensor data from the PostgreSQL database for a specific farm",
        handler=query_sensors,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID"},
                "hours": {"type": "integer", "description": "Hours of history to query", "default": 24},
                "sensor_type": {"type": "string", "description": "Optional sensor type filter"},
            },
            required=["farm_id"],
        ),
    )
    tool_registry.register(
        name="database.get_devices",
        description="Get device list and status from the database",
        handler=get_devices,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID"},
                "status": {"type": "string", "description": "Optional status filter"},
            },
            required=["farm_id"],
        ),
    )
    tool_registry.register(
        name="database.get_alarms",
        description="Get active alarms from the database",
        handler=get_alarms,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID"},
                "severity": {"type": "string", "description": "Optional severity filter"},
            },
            required=["farm_id"],
        ),
    )
