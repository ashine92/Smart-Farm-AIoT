import asyncio
import logging
import time
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_context
from app.core.http_client import background_http_client
from app.core.tb_auth import get_tb_token
from app.models.device import Device
from app.services.telemetry_service import _metadata_value
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)

SENSOR_KEYS = "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,ec,conductivity,salinity,soil_salinity,soil_temp,npk_n,nitrogen,npk_p,phosphorus,npk_k,potassium,light,pump,pump_status"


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


async def _resolve_device_ids(db) -> list[str]:
    """Return the set of active ThingsBoard device IDs across active devices in the database."""
    settings = get_settings()
    configured_ids = set()
    if settings.thingsboard_device_id:
        configured_ids.add(settings.thingsboard_device_id)

    result = await db.execute(select(Device))
    devices = result.scalars().all()

    online_ids = []
    fallback_ids = []

    for device in devices:
        if not device.is_active:
            continue
        metadata = device.metadata_ if isinstance(device.metadata_, dict) else {}
        tb_id = _metadata_value(metadata, "thingsboard_id", "tb_device_id", "device_id", "thingsboardDeviceId", "tbId")
        if not tb_id:
            continue
        tb_id_str = str(tb_id)
        if _device_status_is_online(device):
            online_ids.append(tb_id_str)
        else:
            fallback_ids.append(tb_id_str)

    active_ids = online_ids or fallback_ids
    if active_ids:
        configured_ids.update(active_ids)

    return list(configured_ids)


def _latest_sensor_point(points: list[dict]) -> dict | None:
    """Extract the newest valid numeric telemetry point from an array of timeseries records."""
    valid_points = []
    for point in points:
        value = _coerce_telemetry_value(point.get("value"))
        if value is None:
            continue
        valid_points.append({"ts": int(point["ts"]), "value": value})
    if not valid_points:
        return None
    valid_points.sort(key=lambda item: item["ts"])
    return valid_points[-1]


async def fetch_and_broadcast_live_data():
    """Worker polling sensor telemetry from ThingsBoard periodically and broadcasting via WebSocket."""
    settings = get_settings()
    token = None
    token_expiry = 0

    while True:
        try:
            now = time.time()
            if not token or now >= token_expiry:
                token = await get_tb_token()
                token_expiry = now + 600

            if not token:
                await asyncio.sleep(15)
                continue

            current_token = token
            async with get_session_context() as db:
                device_ids = await _resolve_device_ids(db)

            if not device_ids:
                await asyncio.sleep(15)
                continue

            end_ts = int(time.time() * 1000)
            start_ts = end_ts - 120000
            latest_by_key = {}

            async with background_http_client(timeout=10.0) as client:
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
                    if response.status_code != 200:
                        continue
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
                    await ws_manager.broadcast_all(payload)

        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.debug("Lỗi lấy dữ liệu ThingsBoard trong Worker: %s", e)

        # Chu kỳ kiểm tra 30 giây
        await asyncio.sleep(30)


async def monitor_pump_state_rapidly():
    """
    Theo dõi trạng thái máy bơm phản hồi nhanh từ ThingsBoard cho TẤT CẢ các trạm.
    Cung cấp lớp phản hồi OBSERVED (quan trắc thực tế từ phần cứng) đối chứng với REQUESTED và ACKNOWLEDGED.
    Khi nút vật lý được bấm trên bo mạch hoặc firmware cập nhật, WebSocket phát thông báo trạng thái tức thời.
    Tối ưu CPU: Cache danh sách thiết bị 60s và tái sử dụng kết nối HTTP keep-alive.
    """
    settings = get_settings()
    last_known_pump: dict[str, int] = {}
    cached_target_ids: set[str] = set()
    last_db_refresh: float = 0.0
    logger.info("Khởi động rapid pump monitor worker đa trạm (chu kỳ 6s, keep-alive)")

    async with background_http_client(timeout=4.0) as client:
        while True:
            try:
                now = time.time()
                if not cached_target_ids or (now - last_db_refresh) >= 60.0:
                    target_ids = set()
                    if settings.thingsboard_device_id:
                        target_ids.add(settings.thingsboard_device_id)
                    try:
                        async with get_session_context() as db:
                            res = await db.execute(select(Device))
                            for d in res.scalars().all():
                                if isinstance(d.metadata_, dict):
                                    t_id = (
                                        d.metadata_.get("thingsboard_id")
                                        or d.metadata_.get("thingsboard_device_id")
                                        or d.metadata_.get("tb_device_id")
                                    )
                                    if t_id:
                                        target_ids.add(str(t_id))
                        cached_target_ids = target_ids
                        last_db_refresh = now
                    except Exception as e:
                        logger.debug("Device TB IDs lookup for pump monitor: %s", e)

                token = await get_tb_token()
                if token and cached_target_ids:
                    headers = {"X-Authorization": f"Bearer {token}"}
                    for target_id in cached_target_ids:
                        try:
                            url = (
                                f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                                f"{target_id}/values/timeseries"
                            )
                            resp = await client.get(url, params={"keys": "pump,pump_status", "limit": 1}, headers=headers)
                            if resp.status_code == 200:
                                data = resp.json()
                                pump_pts = data.get("pump") or data.get("pump_status", [])
                                if pump_pts:
                                    val = int(float(pump_pts[0]["value"]))
                                    prev_val = last_known_pump.get(target_id)
                                    if prev_val is not None and val != prev_val:
                                        logger.info("Phát hiện trạng thái bơm phần cứng thay đổi trạm %s: %s -> %s (observed)", target_id, prev_val, val)
                                        await ws_manager.broadcast_all({
                                            "type": "NEW_SENSOR_DATA",
                                            "pump": val,
                                            "execution_state": "observed",
                                            "observed": True,
                                            "thingsboard_device_id": target_id,
                                            "timestamp": int(pump_pts[0]["ts"]),
                                        })
                                        try:
                                            attr_url = (
                                                f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                                                f"{target_id}/SHARED_SCOPE"
                                            )
                                            await client.post(
                                                attr_url,
                                                json={"pump": val, "pump_status": bool(val)},
                                                headers=headers,
                                            )
                                        except Exception as attr_err:
                                            logger.debug("Lỗi đồng bộ shared attribute pump: %s", attr_err)
                                    last_known_pump[target_id] = val
                        except Exception as dev_err:
                            logger.debug("Error checking pump for %s: %s", target_id, dev_err)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("Rapid pump monitor tick: %s", e)

            await asyncio.sleep(6)
