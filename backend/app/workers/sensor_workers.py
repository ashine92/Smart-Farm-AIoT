import asyncio
import httpx
import time
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_context
from app.core.tb_auth import get_tb_token
from app.models.device import Device
from app.services.telemetry_service import _metadata_value
from app.websocket.manager import ws_manager

SENSOR_KEYS = "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,ec,conductivity,npk_n,nitrogen,npk_p,phosphorus,npk_k,potassium,light,pump,pump_status"


def _coerce_telemetry_value(raw_value):
    """Normalize telemetry values from ThingsBoard, including boolean/on-off strings."""
    if raw_value is None:
        return None
    if isinstance(raw_value, bool):
        return 1.0 if raw_value else 0.0
    if isinstance(raw_value, (int, float)):
        return float(raw_value)
    if isinstance(raw_value, str):
        value = raw_value.strip()
        if not value:
            return None
        lower = value.lower()
        if lower in {"true", "on", "open", "enabled", "1", "1.0"}:
            return 1.0
        if lower in {"false", "off", "close", "closed", "disabled", "0", "0.0"}:
            return 0.0
        try:
            return float(value)
        except ValueError:
            return None
    return None


def _device_status_is_online(device: Device) -> bool:
    """Return true when the device status metadata flags it online."""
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
            normalized = value.lower()
            if normalized in {"online", "active", "connected"}:
                return True
            if normalized in {"offline", "inactive", "disconnected"}:
                return False
    return bool(device.is_active)


async def _thingsboard_device_is_active(device_id: str, token: str | None = None) -> bool:
    """Check if the ThingsBoard device has transmitted telemetry recently (within 5 minutes)."""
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
                params={"keys": SENSOR_KEYS, "limit": 1},
                headers={"X-Authorization": f"Bearer {token}"},
            )
            if ts_resp.status_code == 200:
                ts_data = ts_resp.json()
                latest_ts = 0
                for points in ts_data.values():
                    if isinstance(points, list) and points:
                        latest_ts = max(latest_ts, int(points[0].get("ts", 0)))
                if latest_ts > 0:
                    now_ms = int(time.time() * 1000)
                    return (now_ms - latest_ts) <= 5 * 60 * 1000
            return False
    except (httpx.HTTPError, OSError):
        return False


async def resolve_live_device_ids() -> list[str]:
    """Only return device IDs that are started (is_active) AND actively sending telemetry to ThingsBoard."""
    token = await get_tb_token()
    if not token:
        return []

    async with get_session_context() as db:
        result = await db.execute(select(Device).where(Device.is_active.is_(True)))
        devices = result.scalars().all()

        online_candidates = []
        for device in devices:
            metadata = device.metadata_ if isinstance(device.metadata_, dict) else {}
            device_id = _metadata_value(metadata, "thingsboard_id", "tb_device_id", "device_id", "thingsboardDeviceId", "tbId")
            if not device_id:
                continue
            entry = str(device_id)
            if await _thingsboard_device_is_active(entry, token):
                online_candidates.append(entry)

        return online_candidates


def _latest_sensor_point(series):
    """Return the newest valid telemetry point from a ThingsBoard series."""
    if not series:
        return None
    latest = max(series, key=lambda point: int(point.get("ts", 0)))
    numeric_value = _coerce_telemetry_value(latest.get("value"))
    if numeric_value is None:
        return None
    return {
        "ts": int(latest.get("ts", 0)),
        "value": round(numeric_value, 2),
    }


async def fetch_and_broadcast_live_data():
    """Vòng lặp chạy mỗi 2 phút để lấy số liệu trung bình mới nhất gửi qua WebSockets."""
    while True:
        try:
            current_token = await get_tb_token()
            if not current_token:
                await asyncio.sleep(120)
                continue

            device_ids = await resolve_live_device_ids()
            if not device_ids:
                await asyncio.sleep(120)
                continue

            settings = get_settings()
            end_ts = int(time.time() * 1000)
            start_ts = end_ts - 120000
            latest_by_key = {}

            async with httpx.AsyncClient() as client:
                for device_id in device_ids:
                    url = (
                        f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                        f"{device_id}/values/timeseries"
                    )
                    params = {
                        "keys": SENSOR_KEYS,
                        "interval": 120000,
                        "agg": "AVG",
                        "startTs": start_ts,
                        "endTs": end_ts,
                    }
                    headers = {"X-Authorization": f"Bearer {current_token}"}
                    response = await client.get(url, params=params, headers=headers)
                    response.raise_for_status()
                    data = response.json()

                    for key in SENSOR_KEYS.split(","):
                        point = _latest_sensor_point(data.get(key) or [])
                        if point is None:
                            continue
                        prev = latest_by_key.get(key)
                        if prev is None or point["ts"] > prev["ts"]:
                            latest_by_key[key] = point

                    pump_status_point = _latest_sensor_point(data.get("pump_status") or [])
                    if pump_status_point is not None:
                        prev = latest_by_key.get("pump")
                        if prev is None or pump_status_point["ts"] > prev["ts"]:
                            latest_by_key["pump"] = pump_status_point
                            latest_by_key["pump_status"] = pump_status_point

                    sht_temp_point = _latest_sensor_point(data.get("sht_temp") or [])
                    if sht_temp_point is not None:
                        prev = latest_by_key.get("temperature")
                        if prev is None or sht_temp_point["ts"] > prev["ts"]:
                            latest_by_key["temperature"] = sht_temp_point
                            latest_by_key["sht_temp"] = sht_temp_point

                    sht_hum_point = _latest_sensor_point(data.get("sht_hum") or [])
                    if sht_hum_point is not None:
                        prev = latest_by_key.get("humidity")
                        if prev is None or sht_hum_point["ts"] > prev["ts"]:
                            latest_by_key["humidity"] = sht_hum_point
                            latest_by_key["sht_hum"] = sht_hum_point

                payload = {"type": "NEW_SENSOR_DATA", "timestamp": end_ts}
                for key, point in latest_by_key.items():
                    payload[key] = point["value"]
                    payload["timestamp"] = max(payload["timestamp"], point["ts"])

                if len(payload) > 2:
                    await ws_manager.broadcast_all(message=payload)
                    print(f"Đã phát dữ liệu mới qua Socket: {payload}")

        except Exception as e:
            print(f"Lỗi lấy dữ liệu ThingsBoard trong Worker: {e}")

        await asyncio.sleep(120)
