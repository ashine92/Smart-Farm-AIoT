import asyncio
import httpx 
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from sqlalchemy import select

from app.websocket.manager import ws_manager
from app.core.config import get_settings
from app.core.tb_auth import get_tb_token
from app.core.database import get_session_context
from app.models.device import Device
from app.models.telemetry import Telemetry

logger = logging.getLogger(__name__)

SENSOR_KEYS = "temperature,sht_temp,humidity,sht_hum,soil_moisture,moisture,ph,pH,ec,conductivity,npk_n,nitrogen,npk_p,phosphorus,npk_k,potassium,salinity,soil_salinity,soil_temp,light,pump"


async def sync_telemetry_to_postgres(points: list[dict], tb_device_id: str) -> int:
    """
    Sync telemetry points into PostgreSQL telemetry table for devices mapped to tb_device_id.
    Returns the number of new records inserted.
    """
    if not points or not tb_device_id:
        return 0

    inserted_count = 0
    try:
        async with get_session_context() as db:
            result = await db.execute(select(Device))
            all_devices = result.scalars().all()
            matched_devices = []

            for d in all_devices:
                mapped_tb_id = None
                if isinstance(d.metadata_, dict):
                    mapped_tb_id = d.metadata_.get("thingsboard_id")
                if mapped_tb_id == tb_device_id or d.name == tb_device_id or str(d.id) == tb_device_id:
                    matched_devices.append(d)

            # Fallback if metadata not set: link to first available device
            if not matched_devices and all_devices:
                matched_devices = [all_devices[0]]

            if not matched_devices:
                logger.warning("No devices found in DB to link telemetry")
                return 0

            for dev in matched_devices:
                for pt in points:
                    ts = pt.get("timestamp") or pt.get("ts")
                    if not ts:
                        continue
                    ts_float = float(ts)
                    if ts_float > 10_000_000_000:
                        ts_float /= 1000
                    recorded_at = datetime.fromtimestamp(ts_float, timezone.utc)

                    # Check duplicate
                    existing = await db.execute(
                        select(Telemetry.id).filter(
                            Telemetry.device_id == dev.id,
                            Telemetry.recorded_at == recorded_at,
                        )
                    )
                    if existing.scalars().first():
                        continue

                    # Extract sensor values with fallback aliases (ưu tiên SHT30 cho nhiệt độ/độ ẩm không khí)
                    sht_t = pt.get("sht_temp")
                    raw_t = pt.get("temperature")
                    temperature = sht_t if sht_t is not None and (float(sht_t) != 0.0 or raw_t is None) else (raw_t or sht_t)

                    sht_h = pt.get("sht_hum")
                    raw_h = pt.get("humidity")
                    humidity = sht_h if sht_h is not None and (float(sht_h) != 0.0 or raw_h is None) else (raw_h or sht_h)

                    soil_moisture = pt.get("soil_moisture", pt.get("moisture"))
                    ph = pt.get("ph", pt.get("pH"))
                    ec = pt.get("ec", pt.get("conductivity"))
                    npk_n = pt.get("npk_n", pt.get("nitrogen"))
                    npk_p = pt.get("npk_p", pt.get("phosphorus"))
                    npk_k = pt.get("npk_k", pt.get("potassium"))
                    light = pt.get("light")

                    record = Telemetry(
                        id=uuid.uuid4(),
                        device_id=dev.id,
                        farm_id=dev.farm_id,
                        temperature=float(temperature) if temperature is not None else None,
                        humidity=float(humidity) if humidity is not None else None,
                        soil_moisture=float(soil_moisture) if soil_moisture is not None else None,
                        ph=float(ph) if ph is not None else None,
                        ec=float(ec) if ec is not None else None,
                        npk_n=float(npk_n) if npk_n is not None else None,
                        npk_p=float(npk_p) if npk_p is not None else None,
                        npk_k=float(npk_k) if npk_k is not None else None,
                        light=float(light) if light is not None else None,
                        recorded_at=recorded_at,
                        is_synced_to_tb=True,
                    )
                    db.add(record)
                    inserted_count += 1

            if inserted_count > 0:
                await db.commit()
                logger.info(f"Synced {inserted_count} telemetry records to PostgreSQL.")
    except Exception as e:
        logger.error(f"Error syncing telemetry to PostgreSQL: {e}", exc_info=True)

    return inserted_count


async def fetch_and_broadcast_live_data():
    """Vòng lặp định kỳ lấy số liệu từ ThingsBoard, lưu vào PostgreSQL và gửi qua WebSockets"""
    settings = get_settings()

    # Initial backfill for past 24 hours so PostgreSQL immediately has data
    try:
        from app.services.telemetry_service import _thingsboard_history
        now = datetime.now(timezone.utc)
        hist = await _thingsboard_history(now - timedelta(hours=24), now, limit=100)
        if hist:
            count = await sync_telemetry_to_postgres(hist, settings.thingsboard_device_id)
            logger.info(f"Initial ThingsBoard backfill completed: {count} records saved.")
    except Exception as e:
        logger.warning(f"Initial ThingsBoard backfill failed: {e}")

    last_broadcasted_ts: dict[str, int] = {}

    while True:
        try:
            current_token = await get_tb_token()
            
            if current_token:
                # Thu thập tất cả TB Device IDs cần theo dõi từ Settings và DB
                tb_device_ids = set()
                if settings.thingsboard_device_id:
                    tb_device_ids.add(settings.thingsboard_device_id)
                try:
                    async with get_session_context() as db:
                        res = await db.execute(select(Device))
                        for d in res.scalars().all():
                            if isinstance(d.metadata_, dict) and d.metadata_.get("thingsboard_id"):
                                tb_device_ids.add(d.metadata_["thingsboard_id"])
                except Exception as db_err:
                    logger.debug(f"Không thể đọc danh sách devices từ DB: {db_err}")

                end_ts = int(time.time() * 1000)
                start_ts = end_ts - 600_000  # 10 phút gần nhất (2 chu kỳ TB)

                for target_tb_id in tb_device_ids:
                    try:
                        url = (
                            f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                            f"{target_tb_id}/values/timeseries"
                        )
                        params = {
                            "keys": SENSOR_KEYS,
                            "interval": 300_000,   # Granularity = 5 phút
                            "agg": "AVG",
                            "startTs": start_ts,
                            "endTs": end_ts
                        }
                        headers = {"X-Authorization": f"Bearer {current_token}"}
                        
                        async with httpx.AsyncClient(timeout=10.0) as client:
                            response = await client.get(url, params=params, headers=headers)
                            if response.status_code != 200:
                                continue
                            data = response.json()
                            
                            payload = {
                                "type": "NEW_SENSOR_DATA",
                                "thingsboard_device_id": target_tb_id,
                            }
                            latest_ts = 0
                            
                            for key in SENSOR_KEYS.split(","):
                                if key in data and data[key]:
                                    latest_point = max(data[key], key=lambda point: point["ts"])
                                    payload[key] = round(float(latest_point["value"]), 1)
                                    if latest_point["ts"] > latest_ts:
                                        latest_ts = latest_point["ts"]
                            
                            if latest_ts > 0:
                                payload["timestamp"] = latest_ts
                            
                            # Ưu tiên gán sht_temp cho temperature nếu có, tránh nhiệt độ không khí bị 0.0°C
                            if payload.get("sht_temp") is not None and float(payload.get("sht_temp", 0)) != 0.0:
                                payload["temperature"] = payload["sht_temp"]
                            if payload.get("sht_hum") is not None and float(payload.get("sht_hum", 0)) != 0.0:
                                payload["humidity"] = payload["sht_hum"]

                            # Chỉ broadcast và lưu nếu có số đo cảm biến và là điểm đo mới hơn lần broadcast trước
                            if len(payload) > 2 and latest_ts > last_broadcasted_ts.get(target_tb_id, 0):
                                last_broadcasted_ts[target_tb_id] = latest_ts
                                await sync_telemetry_to_postgres([payload], target_tb_id)
                                await ws_manager.broadcast_all(message=payload)
                                logger.info(f"Broadcasted and saved telemetry for {target_tb_id}: ts={latest_ts}")
                    except Exception as dev_err:
                        logger.debug(f"Lỗi lấy telemetry ThingsBoard cho {target_tb_id}: {dev_err}")
                    
        except Exception as e:
            logger.error(f"Lỗi lấy dữ liệu ThingsBoard trong Worker: {e}")
            
        # Chu kỳ kiểm tra = 30 giây để bắt kịp dữ liệu đẩy lên ThingsBoard nhanh nhất
        await asyncio.sleep(30)


async def monitor_pump_state_rapidly():
    """Theo dõi trạng thái máy bơm phản hồi nhanh (polling 3s) từ ThingsBoard cho TẤT CẢ các trạm.
    Khi người dùng ấn nút vật lý trên bất kỳ phần cứng trạm nào, Dashboard sẽ cập nhật
    trạng thái Bật/Tắt của đúng trạm đó trong vòng 1-3 giây."""
    settings = get_settings()
    last_known_pump: dict[str, int] = {}
    logger.info("Khởi động rapid pump monitor worker đa trạm (chu kỳ 3s)")

    while True:
        try:
            # Thu thập tất cả ThingsBoard Device ID từ database
            target_ids = set()
            if settings.thingsboard_device_id:
                target_ids.add(settings.thingsboard_device_id)

            try:
                from app.core.database import get_session_context
                from app.models.device import Device
                async with get_session_context() as db:
                    res = await db.execute(select(Device))
                    for d in res.scalars().all():
                        if isinstance(d.metadata_, dict):
                            t_id = d.metadata_.get("thingsboard_id") or d.metadata_.get("thingsboard_device_id")
                            if t_id:
                                target_ids.add(str(t_id))
            except Exception as e:
                logger.debug(f"Device TB IDs lookup for pump monitor: {e}")

            token = await get_tb_token()
            if token and target_ids:
                headers = {"X-Authorization": f"Bearer {token}"}
                async with httpx.AsyncClient(timeout=4.0) as client:
                    for target_id in target_ids:
                        try:
                            url = (
                                f"{settings.thingsboard_url.rstrip('/')}/api/plugins/telemetry/DEVICE/"
                                f"{target_id}/values/timeseries"
                            )
                            resp = await client.get(url, params={"keys": "pump", "limit": 1}, headers=headers)
                            if resp.status_code == 200:
                                data = resp.json()
                                pump_pts = data.get("pump", [])
                                if pump_pts:
                                    val = int(float(pump_pts[0]["value"]))
                                    prev_val = last_known_pump.get(target_id)
                                    if prev_val is not None and val != prev_val:
                                        logger.info(f"Phát hiện trạng thái bơm phần cứng thay đổi trạm {target_id}: {prev_val} -> {val}")
                                        await ws_manager.broadcast_all({
                                            "type": "NEW_SENSOR_DATA",
                                            "pump": val,
                                            "thingsboard_device_id": target_id,
                                            "timestamp": int(pump_pts[0]["ts"]),
                                        })
                                        # Đồng bộ shared attribute trên ThingsBoard
                                        # để firmware poll nhận đúng giá trị mới từ nút nhấn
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
                                            logger.info(f"Đã đồng bộ shared attribute pump={val} cho trạm {target_id}")
                                        except Exception as attr_err:
                                            logger.debug(f"Lỗi đồng bộ shared attribute pump: {attr_err}")
                                    last_known_pump[target_id] = val
                        except Exception as dev_err:
                            logger.debug(f"Error checking pump for {target_id}: {dev_err}")
        except asyncio.CancelledError:
            break
        except Exception as e:
            logger.debug(f"Rapid pump monitor tick: {e}")

        await asyncio.sleep(3)