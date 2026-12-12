"""
Database Tool - PostgreSQL queries through MCP.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.core.config import get_settings
from app.models.enums import AlarmSeverity

logger = logging.getLogger(__name__)


def _enforce_farm_scope(requested_farm_id: Optional[str]) -> str:
    from app.mcp.core.context import current_tool_context
    ctx = current_tool_context.get()
    if not ctx:
        raise ValueError("Security Error: Missing ToolExecutionContext")
        
    target_farm_id = requested_farm_id or (str(ctx.active_farm_id) if ctx.active_farm_id else None)
    if (not target_farm_id or target_farm_id == "00000000-0000-0000-0000-000000000000") and len(ctx.allowed_farm_ids or []) == 1:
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

    try:
        import asyncpg
        from datetime import datetime, timezone, timedelta
        from uuid import UUID

        db_url = get_settings().async_database_url.replace("+asyncpg", "")

        query = """
            SELECT t.id, t.device_id, d.name AS station_name, t.farm_id, t.temperature, t.humidity,
                   t.soil_moisture, t.soil_temperature, t.ph, t.ec, t.npk_n, t.npk_p, t.npk_k,
                   t.light, t.recorded_at
            FROM telemetry t
            LEFT JOIN devices d ON t.device_id = d.id
            WHERE t.farm_id = $1
              AND t.recorded_at >= NOW() - INTERVAL '{} hours'
            ORDER BY t.recorded_at DESC
            LIMIT 100
        """.format(max(int(hours or 24), 1))

        def _serialize(obj):
            if isinstance(obj, datetime):
                return obj.isoformat()
            if isinstance(obj, UUID):
                return str(obj)
            return obj

        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()
        clean_results = []

        # 1. Try live ThingsBoard hardware history via telemetry_service (automatically INSERTs replica into PostgreSQL
        #    and automatically falls back to PostgreSQL public.telemetry if ThingsBoard Cloud is offline/unreachable)
        from app.core.database import get_session_context
        from app.services.telemetry_service import get_hardware_history

        start_dt = now_dt - timedelta(hours=max(int(hours or 24), 1))
        tb_filter = None if (not device_id or str(device_id).upper() == "ALL") else str(device_id)
        tb_res = {}
        try:
            async with get_session_context() as db_session:
                tb_res = await get_hardware_history(
                    db=db_session,
                    start=start_dt,
                    end=now_dt,
                    limit=100,
                    farm_id=UUID(target_farm_id),
                    tb_device_id=tb_filter,
                )
        except Exception as tb_err:
            logger.warning("get_hardware_history failed (%s); falling back to direct PostgreSQL query.", tb_err)

        tb_items = tb_res.get("items") or []
        tb_latest = tb_res.get("latest") or {}
        tb_devices = tb_res.get("devices") or []
        tb_source = tb_res.get("source") or "thingsboard_live"
        is_hist_window_fb = bool(tb_res.get("is_historical_window_fallback", False))
        station_names = ", ".join([d.get("name", "") for d in tb_devices if d.get("name")]) or (device_id or "ThingsBoard Station")
        station_tb_ids = ", ".join([d.get("tb_id", "") for d in tb_devices if d.get("tb_id")]) or (device_id or "")

        dev_by_name = {
            str(d.get("name", "")).strip().lower(): d
            for d in tb_devices
            if isinstance(d, dict) and d.get("name")
        }
        dev_by_tb = {
            str(d.get("tb_id", "")).strip().lower(): d
            for d in tb_devices
            if isinstance(d, dict) and d.get("tb_id")
        }

        for idx, pt in enumerate(tb_items):
            has_metric = any(
                pt.get(k) is not None
                for k in ("soil_moisture", "temperature", "humidity", "soil_temperature", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k", "light")
            )
            if not has_metric:
                continue

            reported_list = pt.get("devices_reported") or []
            single_station_name = (
                pt.get("station_name")
                or (reported_list[0] if len(reported_list) == 1 else ", ".join(reported_list))
                or station_names
            )
            matched_dev = (
                dev_by_tb.get(str(pt.get("tb_device_id") or "").strip().lower())
                or dev_by_name.get(str(single_station_name).strip().lower())
            )
            single_device_id = (
                pt.get("tb_device_id")
                or (matched_dev.get("tb_id") if matched_dev else None)
                or (matched_dev.get("id") if matched_dev else None)
                or (device_id if (device_id and str(device_id).upper() != "ALL") else None)
                or single_station_name
            )
            dev_is_online = bool(matched_dev.get("is_online", False)) if matched_dev else False
            in_req_win = bool(pt.get("in_requested_window", not is_hist_window_fb))
            data_freshness = "IN_REQUESTED_WINDOW" if in_req_win else "STALE_OUT_OF_WINDOW"

            clean_results.append({
                "id": f"tb-{pt.get('timestamp', idx)}-{single_station_name}",
                "device_id": single_device_id,
                "tb_device_id": single_device_id,
                "station_name": single_station_name,
                "farm_id": target_farm_id,
                "is_online": dev_is_online,
                "in_requested_window": in_req_win,
                "data_freshness": data_freshness,
                "temperature": pt.get("temperature"),
                "humidity": pt.get("humidity"),
                "soil_moisture": pt.get("soil_moisture"),
                "soil_temperature": pt.get("soil_temperature") if pt.get("soil_temperature") is not None else pt.get("soil_temp"),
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
                    "source": tb_source if tb_source != "thingsboard" else "thingsboard_live",
                    "is_simulated": False,
                    "is_offline_fallback": bool(tb_res.get("is_offline_fallback", False)),
                    "is_historical_window_fallback": not in_req_win,
                    "in_requested_window": in_req_win,
                    "data_freshness": data_freshness,
                    "device_online": dev_is_online,
                    "query_timestamp": now_iso,
                    "measurement_timestamp": pt.get("recorded_at") or pt.get("iso_timestamp"),
                    "hours_requested": hours,
                    "environment": "LIVE_FALLBACK" if tb_res.get("is_offline_fallback") else "LIVE",
                    "devices": tb_devices if idx == 0 else [],
                },
            })

        if clean_results:
            return MCPToolResult.json_result(clean_results)

        # 2. Direct PostgreSQL `public.telemetry` fallback (window first, then latest historical records if window empty)
        conn = await asyncpg.connect(db_url, timeout=1.5)
        rows = await conn.fetch(query, target_farm_id)
        _database_receipt('Telemetry trong cửa sổ truy vấn',target_farm_id,count=len(rows),
                          filters={'hours':hours,'device_id':device_id})
        if not rows:
            fallback_sql = """
                SELECT t.id, t.device_id, d.name AS station_name, t.farm_id, t.temperature, t.humidity,
                       t.soil_moisture, t.soil_temperature, t.ph, t.ec, t.npk_n, t.npk_p, t.npk_k,
                       t.light, t.recorded_at
                FROM telemetry t
                LEFT JOIN devices d ON t.device_id = d.id
                WHERE t.farm_id = $1
                ORDER BY t.recorded_at DESC
                LIMIT 100
            """
            rows = await conn.fetch(fallback_sql, target_farm_id)
            _database_receipt('Telemetry lịch sử gần nhất — fallback ngoài cửa sổ',target_farm_id,count=len(rows),
                              filters={'device_id':device_id,'limit':100,'outside_requested_window':True})
        await conn.close()

        results = [dict(row) for row in rows]
        for r in results:
            item = {k: _serialize(v) for k, v in r.items()}
            if device_id and str(device_id).upper() != "ALL":
                req_d = str(device_id).lower()
                if req_d not in (str(item.get("device_id", "")).lower(), str(item.get("station_name", "")).lower()):
                    continue
            item["provenance"] = {
                "source": "postgresql_fallback",
                "is_simulated": False,
                "is_offline_fallback": True,
                "query_timestamp": now_iso,
                "environment": "LIVE_FALLBACK",
            }
            clean_results.append(item)

        if clean_results:
            return MCPToolResult.json_result(clean_results)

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
        logger.warning(f"Database query error: {e}")
        return MCPToolResult.error(f"Database query failed: {str(e)}")


def _database_receipt(entity, farm_id, *, count=None, filters=None, unavailable=False):
    """Receipt beside an actual asyncpg query; ORM engine hooks cannot see it."""
    from app.citations.provenance import record_source
    record_source('database',entity,provider='PostgreSQL · asyncpg',
        state='unavailable' if unavailable else 'queried',
        scope={'farm_id':farm_id,'filters':filters or {}},
        fields=[] if count is None else [{'parameter':'returned_count','value':count}],
        limitations=['Thời điểm truy xuất không phải thời điểm cập nhật từng bản ghi.'])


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
        _database_receipt('Danh sách thiết bị',target_farm_id,count=len(rows),filters={'status':status})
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
        _database_receipt('Danh sách thiết bị',target_farm_id,filters={'status':status},unavailable=True)
        return MCPToolResult.error(f"Database query failed: {str(e)}")


async def get_alarms(
    farm_id: Optional[str] = None,
    severity: Optional[str] = None,
) -> MCPToolResult:
    """Get active alarms from PostgreSQL."""
    if severity:
        severity=severity.lower()
        if severity=='all':severity=None
        elif severity not in {s.value for s in AlarmSeverity}:
            return MCPToolResult.error('INVALID_ALARM_SEVERITY: Mức cảnh báo không hợp lệ; chưa truy vấn.')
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
        _database_receipt('Cảnh báo chưa giải quyết',target_farm_id,count=len(rows),filters={'severity':severity,'resolved':False})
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
        _database_receipt('Cảnh báo chưa giải quyết',target_farm_id,filters={'severity':severity,'resolved':False},unavailable=True)
        return MCPToolResult.error(f"Database query failed: {str(e)}")


async def control_device(
    device_id: str,
    action: str,
    farm_id: Optional[str] = None,
    soil_moisture_pct: Optional[float] = None,
    forecast_rain_mm: Optional[float] = None,
    duration_minutes: Optional[float] = None,
    context: Optional[Dict[str, Any]] = None,
    channel_id: Optional[str] = None,
    control_binding_hash: Optional[str] = None,
) -> MCPToolResult:
    """
    Control a physical IoT device (turn on/off) with mandatory
    IoTSafetyInterlock verification and DeviceCommandService integration.
    """
    try:
        target_farm_id = _enforce_farm_scope(farm_id)
    except ValueError as e:
        return MCPToolResult.error(str(e))

    from app.mcp.core.context import current_tool_context
    from app.guardrails.iot_safety_interlock import IoTSafetyInterlock
    from datetime import datetime, timezone

    ctx = current_tool_context.get()
    user_role = ctx.user_role if ctx else "UNKNOWN"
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

    from app.core.action_confirmation import has_execution_grant
    from app.mcp.core.operational_policy import public_error, load_target, current_safety, current_rain
    bound_args = dict(device_id=device_id, action=action, farm_id=target_farm_id, duration_minutes=duration_minutes)
    if channel_id is not None: bound_args['channel_id'] = channel_id
    if control_binding_hash is not None: bound_args['control_binding_hash'] = control_binding_hash
    if not has_execution_grant('device.control', bound_args):
        return public_error('APPROVAL_REQUIRED')
    try:
        farm, db_device = await load_target('device.control', bound_args, ctx)
    except ValueError as error:
        return public_error(str(error))
    try:
        soil_moisture_pct = await current_safety(target_farm_id,db_device.id)
    except Exception:
        soil_moisture_pct = None
    try:
        forecast_rain_mm = await current_rain(target_farm_id)
    except Exception:
        forecast_rain_mm = None

    # 3. Evaluate IoTSafetyInterlock
    eval_res = IoTSafetyInterlock.evaluate_control_request(
        device_id=device_id,
        device_type="pump",
        action="on" if is_turning_on else "off",
        soil_moisture_pct=soil_moisture_pct,
        forecast_rain_mm=forecast_rain_mm,
        user_role=user_role,
        is_confirmed=True,
        manual_request=True,
    )
    if not eval_res.get('allowed', False):
        return public_error(next(iter(eval_res.get('interlocks_triggered') or []), 'SAFETY_BLOCKED'))

    # 4. Dispatch via DeviceCommandService._dispatch_rpc (no fake success if TB fails)
    now_iso = datetime.now(timezone.utc).isoformat()
    try:
        from app.services.device_command_service import DeviceCommandService
        svc = DeviceCommandService()
        meta = db_device.metadata_ or {}
        from app.services.pump_control_mapping import control_binding
        binding = control_binding(db_device, channel_id)
        target_tb_id = binding['tb_device_id'] if binding else None
        if not target_tb_id:
            return public_error('DEVICE_TRANSPORT_UNCONFIGURED', 'Bơm này chưa được cấu hình kết nối điều khiển.')
        from app.core.action_confirmation import approved_execution
        grant=approved_execution.get()
        tb_res = await svc._dispatch_control(device_id=target_tb_id,enabled=is_turning_on,db_device=db_device,
            duration_minutes=duration_minutes,channel_id=channel_id,user_id=str(ctx.user_id),
            approval_id=getattr(grant,'action_id',None),session_id=ctx.conversation_id)
        telemetry_observed = bool(tb_res.get("observed", False))
        if grant and tb_res.get('cycle') and getattr(grant,'interaction',None):
            grant.interaction['cycle']=tb_res['cycle']
            grant.interaction['rpc_accepted_at']=tb_res['cycle']['rpc_accepted_at']
        observed_state_val = tb_res.get("observed_state") or (
            ("on" if is_turning_on else "off") if telemetry_observed else "UNVERIFIED_AWAITING_TELEMETRY"
        )
        return MCPToolResult.json_result({
            "status": tb_res.get("status", "transport_accepted"),
            "execution_state": "OBSERVED_TELEMETRY" if telemetry_observed else "ACKNOWLEDGED_BY_TRANSPORT",
            "state_lifecycle": {
                "requested": True,
                "acknowledged": True,
                "observed": telemetry_observed,
                "observed_state": observed_state_val,
            },
            "hardware_actuated": True if telemetry_observed else None,
            "device_id": device_id,
            "action": "on" if is_turning_on else "off",
            "duration_minutes": duration_minutes,
            "cycle":tb_res.get('cycle'),
            "farm_id": target_farm_id,
            "soil_moisture_verified_pct": soil_moisture_pct,
            "interlock_evaluation": eval_res,
            "transport_response": tb_res,
            "provenance": {
                "data_origin": "SIMULATOR" if tb_res.get('is_simulated') else "THINGSBOARD_LIVE_RPC",
                "service": "DeviceCommandService",
                "is_simulated": bool(tb_res.get('is_simulated', False)),
                "is_realtime": True,
                "executed_at": now_iso,
            },
            "message": tb_res.get("message", f"Đã gửi lệnh {action} tới thiết bị {device_id} qua ThingsBoard."),
        })
    except ValueError as exc:
        return public_error(str(exc))
    except Exception:
        return public_error('TRANSPORT_DISPATCH_FAILED', 'Chưa gửi được lệnh điều khiển tới bơm. Bạn hãy kiểm tra kết nối thiết bị rồi thử lại.')


async def get_pump_history(
    farm_id: Optional[str] = None, device_id: Optional[str] = None,
    days: int = 7, hours: Optional[int] = None, channel_id: Optional[str] = None,
    start_ts: Optional[int] = None, end_ts: Optional[int] = None,
) -> MCPToolResult:
    """Read observed pump state from the station's verified telemetry channel."""
    from app.mcp.core.operational_policy import load_target, public_error
    from app.mcp.core.context import current_tool_context
    from app.services.pump_history import observed_pump_history
    try:
        args = {"farm_id": farm_id, "device_id": device_id, "days": days,
                "hours": hours, "channel_id": channel_id, "start_ts": start_ts, "end_ts": end_ts}
        farm, device = await load_target('pump.get_history', args, current_tool_context.get())
        return MCPToolResult.json_result(await observed_pump_history(farm, device, args))
    except ValueError as error:
        return public_error(str(error))
    except Exception:
        logger.exception('pump_history service failure')
        return public_error('TELEMETRY_SERVICE_UNAVAILABLE')


def register_database_tools() -> None:
    """Register database tools with the MCP tool registry."""
    tool_registry.register(
        name="database.query_sensors",
        operation_kind="sensor_read",
        description=(
            "Query actual current or historical ThingsBoard sensor readings for a farm. "
            "Not for recommended cultivation conditions, suitable soil pH, slope, or ideal "
            "temperature/moisture ranges; use knowledge.search for agronomic requirements."
        ),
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
        additional_search_text="độ ẩm đất độ ẩm không khí nhiệt độ pH EC mới nhất cảm biến soil moisture air humidity temperature acidity conductivity latest actual readings telemetry ThingsBoard lịch sử sensor đo đạc vwc trạm đo",
        tags=["telemetry", "sensor", "soil_moisture", "iot"],
        pin=True,
    )
    tool_registry.register(
        name="database.get_devices",
        operation_kind="device_inventory",
        description="Liệt kê thiết bị và trạng thái ONLINE/OFFLINE đã lưu của trang trại. List devices filtered by status; database status is not a fresh ThingsBoard connectivity probe.",
        handler=get_devices,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "status": {"type": "string", "description": "Optional status filter"},
            },
            required=[],
        ),
        required_permission="device.view",
        additional_search_text="danh sách thiết bị trạng thái đang offline online mất kết nối ngoại tuyến device inventory status disconnected sensor controller trạm quan trắc ThingsBoard devices",
        tags=["devices", "hardware", "iot"],
    )
    tool_registry.register(
        name="pump.get_history",
        operation_kind="history_read",
        description="Đọc lịch sử trạng thái bật/tắt bơm quan sát từ telemetry ThingsBoard của thiết bị bơm hoặc kênh bơm trên trạm đa chức năng. Không gửi lệnh và không dùng nhật ký lệnh thay lịch sử trạng thái.",
        handler=get_pump_history,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (tùy chọn)"},
                "device_id": {"type": "string", "description": "UUID thiết bị vật lý mang telemetry bơm (có thể là sensor_node)"},
                "channel_id": {"type": "string", "description": "Kênh bơm đã xác minh trong thiết bị"},
                "start_ts": {"type": "integer", "description": "Mốc bắt đầu epoch ms cố định do backend xác định"},
                "end_ts": {"type": "integer", "description": "Mốc kết thúc epoch ms cố định do backend xác định"},
                "days": {"type": "integer", "description": "Số ngày lịch sử cần truy vấn (mặc định 7)", "default": 7},
                "hours": {"type": "integer", "description": "Số giờ lịch sử cần truy vấn (tùy chọn, ưu tiên hơn days nếu được cung cấp)"},
            },
            required=[],
        ),
        required_permission="telemetry.view",
        aliases=["irrigation.pump_history", "database.get_pump_history"],
        additional_search_text="lịch sử bơm nhật ký tưới thời gian tưới lưu lượng nước pump history irrigation logs",
        tags=["pump", "irrigation", "telemetry", "history"],
    )
    tool_registry.register(
        name="database.get_alarms",
        operation_kind="alarm_read",
        description="Get active alarms from the database",
        handler=get_alarms,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "severity": {"type": "string", "description": "Lọc mức cảnh báo; bỏ trống hoặc all để lấy mọi mức.", "enum": [s.value for s in AlarmSeverity]+["all"]},
            },
            required=[],
        ),
        required_permission="alarm.view",
        additional_search_text="cảnh báo sự cố ngập úng khô hạn alarms telemetry threshold",
        tags=["alarms", "alerts", "telemetry"],
    )
    tool_registry.register(
        name="device.control",
        operation_kind="pump_control",
        description="Bật/tắt bơm hoặc thiết bị theo yêu cầu điều khiển, ví dụ bật bơm trong 1 phút. duration_minutes là thời lượng vận hành, không phải cửa sổ lịch sử. Backend giải quyết đối tượng, kiểm tra mapping/tự dừng và yêu cầu xác nhận trước RPC. Không đọc lịch sử hoặc tự quyết định có cần tưới.",
        handler=control_device,
        input_schema=ToolInputSchema(
            properties={
                "device_id": {"type": "string", "description": "Device UUID or identifier"},
                "action": {"type": "string", "description": "Action to perform: 'on' or 'off'"},
                "farm_id": {"type": "string", "description": "Farm UUID (optional, inferred from context)"},
                "soil_moisture_pct": {"type": "number", "description": "Optional current soil moisture (% VWC) for safety interlock validation"},
                "forecast_rain_mm": {"type": "number", "description": "Optional forecast rainfall (mm) for safety interlock validation"},
                "duration_minutes": {"type": "number", "description": "Optional pump runtime duration in minutes (max 60)"},
                "channel_id": {"type": "string", "description": "Backend-validated pump control channel"},
                "control_binding_hash": {"type": "string", "description": "Backend-owned approval binding fingerprint"},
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
