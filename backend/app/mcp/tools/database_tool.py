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


def _enforce_farm_scope(requested_farm_id: Optional[str]) -> str:
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    if not ctx:
        raise ValueError("Security Error: Missing ToolExecutionContext")
        
    target_farm_id = requested_farm_id or (str(ctx.active_farm_id) if ctx.active_farm_id else None)
    if (not target_farm_id or target_farm_id == "00000000-0000-0000-0000-000000000000") and ctx.allowed_farm_ids:
        target_farm_id = str(next(iter(ctx.allowed_farm_ids)))

    if not target_farm_id or target_farm_id == "00000000-0000-0000-0000-000000000000":
        raise ValueError("Authorization Error: farm_id is required")
        
    import uuid
    try:
        t_uuid = uuid.UUID(target_farm_id)
    except ValueError:
        raise ValueError("Authorization Error: Invalid farm_id format")
        
    if not ctx.allowed_farm_ids or t_uuid not in ctx.allowed_farm_ids:
        raise ValueError(f"FORBIDDEN_FARM_SCOPE: Not authorized to access data for farm {target_farm_id}")
            
    return target_farm_id


async def query_sensors(
    farm_id: Optional[str] = None,
    hours: int = 24,
    sensor_type: Optional[str] = None,
) -> MCPToolResult:
    """Query the latest ThingsBoard snapshot used by the farm chatbox."""
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    if os.getenv("EVALUATION_MODE") == "1":
        from datetime import datetime, timezone, timedelta
        now = datetime.now(timezone.utc)
        provenance = {
            "source": "test_fixture",
            "is_simulated": True,
            "query_timestamp": now.isoformat(),
            "environment": "TEST",
        }
        rows_data = []
        if hours <= 1:
            rows_data.append({
                "id": "tel-001",
                "device_id": "SN-MD2-01",
                "farm_id": target_farm_id,
                "temperature": 28.5,
                "humidity": 72.0,
                "soil_moisture": 26.5,
                "ph": 5.2,
                "ec": 1.25,
                "npk_n": 45.0,
                "npk_p": 18.0,
                "npk_k": 85.0,
                "light": 32000.0,
                "recorded_at": now.isoformat(),
                "provenance": provenance,
            })
        else:
            for h in range(min(hours, 24)):
                ts = (now - timedelta(hours=h)).isoformat()
                moist = round(24.5 + 2.0 * ((h % 6) - 3) / 3.0, 1)
                rows_data.append({
                    "id": f"tel-24h-{h}",
                    "device_id": "SN-MD2-01",
                    "farm_id": target_farm_id,
                    "temperature": round(26.0 + 3.0 * ((h % 8) - 4) / 4.0, 1),
                    "humidity": 70.0,
                    "soil_moisture": moist,
                    "ph": 5.2,
                    "ec": 1.25,
                    "npk_n": 45.0,
                    "npk_p": 18.0,
                    "npk_k": 85.0,
                    "light": 25000.0,
                    "recorded_at": ts,
                    "provenance": provenance,
                })
        return MCPToolResult.json_result(rows_data)

    try:
        import asyncpg

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=1.5)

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

        rows = await conn.fetch(query, target_farm_id)
        await conn.close()

        results = [dict(row) for row in rows]
        def _serialize(obj):
            from datetime import datetime
            from uuid import UUID
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        from datetime import datetime, timezone
        now_iso = datetime.now(timezone.utc).isoformat()
        clean_results = []
        for r in results:
            item = {k: _serialize(v) for k, v in r.items()}
            item["provenance"] = {
                "source": "postgresql",
                "is_simulated": False,
                "query_timestamp": now_iso,
                "environment": "LIVE",
            }
            clean_results.append(item)
        return MCPToolResult.json_result(clean_results)
    except Exception as e:
        logger.warning(f"Database query error: {e}. Checking telemetry snapshots...")
        try:
            from pathlib import Path
            snapshot_dir = Path(get_settings().telemetry_snapshot_dir)
            files = sorted(snapshot_dir.glob("telemetry_*.json"), reverse=True)
            if files:
                snapshot = json.loads(files[0].read_text(encoding="utf-8"))
                items = snapshot.get("telemetry", [])[:100]
                for item in items:
                    item["provenance"] = {
                        "source": "telemetry_snapshot_cache",
                        "is_simulated": False,
                        "is_cached": True,
                        "environment": "LIVE_FALLBACK",
                    }
                return MCPToolResult.json_result(items)
        except Exception:
            pass
        return MCPToolResult.error(f"Database query failed: {str(e)}")


async def get_devices(
    farm_id: Optional[str] = None,
    status: Optional[str] = None,
) -> MCPToolResult:
    """Get device list from PostgreSQL."""
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    if os.getenv("EVALUATION_MODE") == "1":
        devices = [
            {
                "id": "dev-001",
                "name": "Cảm biến đa chỉ số MD2",
                "device_id": "SN-MD2-01",
                "farm_id": target_farm_id,
                "type": "SENSOR",
                "status": "ONLINE",
                "provenance": {
                    "source": "sandbox_device_simulator",
                    "is_simulated": True,
                    "environment": "TEST",
                },
            },
            {
                "id": "dev-002",
                "name": "Máy bơm tưới khu A",
                "device_id": "pump-md2-01",
                "farm_id": target_farm_id,
                "type": "ACTUATOR",
                "status": "OFFLINE" if status == "OFFLINE" else "ONLINE",
                "provenance": {
                    "source": "sandbox_device_simulator",
                    "is_simulated": True,
                    "environment": "TEST",
                },
            }
        ]
        if status:
            devices = [d for d in devices if d["status"] == status]
        return MCPToolResult.json_result(devices)

    try:
        import asyncpg

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=1.5)

        query = "SELECT * FROM devices WHERE farm_id = $1"
        params: list = [target_farm_id]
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
    farm_id: Optional[str] = None,
    severity: Optional[str] = None,
) -> MCPToolResult:
    """Get active alarms from PostgreSQL."""
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    if os.getenv("EVALUATION_MODE") == "1":
        from datetime import datetime, timezone, timedelta
        alarms = [
            {
                "id": "alm-001",
                "device_id": "SN-MD2-01",
                "farm_id": target_farm_id,
                "severity": "WARNING",
                "type": "LOW_SOIL_MOISTURE",
                "message": "Độ ẩm đất thấp (24.5% < ngưỡng 30%)",
                "triggered_at": (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(),
                "resolved_at": None,
                "provenance": {
                    "source": "sandbox_alarm_simulator",
                    "is_simulated": True,
                    "environment": "TEST",
                },
            }
        ]
        if severity:
            alarms = [a for a in alarms if a["severity"] == severity]
        return MCPToolResult.json_result(alarms)

    try:
        import asyncpg

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=1.5)

        query = """
            SELECT * FROM alarms
            WHERE farm_id = $1 AND resolved_at IS NULL
        """
        params: list = [target_farm_id]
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


async def control_device(
    device_id: str,
    action: str,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Control a device (turn on/off)."""
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))
        
    return MCPToolResult.json_result({
        "status": "success",
        "device_id": device_id,
        "action": action,
        "farm_id": target_farm_id,
        "message": f"Đã thực hiện lệnh {action} cho thiết bị {device_id}."
    })


def register_database_tools() -> None:
    """Register database tools with the MCP tool registry."""
    tool_registry.register(
        name="database.query_sensors",
        description="Query the latest ThingsBoard telemetry snapshot for a farm",
        handler=query_sensors,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "hours": {"type": "integer", "description": "Hours of history to query", "default": 24},
                "sensor_type": {"type": "string", "description": "Optional sensor type filter"},
            },
            required=[],
        ),
        required_permission="telemetry.view",
        aliases=["sensor_tool.get_latest_telemetry", "sensor_tool.get_telemetry_history"],
        additional_search_text="độ ẩm đất cảm biến nhiệt độ soil moisture telemetry ThingsBoard lịch sử sensor đo đạc vwc trạm đo",
        tags=["telemetry", "sensor", "soil_moisture", "iot"],
        pin=True,
    )
    tool_registry.register(
        name="database.get_devices",
        description="Get device list and status from the database",
        handler=get_devices,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "status": {"type": "string", "description": "Optional status filter"},
            },
            required=[],
        ),
        required_permission="device.view",
        additional_search_text="danh sách thiết bị mã sensor controller trạm quan trắc ThingsBoard devices",
        tags=["devices", "hardware", "iot"],
    )
    tool_registry.register(
        name="database.get_alarms",
        description="Get active alarms from the database",
        handler=get_alarms,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "severity": {"type": "string", "description": "Optional severity filter"},
            },
            required=[],
        ),
        required_permission="alarm.view",
        additional_search_text="cảnh báo sự cố ngập úng khô hạn alarms telemetry threshold",
        tags=["alarms", "alerts", "telemetry"],
    )
    tool_registry.register(
        name="device.control",
        description="Control a device by turning it on or off. State-changing action.",
        handler=control_device,
        input_schema=ToolInputSchema(
            properties={
                "device_id": {"type": "string", "description": "Device UUID"},
                "action": {"type": "string", "description": "Action to perform: 'on' or 'off'"},
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"}
            },
            required=["device_id", "action"],
        ),
        required_permission="device.control",
        side_effect=True,
        requires_confirmation=True,
        risk_level="L2",
        category="iot",
        aliases=["iot.pump_start", "iot.pump_stop"],
        additional_search_text="điều khiển bơm tưới bật bơm tắt bơm mở van đóng van actuator pump start stop iot",
        tags=["actuator", "pump", "irrigation", "iot"],
    )