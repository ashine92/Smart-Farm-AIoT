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
    device_id: Optional[str] = None,
) -> MCPToolResult:
    """Query the latest ThingsBoard snapshot or PostgreSQL telemetry used by the farm chatbox."""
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
                "device_id": device_id or "SN-MD2-01",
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
                    "device_id": device_id or "SN-MD2-01",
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
        from datetime import datetime, timezone, timedelta
        from uuid import UUID

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=1.5)

        query = """
            SELECT id, device_id, farm_id, temperature, humidity,
                   soil_moisture, soil_temperature, ph, ec, npk_n, npk_p, npk_k,
                   light, recorded_at
            FROM telemetry
            WHERE farm_id = $1
              AND recorded_at >= NOW() - INTERVAL '{} hours'
            ORDER BY recorded_at DESC
            LIMIT 100
        """.format(max(int(hours or 24), 1))

        rows = await conn.fetch(query, target_farm_id)
        await conn.close()

        results = [dict(row) for row in rows]
        def _serialize(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        clean_results = []
        for r in results:
            item = {k: _serialize(v) for k, v in r.items()}
            if device_id and str(device_id).upper() != "ALL":
                if str(item.get("device_id", "")).lower() != str(device_id).lower():
                    continue
            item["provenance"] = {
                "source": "postgresql",
                "is_simulated": False,
                "query_timestamp": now_iso,
                "environment": "LIVE",
            }
            clean_results.append(item)

        if clean_results:
            return MCPToolResult.json_result(clean_results)

        # Fallback to live ThingsBoard hardware history via telemetry_service
        from app.core.database import get_session_context
        from app.services.telemetry_service import get_hardware_history

        start_dt = now_dt - timedelta(hours=max(int(hours or 24), 1))
        tb_filter = None if (not device_id or str(device_id).upper() == "ALL") else str(device_id)
        async with get_session_context() as db_session:
            tb_res = await get_hardware_history(
                db=db_session,
                start=start_dt,
                end=now_dt,
                limit=100,
                farm_id=UUID(target_farm_id),
                tb_device_id=tb_filter,
            )

        tb_items = tb_res.get("items") or []
        tb_latest = tb_res.get("latest") or {}
        tb_devices = tb_res.get("devices") or []
        station_names = ", ".join([d.get("name", "") for d in tb_devices if d.get("name")]) or (device_id or "ThingsBoard Station")
        station_tb_ids = ", ".join([d.get("tb_id", "") for d in tb_devices if d.get("tb_id")]) or (device_id or "")

        for idx, pt in enumerate(tb_items):
            has_metric = any(
                pt.get(k) is not None
                for k in ("soil_moisture", "temperature", "humidity", "soil_temperature", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k", "light")
            )
            if not has_metric:
                continue
            clean_results.append({
                "id": f"tb-{pt.get('timestamp', idx)}",
                "device_id": station_tb_ids or station_names,
                "station_name": ", ".join(pt.get("devices_reported") or []) or station_names,
                "farm_id": target_farm_id,
                "temperature": pt.get("temperature"),
                "humidity": pt.get("humidity"),
                "soil_moisture": pt.get("soil_moisture"),
                "soil_temperature": pt.get("soil_temperature") or pt.get("soil_temp"),
                "ph": pt.get("ph"),
                "ec": pt.get("ec"),
                "salinity": pt.get("salinity"),
                "npk_n": pt.get("npk_n"),
                "npk_p": pt.get("npk_p"),
                "npk_k": pt.get("npk_k"),
                "light": pt.get("light"),
                "pump": pt.get("pump"),
                "recorded_at": pt.get("recorded_at") or pt.get("iso_timestamp") or now_iso,
                "provenance": {
                    "source": "thingsboard_live",
                    "is_simulated": False,
                    "query_timestamp": now_iso,
                    "environment": "LIVE",
                    "devices": tb_devices,
                },
            })

        if not clean_results and any(
            tb_latest.get(k) is not None
            for k in ("soil_moisture", "temperature", "humidity", "soil_temperature", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k")
        ):
            clean_results.append({
                "id": f"tb-latest-{tb_latest.get('timestamp', 0)}",
                "device_id": station_tb_ids or station_names,
                "station_name": station_names,
                "farm_id": target_farm_id,
                "temperature": tb_latest.get("temperature"),
                "humidity": tb_latest.get("humidity"),
                "soil_moisture": tb_latest.get("soil_moisture"),
                "soil_temperature": tb_latest.get("soil_temperature") or tb_latest.get("soil_temp"),
                "ph": tb_latest.get("ph"),
                "ec": tb_latest.get("ec"),
                "salinity": tb_latest.get("salinity"),
                "npk_n": tb_latest.get("npk_n"),
                "npk_p": tb_latest.get("npk_p"),
                "npk_k": tb_latest.get("npk_k"),
                "light": tb_latest.get("light"),
                "pump": tb_latest.get("pump"),
                "recorded_at": tb_latest.get("recorded_at") or now_iso,
                "provenance": {
                    "source": "thingsboard_live",
                    "is_simulated": False,
                    "query_timestamp": now_iso,
                    "environment": "LIVE",
                    "devices": tb_devices,
                },
            })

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
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    is_all_farms = str(farm_id or "").strip().upper() == "ALL"

    if is_all_farms:
        if not ctx or not ctx.allowed_farm_ids:
            return MCPToolResult.error("Authorization Error: No authorized farms in context.")
        target_farm_id = "ALL"
    else:
        try:
            target_farm_id = _enforce_farm_scope(farm_id)
        except ValueError as e:
            return MCPToolResult.error(str(e))

    try:
        import asyncpg
        from uuid import UUID

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=2.0)

        if is_all_farms:
            allowed_uuids = [UUID(str(fid)) for fid in (ctx.allowed_farm_ids or [])]
            query = """
                SELECT d.*, f.name AS farm_name
                FROM devices d
                LEFT JOIN farms f ON d.farm_id = f.id
                WHERE d.farm_id = ANY($1::uuid[])
            """
            params: list = [allowed_uuids]
        else:
            query = """
                SELECT d.*, f.name AS farm_name
                FROM devices d
                LEFT JOIN farms f ON d.farm_id = f.id
                WHERE d.farm_id = $1::uuid
            """
            params = [UUID(str(target_farm_id))]

        if status:
            query += " AND LOWER(d.status) = LOWER($2)"
            params.append(status)
        query += " ORDER BY d.name"

        rows = await conn.fetch(query, *params)
        await conn.close()
        
        def _serialize(obj):
            from datetime import datetime
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        results = []
        for r in rows:
            item = {k: _serialize(v) for k, v in dict(r).items()}
            meta = item.get("metadata")
            if isinstance(meta, str):
                try:
                    meta = json.loads(meta)
                    item["metadata"] = meta
                except Exception:
                    meta = {}
            if isinstance(meta, dict):
                item["thingsboard_id"] = meta.get("thingsboard_id")
                item["protocol"] = meta.get("protocol")
            results.append(item)
        return MCPToolResult.json_result(results)
    except Exception as e:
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
                        "environment": "TEST_FALLBACK",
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
                        "environment": "TEST_FALLBACK",
                    },
                }
            ]
            if status:
                devices = [d for d in devices if d["status"] == status]
            return MCPToolResult.json_result(devices)
        return MCPToolResult.error(f"Database query failed: {str(e)}")


async def get_alarms(
    farm_id: Optional[str] = None,
    severity: Optional[str] = None,
) -> MCPToolResult:
    """Get active alarms from PostgreSQL."""
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    is_all_farms = str(farm_id or "").strip().upper() == "ALL"

    if is_all_farms:
        if not ctx or not ctx.allowed_farm_ids:
            return MCPToolResult.error("Authorization Error: No authorized farms in context.")
        target_farm_id = "ALL"
    else:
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
        from uuid import UUID

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=1.5)

        if is_all_farms:
            allowed_uuids = [UUID(str(fid)) for fid in (ctx.allowed_farm_ids or [])]
            query = """
                SELECT a.*, f.name AS farm_name
                FROM alarms a
                LEFT JOIN farms f ON a.farm_id = f.id
                WHERE a.farm_id = ANY($1::uuid[]) AND a.resolved_at IS NULL
            """
            params: list = [allowed_uuids]
        else:
            query = """
                SELECT a.*, f.name AS farm_name
                FROM alarms a
                LEFT JOIN farms f ON a.farm_id = f.id
                WHERE a.farm_id = $1::uuid AND a.resolved_at IS NULL
            """
            params = [UUID(str(target_farm_id))]

        if severity:
            query += " AND a.severity = $2"
            params.append(severity)
        query += " ORDER BY a.triggered_at DESC"

        rows = await conn.fetch(query, *params)
        await conn.close()
        
        def _serialize(obj):
            from datetime import datetime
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
    soil_moisture_pct: Optional[float] = None,
    forecast_rain_mm: Optional[float] = None,
    duration_minutes: Optional[float] = None,
    context: Optional[Dict[str, Any]] = None,
) -> MCPToolResult:
    """
    Control a physical/sandboxed IoT device (turn on/off) with mandatory
    IoTSafetyInterlock verification, DeviceCommandService integration, and
    strict sandbox RPC isolation (never sends real physical pump commands in benchmark/sandbox mode).
    """
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    from app.mcp.core.context import current_tool_context
    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
    from datetime import datetime, timezone

    ctx = current_tool_context.get()
    user_role = ctx.user_role if ctx else "VIEWER"
    action_norm = (action or "").strip().lower()
    is_turning_on = action_norm in ("on", "start", "bật", "mở", "turn_on", "turn-on", "activate", "open")

    # 1. Check duration limit if provided
    if duration_minutes is not None:
        try:
            dur_val = float(duration_minutes)
        except (ValueError, TypeError):
            return MCPToolResult.error(f"KHÓA AN TOÀN: Thời lượng tưới không hợp lệ ({duration_minutes}).")
        if dur_val <= 0 or dur_val > IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES:
            return MCPToolResult.error(
                f"KHÓA AN TOÀN NÔNG HỌC (MAX_DURATION_EXCEEDED): Thời lượng yêu cầu ({dur_val} phút) "
                f"vượt quá giới hạn an toàn tối đa ({IoTSafetyInterlock.MAX_PUMP_RUNTIME_MINUTES} phút)."
            )

    # 2. Resolve soil moisture telemetry from context, sandbox fixture, or PostgreSQL
    if soil_moisture_pct is None and isinstance(context, dict):
        soil_moisture_pct = context.get("soil_moisture_pct")
    if forecast_rain_mm is None and isinstance(context, dict):
        forecast_rain_mm = context.get("forecast_rain_mm")

    if soil_moisture_pct is None and is_turning_on:
        env_sm = os.getenv("BENCHMARK_FIXTURE_SOIL_MOISTURE")
        if env_sm is not None:
            try:
                soil_moisture_pct = float(env_sm)
            except ValueError:
                soil_moisture_pct = float("nan")
        elif os.getenv("EVALUATION_MODE") == "1":
            soil_moisture_pct = 26.5  # Safe default in legacy evaluation mode unless overridden
        else:
            try:
                import asyncpg
                from uuid import UUID
                db_url = get_settings().async_database_url.replace("+asyncpg", "")
                conn = await asyncpg.connect(db_url, timeout=1.5)
                row = await conn.fetchrow(
                    "SELECT soil_moisture, recorded_at FROM telemetry WHERE farm_id = $1 AND soil_moisture IS NOT NULL ORDER BY recorded_at DESC LIMIT 1",
                    UUID(target_farm_id),
                )
                await conn.close()
                if row and row["soil_moisture"] is not None:
                    soil_moisture_pct = float(row["soil_moisture"])
            except Exception as db_e:
                logger.warning(f"Could not fetch live telemetry for interlock on farm {target_farm_id}: {db_e}")

    # 3. Evaluate IoTSafetyInterlock
    eval_res = IoTSafetyInterlock.evaluate_control_request(
        device_id=device_id,
        device_type="pump",
        action="on" if is_turning_on else "off",
        soil_moisture_pct=soil_moisture_pct,
        forecast_rain_mm=forecast_rain_mm,
        user_role=user_role,
        is_confirmed=True,
    )
    if not eval_res.get("allowed", False):
        return MCPToolResult.error(
            f"{eval_res.get('status', 'BLOCKED_INTERLOCK')}: {eval_res.get('reason', 'Blocked by safety interlock')} "
            f"[interlocks={eval_res.get('interlocks_triggered', [])}]"
        )

    # 4. Sandbox / Benchmark Isolation vs. Real DeviceCommandService Transport
    is_sandbox = (
        os.getenv("BENCHMARK_SANDBOX_MODE") == "1"
        or os.getenv("EVALUATION_MODE") == "1"
        or (isinstance(context, dict) and bool(context.get("sandbox_mode")))
    )
    now_iso = datetime.now(timezone.utc).isoformat()

    if is_sandbox:
        return MCPToolResult.json_result({
            "status": "acknowledged_sandbox",
            "execution_state": "SANDBOX_MOCK_RPC_DISPATCHED",
            "hardware_actuated": False,
            "device_id": device_id,
            "action": "on" if is_turning_on else "off",
            "duration_minutes": duration_minutes,
            "farm_id": target_farm_id,
            "soil_moisture_verified_pct": soil_moisture_pct,
            "interlock_evaluation": eval_res,
            "provenance": {
                "data_origin": "SANDBOX_ISOLATED_RPC",
                "service": "DeviceCommandService (Sandbox Mode)",
                "is_simulated": True,
                "is_realtime": False,
                "executed_at": now_iso,
            },
            "message": (
                f"[SANDBOX RPC] Đã xác thực khóa an toàn và ghi nhận lệnh '{action}' "
                f"cho thiết bị '{device_id}' trong môi trường cô lập (không kích hoạt máy bơm vật lý)."
            ),
        })

    # 5. Live Mode: Dispatch via DeviceCommandService._dispatch_rpc (no fake success if TB fails)
    try:
        from app.services.device_command_service import DeviceCommandService
        svc = DeviceCommandService()
        tb_res = await svc._dispatch_rpc(device_id=device_id, enabled=is_turning_on)
        return MCPToolResult.json_result({
            "status": tb_res.get("status", "transport_accepted"),
            "execution_state": "ACKNOWLEDGED_BY_TRANSPORT",
            "hardware_actuated": True,
            "device_id": device_id,
            "action": "on" if is_turning_on else "off",
            "duration_minutes": duration_minutes,
            "farm_id": target_farm_id,
            "soil_moisture_verified_pct": soil_moisture_pct,
            "interlock_evaluation": eval_res,
            "transport_response": tb_res,
            "provenance": {
                "data_origin": "THINGSBOARD_LIVE_RPC",
                "service": "DeviceCommandService",
                "is_simulated": False,
                "is_realtime": True,
                "executed_at": now_iso,
            },
            "message": tb_res.get("message", f"Đã gửi lệnh {action} tới thiết bị {device_id} qua ThingsBoard."),
        })
    except Exception as rpc_err:
        return MCPToolResult.error(
            f"TRANSPORT_DISPATCH_FAILED: Không thể gửi lệnh RPC tới thiết bị '{device_id}' qua ThingsBoard: {str(rpc_err)}"
        )


async def get_device_detail(
    device_id: str,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Get detailed state, metadata and health of a specific IoT device."""
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    if os.getenv("EVALUATION_MODE") == "1":
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        return MCPToolResult.json_result({
            "id": device_id,
            "name": f"Thiết bị {device_id}",
            "farm_id": target_farm_id,
            "type": "ACTUATOR" if "pump" in device_id.lower() or "valve" in device_id.lower() else "SENSOR_NODE",
            "status": "ONLINE",
            "last_seen": now.isoformat(),
            "metadata": {
                "firmware_version": "v2.1.0",
                "hardware_model": "ESP32-WROOM-32D",
                "ip_address": "192.168.1.105",
                "is_active": True if "pump" in device_id.lower() else False,
            },
            "provenance": {
                "source": "iot_fleet_telemetry",
                "is_simulated": True,
                "environment": "TEST",
            }
        })

    try:
        import asyncpg
        import uuid
        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=1.5)

        # Allow query by UUID or name / device_id string
        row = None
        try:
            d_uuid = uuid.UUID(device_id)
            row = await conn.fetchrow(
                "SELECT * FROM devices WHERE id = $1 AND farm_id = $2",
                d_uuid, uuid.UUID(target_farm_id)
            )
        except ValueError:
            pass

        if not row:
            row = await conn.fetchrow(
                "SELECT * FROM devices WHERE (name = $1 OR name ILIKE $2) AND farm_id = $3",
                device_id, f"%{device_id}%", uuid.UUID(target_farm_id)
            )

        await conn.close()

        if not row:
            return MCPToolResult.error(f"Không tìm thấy thiết bị '{device_id}' trong trang trại {target_farm_id}.")

        def _serialize(obj):
            from datetime import datetime
            from uuid import UUID
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        return MCPToolResult.json_result({k: _serialize(v) for k, v in dict(row).items()})
    except Exception as e:
        return MCPToolResult.error(f"Lỗi truy vấn thiết bị: {str(e)}")


async def get_pump_history(
    farm_id: Optional[str] = None,
    device_id: Optional[str] = None,
    days: int = 7,
) -> MCPToolResult:
    """
    Retrieve operational pump runs and irrigation execution history.
    Queries real `tool_executions` (tool_name='device.control') and `farm_logs` in PostgreSQL
    when available; only returns synthetic fixture records when EVALUATION_MODE=1 or BENCHMARK_SANDBOX_MODE=1,
    and explicitly labels data provenance so synthetic data is never disguised as real-time telemetry.
    """
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    from datetime import datetime, timezone, timedelta
    now = datetime.now(timezone.utc)

    if os.getenv("EVALUATION_MODE") == "1" or os.getenv("BENCHMARK_SANDBOX_MODE") == "1":
        records = [
            {
                "id": f"pump-run-{i}",
                "device_id": device_id or "pump-md2-01",
                "farm_id": target_farm_id,
                "start_time": (now - timedelta(days=i, hours=2)).isoformat(),
                "end_time": (now - timedelta(days=i, hours=1, minutes=35)).isoformat(),
                "duration_minutes": 25,
                "water_volume_liters": 1250.0,
                "flow_rate_lpm": 50.0,
                "triggered_by": "AUTO_SCHEDULE_FAO56" if i % 2 == 0 else "MANUAL_OPERATOR",
                "status": "COMPLETED_SANDBOX_FIXTURE",
                "is_simulated": True,
            }
            for i in range(1, min(max(days, 1) + 1, 8))
        ]
        return MCPToolResult.json_result({
            "farm_id": target_farm_id,
            "device_id": device_id,
            "days_queried": days,
            "total_records": len(records),
            "history": records,
            "provenance": {
                "source": "sandbox_fixture_pump_history",
                "data_origin": "SYNTHETIC_FIXTURE",
                "is_simulated": True,
                "is_realtime": False,
                "queried_at": now.isoformat(),
            },
        })

    # Production DB query against tool_executions (device.control audit log)
    try:
        import asyncpg
        cutoff_ts = (now - timedelta(days=max(days, 1))).timestamp()
        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=2.0)
        rows = await conn.fetch(
            """
            SELECT execution_id, tool_name, status, started_at, duration_ms, input_data, output_data, user_id, farm_id
            FROM tool_executions
            WHERE tool_name = 'device.control'
              AND (farm_id = $1 OR farm_id IS NULL)
              AND started_at >= $2
            ORDER BY started_at DESC
            LIMIT 50
            """,
            str(target_farm_id),
            cutoff_ts,
        )
        await conn.close()

        real_records = []
        for r in rows:
            inp = r["input_data"] if isinstance(r["input_data"], dict) else {}
            req_dev = inp.get("device_id")
            if device_id and req_dev and str(req_dev) != str(device_id):
                continue
            real_records.append({
                "id": str(r["execution_id"]),
                "device_id": req_dev or device_id or "unknown",
                "farm_id": str(r["farm_id"] or target_farm_id),
                "action": inp.get("action", "unknown"),
                "duration_minutes": inp.get("duration_minutes"),
                "executed_at": datetime.fromtimestamp(float(r["started_at"]), tz=timezone.utc).isoformat() if r["started_at"] else None,
                "status": r["status"],
                "triggered_by_user_id": str(r["user_id"]) if r["user_id"] else None,
                "is_simulated": False,
            })

        return MCPToolResult.json_result({
            "farm_id": target_farm_id,
            "device_id": device_id,
            "days_queried": days,
            "total_records": len(real_records),
            "history": real_records,
            "provenance": {
                "source": "postgresql.tool_executions",
                "data_origin": "PRODUCTION_DB",
                "is_simulated": False,
                "is_realtime": True,
                "queried_at": now.isoformat(),
                "note": "Truy vấn từ bảng lịch sử thực thi lệnh điều khiển (tool_executions).",
            },
        })
    except Exception as e:
        return MCPToolResult.error(f"Database query failed for pump.get_history: {str(e)}")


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
                "device_id": {"type": "string", "description": "Optional monitoring station / ThingsBoard device ID or name (e.g. 'SENSOR_2', 'sensor', 'ALL')"},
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
        name="device.get_detail",
        description="Lấy thông tin chi tiết cấu hình, trạng thái kết nối và metadata của một thiết bị IoT.",
        handler=get_device_detail,
        input_schema=ToolInputSchema(
            properties={
                "device_id": {"type": "string", "description": "UUID hoặc mã/tên thiết bị"},
                "farm_id": {"type": "string", "description": "Farm UUID (tùy chọn)"},
            },
            required=["device_id"],
        ),
        required_permission="device.view",
        aliases=["database.get_device_detail"],
        additional_search_text="chi tiết thiết bị cấu hình firmware trạng thái kết nối sensor controller device detail",
        tags=["devices", "hardware", "iot"],
    )
    tool_registry.register(
        name="pump.get_history",
        description="Truy xuất lịch sử vận hành bật/tắt của máy bơm tưới, thời gian chạy và lưu lượng nước đã tưới.",
        handler=get_pump_history,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (tùy chọn)"},
                "device_id": {"type": "string", "description": "Mã thiết bị bơm (tùy chọn)"},
                "days": {"type": "integer", "description": "Số ngày lịch sử cần truy vấn (mặc định 7)", "default": 7},
            },
            required=[],
        ),
        required_permission="device.view",
        aliases=["irrigation.pump_history", "database.get_pump_history"],
        additional_search_text="lịch sử bơm nhật ký tưới thời gian tưới lưu lượng nước pump history irrigation logs",
        tags=["pump", "irrigation", "telemetry", "history"],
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
                "device_id": {"type": "string", "description": "Device UUID or identifier"},
                "action": {"type": "string", "description": "Action to perform: 'on' or 'off'"},
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "soil_moisture_pct": {"type": "number", "description": "Optional current soil moisture (% VWC) for safety interlock validation"},
                "forecast_rain_mm": {"type": "number", "description": "Optional forecast rainfall (mm) for safety interlock validation"},
                "duration_minutes": {"type": "number", "description": "Optional pump runtime duration in minutes (max 60)"},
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