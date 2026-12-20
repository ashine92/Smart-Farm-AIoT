"""ThingsBoard telemetry reader for dashboard history."""

import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Optional
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_context
from app.models.device import Device
from app.models.telemetry import Telemetry
from app.models.enums import DeviceStatus
from app.core.tb_auth import get_tb_token

logger = logging.getLogger(__name__)
VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
SENSOR_FIELDS = (
    "temperature",
    "humidity",
    "soil_moisture",
    "soil_temperature",
    "soil_temp",
    "ph",
    "ec",
    "salinity",
    "npk_n",
    "npk_p",
    "npk_k",
    "light",
    "pump",
)


def _metadata_value(payload: dict | None, *keys: str):
    """Return the first non-empty metadata value from a set of candidate keys."""
    if not isinstance(payload, dict):
        return None
    for key in keys:
        if key in payload and payload.get(key) not in (None, ""):
            return payload.get(key)
        alt_candidates = (key, key.lower(), key.upper(), key.replace("_", ""), key.replace("_", "").lower())
        for alt in alt_candidates:
            if alt in payload and payload.get(alt) not in (None, ""):
                return payload.get(alt)
    return None


def thingsboard_device_id(device):
    meta = getattr(device, 'metadata_', None) or {}
    value = _metadata_value(meta, 'thingsboard_id', 'thingsboard_device_id', 'tb_device_id',
                            'device_id', 'thingsboardDeviceId', 'tbId') or getattr(device, 'tb_id', None)
    return str(value) if value else None


def _device_status_is_online(device: Device) -> bool:
    """Return whether the device is in an online state from either the SQL status field or metadata."""
    status = getattr(device, "status", None)
    if status is not None:
        status_value = str(status).lower()
        if status_value in {"online", "active", "connected"}:
            return True
        if status_value in {"offline", "inactive", "disconnected"}:
            return False

    metadata = device.metadata_ if isinstance(device.metadata_, dict) else {}
    for key in ("status", "device_status", "online", "is_online", "active"):
        value = metadata.get(key)
        if value is None:
            continue
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            status_value = value.lower()
            if status_value in {"online", "active", "connected"}:
                return True
            if status_value in {"offline", "inactive", "disconnected"}:
                return False
    return bool(device.is_active)


async def _thingsboard_device_is_active(device_id: str, token: str | None = None) -> bool:
    """Check if the ThingsBoard device has transmitted telemetry recently (within 6 minutes)."""
    if not device_id:
        return False
    settings = get_settings()
    if token is None:
        token = await get_tb_token()
    if not token:
        return False

    try:
        async with httpx.AsyncClient(timeout=settings.thingsboard_request_timeout_seconds) as client:
            ts_url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{device_id}/values/timeseries"
            ts_resp = await client.get(
                ts_url,
                params={"keys": "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,light,pump,ec,conductivity,salinity,npk_n,npk_p,npk_k", "limit": 1},
                headers={"X-Authorization": f"Bearer {token}"},
            )
            if ts_resp.status_code == 200:
                ts_data = ts_resp.json()
                latest_ts = 0

                # Case 1: List format (e.g. mock or attributes list [{"key": "active", "value": True}])
                if isinstance(ts_data, list):
                    for item in ts_data:
                        if isinstance(item, dict):
                            if item.get("key") == "active":
                                return bool(item.get("value"))
                            if "ts" in item:
                                latest_ts = max(latest_ts, int(item.get("ts", 0)))

                # Case 2: Dict format (standard ThingsBoard timeseries response)
                elif isinstance(ts_data, dict):
                    if "active" in ts_data:
                        active_val = ts_data["active"]
                        if isinstance(active_val, bool):
                            return active_val
                        if isinstance(active_val, list) and active_val and isinstance(active_val[0], dict):
                            return bool(active_val[0].get("value"))
                    for points in ts_data.values():
                        if isinstance(points, list) and points and isinstance(points[0], dict):
                            latest_ts = max(latest_ts, int(points[0].get("ts", 0)))

                if latest_ts > 0:
                    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
                    return (now_ms - latest_ts) <= 6 * 60 * 1000
            return False
    except (httpx.HTTPError, OSError):
        return False


async def resolve_active_thingsboard_device(db=None, farm_id: UUID | None = None) -> dict | None:
    """Prefer the active device entry stored in the database over the global env default.
    Startup telemetry must only use ThingsBoard devices whose `active` flag is true.
    """
    if db is None:
        async with get_session_context() as db_session:
            return await resolve_active_thingsboard_device(db_session, farm_id)

    query = select(Device)
    if farm_id:
        query = query.where(Device.farm_id == farm_id)

    result = await db.execute(query)
    devices = result.scalars().all()

    token = await get_tb_token()
    online_candidates = []

    for device in devices:
        if not device.is_active:
            continue
        metadata = device.metadata_ if isinstance(device.metadata_, dict) else {}
        device_id = thingsboard_device_id(device)
        if not device_id:
            continue
        access_token = _metadata_value(metadata, "access_token", "thingsboard_access_token", "device_access_token", "tb_access_token", "token")
        entry = {
            "device_id": str(device_id),
            "access_token": str(access_token) if access_token else None,
            "name": device.name,
        }
        if token and await _thingsboard_device_is_active(str(device_id), token):
            online_candidates.append(entry)

    return online_candidates[0] if online_candidates else None


SENSOR_ALIASES = {
    # Firmware contract (firmware/stm32/BANCHINH/Core/Src/main.c, MQTT JSON payload):
    #   "temperature" = RS485 soil probe temperature (soil_temp), "sht_temp"/"sht_hum" = SHT30 air sensor.
    # Each ThingsBoard key therefore maps to exactly ONE canonical field (no air/soil overlap).
    "temperature": ("sht_temp", "air_temp", "air_temperature", "ambient_temp"),
    "humidity": ("sht_hum", "air_hum", "hum", "humidity", "Humidity"),
    "soil_moisture": ("moisture", "soil_moisture", "soilMoisture", "soil_hum"),
    "soil_temperature": ("soil_temp", "soil_temperature", "soilTemp", "soilTemperature", "temperature_soil", "soil_temperature_c", "temperature", "Temperature"),
    "soil_temp": ("soil_temp", "soil_temperature", "soilTemp", "soilTemperature", "temperature_soil", "soil_temperature_c", "temperature", "Temperature"),
    "ph": ("pH", "ph", "soil_ph"),
    "ec": ("conductivity", "ec", "EC", "soil_ec", "soil_ec_value"),
    "salinity": ("salinity", "soil_salinity"),
    "npk_n": ("nitrogen", "npk_n", "soil_nitrogen", "N", "n"),
    "npk_p": ("phosphorus", "npk_p", "soil_phosphorus", "P", "p"),
    "npk_k": ("potassium", "npk_k", "soil_potassium", "K", "k"),
    "light": ("light", "light_level", "Light"),
    "co2": ("co2", "CO2"),
    "battery": ("battery", "bat", "vbatt"),
    "rssi": ("rssi", "signal"),
    "pump": ("pump", "pump_status", "pumpState", "pumpStatus", "pump_state", "setValue", "setPump"),
}


def _measured_log_items(points_by_key: dict, limit: int) -> list[dict]:
    """Keep actual timestamped values separate from chart carry-forward values."""
    return [
        {**point, "devices_reported": sorted(point.get("devices_reported", []))}
        for _, point in sorted(points_by_key.items(), key=lambda entry: entry[0][0], reverse=True)[:limit]
    ]


def _sensor_values(payload: dict) -> dict:
    normalized = {str(key).lower(): value for key, value in payload.items()}
    values = {}
    for field, aliases in SENSOR_ALIASES.items():
        for alias in aliases:
            value = payload.get(alias, normalized.get(alias.lower()))
            if value is not None:
                try:
                    parsed = _parse_pump_value(value) if field == 'pump' else float(value)
                    if parsed is not None:
                        values[field] = parsed
                    elif field == 'pump':
                        continue
                except (TypeError, ValueError):
                    logger.warning("Ignoring non-numeric sensor value for %s", field)
                break
    return values


def _recorded_at(payload: dict) -> datetime:
    raw = payload.get("timestamp", payload.get("ts"))
    if raw is None:
        return datetime.now(timezone.utc)
    value = float(raw)
    if value > 10_000_000_000:
        value /= 1000
    return datetime.fromtimestamp(value, timezone.utc)


async def _thingsboard_history(
    start: datetime,
    end: datetime,
    limit: int,
    device_id: str | None = None,
) -> list[dict] | None:
    """Return normalized TB history for the selected device or the shared default config."""
    settings = get_settings()
    target_device_id = (device_id or settings.thingsboard_device_id or "").strip()
    if not target_device_id:
        return None
    try:
        token = await get_tb_token()
        if not token:
            return None
        url = (
            f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
            f"{target_device_id}/values/timeseries"
        )
        async with httpx.AsyncClient(timeout=settings.thingsboard_request_timeout_seconds) as client:
            response = await client.get(
                url,
                params={
                    "keys": ",".join(dict.fromkeys(alias for aliases in SENSOR_ALIASES.values() for alias in aliases)),
                    "startTs": int(start.timestamp() * 1000),
                    "endTs": int(end.timestamp() * 1000),
                    "limit": limit,
                },
                headers={"X-Authorization": f"Bearer {token}"},
            )
            response.raise_for_status()
            series = response.json()
    except (httpx.HTTPError, OSError):
        return None

    points: dict[int, dict] = {}
    for field, aliases in SENSOR_ALIASES.items():
        for alias in aliases:
            for point in series.get(alias, []):
                timestamp = int(point["ts"])
                p = points.setdefault(timestamp, {"timestamp": timestamp})
                val = float(point["value"])
                if field not in p:
                    p[field] = val
                elif p[field] == 0.0 and val != 0.0:
                    p[field] = val

    # Forward-Fill (LOCF - Last Observation Carried Forward)
    sorted_ts = sorted(points.keys())
    last_known: dict[str, float] = {}
    forward_filled: list[dict] = []
    for ts in sorted_ts:
        pt = dict(points[ts])
        for field in SENSOR_ALIASES.keys():
            if field in pt:
                last_known[field] = pt[field]
            elif field in last_known:
                pt[field] = last_known[field]
        forward_filled.append(pt)

    forward_filled.reverse()
    return forward_filled[:limit]



def _parse_pump_value(raw_val) -> float | None:
    """Normalize ThingsBoard pump telemetry values (bool/str/int/float) to 1.0 or 0.0."""
    if isinstance(raw_val, bool):
        return 1.0 if raw_val else 0.0
    s = str(raw_val).strip().lower()
    if s in ("true", "1", "1.0", "on", "open", "enabled"):
        return 1.0
    if s in ("false", "0", "0.0", "off", "close", "closed", "disabled"):
        return 0.0
    try:
        import math
        value = float(s)
        return (1.0 if value > 0.5 else 0.0) if math.isfinite(value) else None
    except (TypeError, ValueError):
        return None


def compute_pump_runtime_analytics(
    items: list[dict],
    start: datetime,
    end: datetime,
    latest_pump_value: float | None = None,
) -> dict:
    """
    Computes Pump Runtime Ratio (%) and step timeline mathematically based on timestamp intervals.
    Formula:
        Runtime Ratio = (ON Duration / Valid Observation Duration) * 100%
    Never uses sample counting.
    """
    start_ts = int(start.timestamp() * 1000)
    end_ts = int(end.timestamp() * 1000)
    total_window_ms = max(0, end_ts - start_ts)
    total_window_sec = total_window_ms / 1000.0

    pump_pts = []
    for it in items:
        ts = it.get("timestamp")
        val = it.get("pump")
        if ts is not None and val is not None:
            state = 1 if float(val) > 0.5 else 0
            pump_pts.append((int(ts), state))

    pump_pts.sort(key=lambda x: x[0])

    if not pump_pts:
        cur_status = "UNKNOWN"
        if latest_pump_value is not None:
            cur_status = "ON" if float(latest_pump_value) > 0.5 else "OFF"
        return {
            "current_status": cur_status,
            "last_known_state": cur_status,
            "on_duration_seconds": 0.0,
            "observation_duration_seconds": total_window_sec,
            "runtime_ratio_pct": 0.0,
            "timeline": [],
        }

    last_sample_ts, last_state = pump_pts[-1]
    now_ts = int(datetime.now(timezone.utc).timestamp() * 1000)
    is_stale = (now_ts - last_sample_ts) > 900_000

    last_known_state = "ON" if last_state == 1 else "OFF"
    current_status = "STALE" if is_stale else last_known_state

    clamped_pts = []
    for ts, state in pump_pts:
        t_clamped = max(start_ts, min(end_ts, ts))
        clamped_pts.append((t_clamped, state))

    if clamped_pts[0][0] > start_ts:
        clamped_pts.insert(0, (start_ts, clamped_pts[0][1]))

    on_ms = 0
    timeline = []
    for i in range(len(clamped_pts)):
        t_curr, state_curr = clamped_pts[i]
        timeline.append({
            "timestamp": t_curr,
            "state": state_curr,
            "status": "ON" if state_curr == 1 else "OFF",
        })
        if i < len(clamped_pts) - 1:
            t_next, _ = clamped_pts[i + 1]
            interval = t_next - t_curr
            if interval > 0 and state_curr == 1:
                on_ms += interval
        else:
            interval = end_ts - t_curr
            if interval > 0 and state_curr == 1:
                on_ms += interval

    on_duration_sec = round(on_ms / 1000.0, 1)
    runtime_ratio_pct = round((on_duration_sec / total_window_sec * 100), 2) if total_window_sec > 0 else 0.0
    runtime_ratio_pct = min(100.0, max(0.0, runtime_ratio_pct))

    return {
        "current_status": current_status,
        "last_known_state": last_known_state,
        "on_duration_seconds": on_duration_sec,
        "observation_duration_seconds": total_window_sec,
        "runtime_ratio_pct": runtime_ratio_pct,
        "timeline": timeline,
    }


async def _sync_telemetry_to_postgres(
    db,
    per_device_points: dict[UUID, dict[int, dict]],
    devices_by_id: dict[UUID, Device],
) -> int:
    """
    Persist a replica of ThingsBoard telemetry points into PostgreSQL `public.telemetry`.
    Avoids duplicates by checking existing `recorded_at` timestamps per device.
    """
    if not per_device_points:
        return 0

    inserted_count = 0
    try:
        for dev_uuid, ts_map in per_device_points.items():
            dev_obj = devices_by_id.get(dev_uuid)
            if not dev_obj or not getattr(dev_obj, "farm_id", None) or not ts_map:
                continue

            dt_map: dict[datetime, dict] = {}
            for ts_ms, vals in ts_map.items():
                has_sensor_val = any(
                    vals.get(k) is not None
                    for k in ("temperature", "humidity", "soil_moisture", "soil_temperature", "ph", "ec", "npk_n", "npk_p", "npk_k", "light")
                )
                if not has_sensor_val:
                    continue
                rec_dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).replace(microsecond=0)
                dt_map[rec_dt] = vals

            if not dt_map:
                continue

            min_dt = min(dt_map.keys())
            max_dt = max(dt_map.keys())
            existing_stmt = select(Telemetry.recorded_at).where(
                Telemetry.device_id == dev_uuid,
                Telemetry.recorded_at >= min_dt,
                Telemetry.recorded_at <= max_dt,
            )
            existing_res = await db.execute(existing_stmt)
            existing_Seconds = {
                int(dt.timestamp()) for dt in existing_res.scalars().all() if dt is not None
            }

            for rec_dt, vals in sorted(dt_map.items()):
                if int(rec_dt.timestamp()) in existing_Seconds:
                    continue
                db.add(
                    Telemetry(
                        device_id=dev_uuid,
                        farm_id=dev_obj.farm_id,
                        temperature=vals.get("temperature"),
                        humidity=vals.get("humidity"),
                        soil_moisture=vals.get("soil_moisture"),
                        soil_temperature=vals.get("soil_temperature") or vals.get("soil_temp"),
                        ph=vals.get("ph"),
                        ec=vals.get("ec"),
                        npk_n=vals.get("npk_n"),
                        npk_p=vals.get("npk_p"),
                        npk_k=vals.get("npk_k"),
                        light=vals.get("light"),
                        recorded_at=rec_dt,
                        is_synced_to_tb=True,
                    )
                )
                existing_Seconds.add(int(rec_dt.timestamp()))
                inserted_count += 1

        if inserted_count > 0:
            await db.commit()
            logger.info("Synced %d telemetry replica rows to PostgreSQL public.telemetry", inserted_count)
    except Exception as sync_err:
        logger.warning("Failed to sync telemetry replica to PostgreSQL: %s", sync_err)
        try:
            await db.rollback()
        except Exception:
            pass
    return inserted_count


async def _fallback_postgres_history(
    db,
    start: datetime,
    end: datetime,
    limit: int,
    farm_id: UUID | None,
    active_tb_devices: list,
    tb_device_id: str | None = None,
) -> dict:
    """
    Fallback reader that serves historical telemetry from PostgreSQL `public.telemetry`
    when ThingsBoard Cloud is unreachable, offline, or encounters an outage.
    """
    try:
        dev_map: dict[UUID, tuple[Device, str]] = {}
        for d, tb_id in active_tb_devices:
            if getattr(d, "id", None):
                dev_map[d.id] = (d, tb_id)

        stmt = select(Telemetry)
        if farm_id:
            stmt = stmt.where(Telemetry.farm_id == farm_id)
        if tb_device_id and str(tb_device_id).upper() != "ALL" and dev_map:
            stmt = stmt.where(Telemetry.device_id.in_(list(dev_map.keys())))

        window_stmt = (
            stmt.where(Telemetry.recorded_at >= start, Telemetry.recorded_at <= end)
            .order_by(Telemetry.recorded_at.desc())
            .limit(limit * max(len(dev_map), 1))
        )
        res = await db.execute(window_stmt)
        rows = res.scalars().all()

        # If no records in [start, end] window (e.g. prolonged outage), load latest available history from PostgreSQL
        is_historical_window_fallback = False
        if not rows:
            is_historical_window_fallback = True
            latest_stmt = stmt.order_by(Telemetry.recorded_at.desc()).limit(limit * max(len(dev_map), 1))
            res = await db.execute(latest_stmt)
            rows = res.scalars().all()

        start_ms = int(start.timestamp() * 1000)
        end_ms = int(end.timestamp() * 1000)
        points_by_key: dict[tuple[int, str], dict] = {}
        device_latest_ts: dict[str, int | None] = {}

        for r in rows:
            rec_dt = r.recorded_at if r.recorded_at.tzinfo else r.recorded_at.replace(tzinfo=timezone.utc)
            ts_ms = int(rec_dt.timestamp() * 1000)
            vn_dt = rec_dt.astimezone(VIETNAM_TZ)
            dev_info = dev_map.get(r.device_id)
            dev_name = dev_info[0].name if dev_info else str(r.device_id)[:8]
            tb_id_key = dev_info[1] if dev_info else str(r.device_id)

            if device_latest_ts.get(tb_id_key) is None or ts_ms > device_latest_ts[tb_id_key]:
                device_latest_ts[tb_id_key] = ts_ms

            pt = points_by_key.setdefault(
                (ts_ms, tb_id_key),
                {
                    "timestamp": ts_ms,
                    "recorded_at": vn_dt.strftime("%d-%m-%Y %H:%M:%S"),
                    "iso_timestamp": vn_dt.isoformat(),
                    "station_name": dev_name,
                    "tb_device_id": tb_id_key,
                    "device_uuid": str(r.device_id) if r.device_id else None,
                    "in_requested_window": bool(start_ms <= ts_ms <= end_ms + 60_000),
                    "devices_reported": set(),
                },
            )
            pt["devices_reported"].add(dev_name)
            for field in ("temperature", "humidity", "soil_moisture", "soil_temperature", "ph", "ec", "npk_n", "npk_p", "npk_k", "light"):
                val = getattr(r, field, None)
                if val is not None and (pt.get(field) is None or (pt.get(field) == 0.0 and val != 0.0)):
                    pt[field] = float(val)
            if pt.get("soil_temperature") is not None and pt.get("soil_temp") is None:
                pt["soil_temp"] = pt["soil_temperature"]

        log_items = _measured_log_items(points_by_key, limit)

        # Apply Forward-Fill (LOCF) chronologically PER STATION ONLY (never cross-contaminating stations)
        keys_by_station: dict[str, list[tuple[int, str]]] = {}
        for k in points_by_key.keys():
            keys_by_station.setdefault(k[1], []).append(k)
        for st_tb_id, st_keys in keys_by_station.items():
            last_known: dict[str, float] = {}
            for k in sorted(st_keys, key=lambda x: x[0]):
                pt = points_by_key[k]
                for field in ("temperature", "humidity", "soil_moisture", "soil_temperature", "soil_temp", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k", "light", "pump"):
                    if pt.get(field) is not None:
                        last_known[field] = pt[field]
                    elif field in last_known:
                        pt[field] = last_known[field]

        items = []
        for k in sorted(points_by_key.keys(), key=lambda x: x[0], reverse=True)[:limit]:
            pt = points_by_key[k]
            pt["devices_reported"] = list(pt["devices_reported"])
            for std_field in ("temperature", "humidity", "soil_moisture", "soil_temperature", "soil_temp", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k", "light", "pump"):
                if std_field not in pt:
                    pt[std_field] = None
            items.append(pt)

        latest_merged = {
            "temperature": None,
            "humidity": None,
            "soil_moisture": None,
            "soil_temperature": None,
            "soil_temp": None,
            "ph": None,
            "ec": None,
            "salinity": None,
            "npk_n": None,
            "npk_p": None,
            "npk_k": None,
            "light": None,
            "pump": None,
            "recorded_at": None,
            "timestamp": None,
        }
        for pt in items:
            for field in latest_merged.keys():
                if field in ("recorded_at", "timestamp"):
                    continue
                val = pt.get(field)
                if val is not None:
                    if latest_merged[field] is None or (field != "pump" and latest_merged[field] == 0.0 and val != 0.0):
                        latest_merged[field] = val
            if latest_merged["recorded_at"] is None and pt.get("recorded_at"):
                latest_merged["recorded_at"] = pt["recorded_at"]
                latest_merged["timestamp"] = pt.get("timestamp")

        pump_analytics = compute_pump_runtime_analytics(
            items, start, end, latest_pump_value=latest_merged.get("pump")
        )
        devices_payload = []
        for d, tb_id in active_tb_devices:
            dev_type = d.device_type.value if hasattr(d.device_type, "value") else str(getattr(d, "device_type", "") or "")
            devices_payload.append({
                "id": str(d.id) if getattr(d, "id", None) else None,
                "name": getattr(d, "name", "Station"),
                "tb_id": tb_id,
                "device_type": dev_type,
                "has_pump": False,
                "latest_ts": device_latest_ts.get(tb_id),
                "is_online": False,
            })

        return {
            "source": "postgresql_fallback",
            "log_items": log_items,
            "reporting_interval_seconds": get_settings().telemetry_reporting_interval_seconds,
            "is_offline_fallback": True,
            "farm_id": str(farm_id) if farm_id else None,
            "items": items,
            "latest": latest_merged,
            "pump_analytics": pump_analytics,
            "devices": devices_payload,
            "is_device_active": len(items) > 0,
            "message": "Đang sử dụng dữ liệu lịch sử lưu trữ tại PostgreSQL do mất kết nối hoặc không lấy được dữ liệu từ ThingsBoard Cloud.",
        }
    except Exception as fb_err:
        logger.error("PostgreSQL telemetry fallback failed: %s", fb_err)
        return {
            "source": "postgresql_fallback",
            "is_offline_fallback": True,
            "farm_id": str(farm_id) if farm_id else None,
            "items": [],
            "devices": [],
            "is_device_active": False,
        }


async def get_hardware_history(
    db,
    start: datetime,
    end: datetime,
    limit: int,
    farm_id: UUID | None,
    tb_device_id: str | None = None,
) -> dict:
    """
    Retrieve telemetry history from ThingsBoard for devices belonging to the specified farm,
    automatically persisting a replica into PostgreSQL `public.telemetry` and falling back
    to PostgreSQL historical records if ThingsBoard Cloud is unreachable or offline.
    """
    settings = get_settings()

    query = select(Device)
    if farm_id:
        query = query.where(Device.farm_id == farm_id)

    result = await db.execute(query)
    devices = result.scalars().all()

    active_tb_devices = []
    devices_by_id: dict[UUID, Device] = {}
    for d in devices:
        if getattr(d, "id", None):
            devices_by_id[d.id] = d
        metadata = d.metadata_ if isinstance(d.metadata_, dict) else {}
        tb_id = thingsboard_device_id(d)
        if not tb_id:
            continue
        if tb_device_id and str(tb_device_id).upper() != "ALL":
            req_key = str(tb_device_id).strip().lower()
            if req_key not in {
                str(tb_id).strip().lower(),
                str(getattr(d, "id", "")).strip().lower(),
                str(getattr(d, "name", "")).strip().lower(),
            }:
                continue
        if not d.is_active and not tb_device_id:
            continue
        active_tb_devices.append((d, str(tb_id)))

    if tb_device_id and not active_tb_devices:
        synthetic_dev = Device(
            name=f"Station-{str(tb_device_id)[:8]}",
            device_type="sensor_node",
            is_active=True,
        )
        active_tb_devices.append((synthetic_dev, str(tb_device_id)))

    if not active_tb_devices and settings.thingsboard_device_id:
        synthetic_dev = Device(
            name=f"Trạm vi khí hậu chính ({str(settings.thingsboard_device_id)[:8]})",
            device_type="sensor_node",
            is_active=True,
        )
        active_tb_devices.append((synthetic_dev, str(settings.thingsboard_device_id)))

    if not active_tb_devices:
        return {
            "source": "thingsboard",
            "farm_id": str(farm_id) if farm_id else None,
            "items": [],
            "devices": [],
            "is_device_active": False,
            "message": "Không có thiết bị ThingsBoard nào đang hoạt động và gửi dữ liệu cho trang trại này."
        }

    token = await get_tb_token()
    if not token:
        logger.warning("ThingsBoard token could not be obtained; falling back to PostgreSQL public.telemetry.")
        return await _fallback_postgres_history(
            db, start, end, limit, farm_id, active_tb_devices, tb_device_id=tb_device_id
        )

    all_keys = list(dict.fromkeys(alias for aliases in SENSOR_ALIASES.values() for alias in aliases))
    keys_param = ",".join(all_keys)
    start_ts = int(start.timestamp() * 1000)
    end_ts = int(end.timestamp() * 1000)

    # Dictionary: (timestamp, tb_id_key) -> { field: value, station_name, tb_device_id, devices_reported: set() }
    points_by_key: dict[tuple[int, str], dict] = {}
    per_device_points: dict[UUID, dict[int, dict]] = {}
    device_stats: dict[str, dict] = {
        tb_id: {"has_pump": False, "latest_ts": None} for _, tb_id in active_tb_devices
    }

    from app.services.pump_sources import configured_channels
    configured_pump_tb_ids = {tb_id for dev, tb_id in active_tb_devices if configured_channels(dev)}

    def _merge_series(series: dict, dev_obj: Device, tb_id_key: str) -> None:
        from app.services.pump_sources import observed_channels
        stats = device_stats.setdefault(tb_id_key, {"has_pump": False, "latest_ts": None})
        is_pump_station = not configured_pump_tb_ids or tb_id_key in configured_pump_tb_ids or bool(tb_device_id)
        stats['has_pump'] = stats['has_pump'] or bool(configured_channels(dev_obj)) or (is_pump_station and bool(observed_channels(series)))
        dev_uuid = getattr(dev_obj, "id", None)
        dev_ts_map = per_device_points.setdefault(dev_uuid, {}) if dev_uuid else None
        for field, aliases in SENSOR_ALIASES.items():
            for alias in aliases:
                for pt in series.get(alias, []):
                    raw_val = pt.get("value")
                    if raw_val is None or str(raw_val).strip() in ("", "None", "null"):
                        continue
                    ts = int(pt["ts"])
                    if stats["latest_ts"] is None or ts > stats["latest_ts"]:
                        stats["latest_ts"] = ts
                    pt_key = (ts, tb_id_key)
                    if pt_key not in points_by_key:
                        dt = datetime.fromtimestamp(ts / 1000, tz=timezone.utc).astimezone(VIETNAM_TZ)
                        points_by_key[pt_key] = {
                            "timestamp": ts,
                            "recorded_at": dt.strftime("%d-%m-%Y %H:%M:%S"),
                            "iso_timestamp": dt.isoformat(),
                            "station_name": getattr(dev_obj, "name", "Station"),
                            "tb_device_id": tb_id_key,
                            "device_uuid": str(dev_uuid) if dev_uuid else None,
                            "in_requested_window": bool(start_ts <= ts <= end_ts + 60_000),
                            "devices_reported": set(),
                        }
                    if field == "pump":
                        if not is_pump_station:
                            continue
                        parsed = _parse_pump_value(raw_val)
                        if parsed is not None:
                            points_by_key[pt_key][field] = parsed
                    else:
                        try:
                            val_float = float(raw_val)
                            if field not in points_by_key[pt_key] or (points_by_key[pt_key][field] == 0.0 and val_float != 0.0):
                                points_by_key[pt_key][field] = val_float
                            if dev_ts_map is not None:
                                dev_pt = dev_ts_map.setdefault(ts, {})
                                if field not in dev_pt or (dev_pt[field] == 0.0 and val_float != 0.0):
                                    dev_pt[field] = val_float
                        except (TypeError, ValueError):
                            pass
                    points_by_key[pt_key]["devices_reported"].add(dev_obj.name)

    async with httpx.AsyncClient(timeout=settings.thingsboard_request_timeout_seconds) as client:
        async def _fetch_window(dev_obj, tb_id_key):
            url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{tb_id_key}/values/timeseries"
            try:
                resp = await client.get(
                    url,
                    params={
                        "keys": keys_param,
                        "startTs": start_ts,
                        "endTs": end_ts,
                        "limit": limit,
                    },
                    headers={"X-Authorization": f"Bearer {token}"},
                )
                if resp.status_code == 200:
                    return dev_obj, tb_id_key, resp.json()
            except Exception as e:
                logger.error("Error querying telemetry for device %s (%s): %s", getattr(dev_obj, "name", "unknown"), tb_id_key, e)
            return dev_obj, tb_id_key, None

        for dev_obj, tb_id_key, series in await asyncio.gather(*(_fetch_window(d, tid) for d, tid in active_tb_devices)):
            if series:
                _merge_series(series, dev_obj, tb_id_key)

    # Fallback to latest available history if time window returned empty (e.g. offline since past days)
    is_historical_window_fallback = False
    if not points_by_key:
        is_historical_window_fallback = True
        async with httpx.AsyncClient(timeout=settings.thingsboard_request_timeout_seconds) as client:
            async def _fetch_latest_fb(dev_obj, tb_id_key):
                url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{tb_id_key}/values/timeseries"
                try:
                    resp = await client.get(
                        url,
                        params={"keys": keys_param, "limit": limit},
                        headers={"X-Authorization": f"Bearer {token}"},
                    )
                    if resp.status_code == 200:
                        return dev_obj, tb_id_key, resp.json()
                except Exception as e:
                    logger.error("Error in fallback historical query for %s (%s): %s", getattr(dev_obj, "name", "unknown"), tb_id_key, e)
                return dev_obj, tb_id_key, None

            for dev_obj, tb_id_key, series in await asyncio.gather(*(_fetch_latest_fb(d, tid) for d, tid in active_tb_devices)):
                if series:
                    _merge_series(series, dev_obj, tb_id_key)

    # If ThingsBoard Cloud returned no points (outage / network failure), fall back to PostgreSQL public.telemetry
    if not points_by_key:
        logger.warning("ThingsBoard Cloud returned no points; falling back to PostgreSQL public.telemetry.")
        return await _fallback_postgres_history(
            db, start, end, limit, farm_id, active_tb_devices, tb_device_id=tb_device_id
        )

    log_items = _measured_log_items(points_by_key, limit)

    # Persist only measured values, never chart carry-forward estimates.
    await _sync_telemetry_to_postgres(db, per_device_points, devices_by_id)

    # Apply Forward-Fill (LOCF) chronologically PER STATION ONLY (never cross-contaminating stations)
    keys_by_station: dict[str, list[tuple[int, str]]] = {}
    for k in points_by_key.keys():
        keys_by_station.setdefault(k[1], []).append(k)
    for st_tb_id, st_keys in keys_by_station.items():
        last_known: dict[str, float] = {}
        for k in sorted(st_keys, key=lambda x: x[0]):
            pt = points_by_key[k]
            for field in ("temperature", "humidity", "soil_moisture", "soil_temperature", "soil_temp", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k", "light", "pump"):
                if pt.get(field) is not None:
                    last_known[field] = pt[field]
                elif field in last_known:
                    pt[field] = last_known[field]

    # Convert to sorted list (descending by timestamp)
    items = []
    for k in sorted(points_by_key.keys(), key=lambda x: x[0], reverse=True)[:limit]:
        pt = points_by_key[k]
        pt["devices_reported"] = list(pt["devices_reported"])
        for std_field in ("temperature", "humidity", "soil_moisture", "soil_temperature", "soil_temp", "ph", "ec", "salinity", "npk_n", "npk_p", "npk_k", "light", "pump"):
            if std_field not in pt:
                pt[std_field] = None
        items.append(pt)

    # Compute latest merged state across active devices
    latest_merged = {
        "temperature": None,
        "humidity": None,
        "soil_moisture": None,
        "soil_temperature": None,
        "soil_temp": None,
        "ph": None,
        "ec": None,
        "salinity": None,
        "npk_n": None,
        "npk_p": None,
        "npk_k": None,
        "light": None,
        "pump": None,
        "recorded_at": None,
        "timestamp": None,
    }
    for pt in items:
        for field in latest_merged.keys():
            if field in ("recorded_at", "timestamp"):
                continue
            if latest_merged[field] is None and pt.get(field) is not None:
                latest_merged[field] = pt[field]
        if latest_merged["recorded_at"] is None and pt.get("recorded_at"):
            latest_merged["recorded_at"] = pt["recorded_at"]
            latest_merged["timestamp"] = pt.get("timestamp")

    # If pump or key sensor wasn't reported inside the time window, query latest single value concurrently
    needed = (
        latest_merged["pump"] is None
        or any(latest_merged.get(k) is None for k in ("soil_moisture", "ph", "ec", "soil_temp", "temperature", "humidity"))
    )
    if needed and not is_historical_window_fallback:
        async with httpx.AsyncClient(timeout=settings.thingsboard_request_timeout_seconds) as client:
            async def _fetch_latest_single(dev_obj, tb_id_key):
                try:
                    url = f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/{tb_id_key}/values/timeseries"
                    resp = await client.get(
                        url,
                        params={"keys": keys_param, "limit": 1},
                        headers={"X-Authorization": f"Bearer {token}"},
                    )
                    if resp.status_code == 200:
                        return dev_obj, tb_id_key, resp.json()
                except Exception:
                    pass
                return dev_obj, tb_id_key, None

            for dev, tb_id, series in await asyncio.gather(*(_fetch_latest_single(d, tid) for d, tid in active_tb_devices)):
                if not series:
                    continue
                is_pump_station = not configured_pump_tb_ids or tb_id in configured_pump_tb_ids or bool(tb_device_id)
                stats = device_stats.setdefault(tb_id, {"has_pump": False, "latest_ts": None})
                for field, aliases in SENSOR_ALIASES.items():
                    for alias in aliases:
                        pts = series.get(alias, [])
                        if pts and pts[0].get("value") is not None and str(pts[0].get("value")).strip() not in ("", "None", "null"):
                            raw_val = pts[0].get("value")
                            pt_ts = int(pts[0]["ts"]) if pts[0].get("ts") else None
                            if pt_ts and (stats["latest_ts"] is None or pt_ts > stats["latest_ts"]):
                                stats["latest_ts"] = pt_ts
                            if field == "pump":
                                if not is_pump_station:
                                    continue
                                parsed = _parse_pump_value(raw_val)
                                if parsed is None:
                                    continue
                                stats["has_pump"] = True
                                if latest_merged.get("pump") is None:
                                    latest_merged[field] = parsed
                                break
                            elif latest_merged.get(field) is None:
                                try:
                                    latest_merged[field] = float(raw_val)
                                    if latest_merged["recorded_at"] is None and pt_ts:
                                        dt = datetime.fromtimestamp(pt_ts / 1000, tz=timezone.utc).astimezone(VIETNAM_TZ)
                                        latest_merged["recorded_at"] = dt.strftime("%d-%m-%Y %H:%M:%S")
                                        latest_merged["timestamp"] = pt_ts
                                    break
                                except (TypeError, ValueError):
                                    continue

    pump_analytics = compute_pump_runtime_analytics(
        items, start, end, latest_pump_value=latest_merged.get("pump")
    )
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    online_timeout_ms = int(getattr(settings, "telemetry_online_timeout_seconds", 360) or 360) * 1000
    devices_payload = []
    for d, tb_id in active_tb_devices:
        stats = device_stats.get(tb_id, {})
        from app.services.pump_sources import configured_channels
        channels = configured_channels(d)
        latest_ts = stats.get("latest_ts")
        dev_type = d.device_type.value if hasattr(d.device_type, "value") else str(getattr(d, "device_type", "") or "")
        devices_payload.append({
            "id": str(d.id) if getattr(d, "id", None) else None,
            "name": getattr(d, "name", "Station"),
            "tb_id": tb_id,
            "device_type": dev_type,
            "has_pump": bool(stats.get("has_pump", False) or channels),
            "pump_channels": channels or ([{'id': 'pump', 'label': 'Bơm'}] if stats.get('has_pump') else []),
            "latest_ts": latest_ts,
            "is_online": bool(latest_ts and (now_ms - latest_ts) <= online_timeout_ms),
        })
    return {
        "source": "thingsboard",
        "log_items": log_items,
        "reporting_interval_seconds": settings.telemetry_reporting_interval_seconds,
        "is_offline_fallback": False,
        "is_historical_window_fallback": is_historical_window_fallback,
        "in_window_count": sum(1 for item in items if item.get("in_requested_window", True)),
        "requested_start_ts": start_ts,
        "requested_end_ts": end_ts,
        "farm_id": str(farm_id) if farm_id else None,
        "items": items,
        "latest": latest_merged,
        "pump_analytics": pump_analytics,
        "devices": devices_payload,
        "is_device_active": len(active_tb_devices) > 0,
    }
