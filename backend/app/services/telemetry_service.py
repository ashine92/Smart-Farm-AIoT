"""ThingsBoard telemetry reader for dashboard history."""

import json
import logging
from datetime import datetime, timezone
from uuid import UUID

import httpx
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import get_session_context
from app.models.device import Device
from app.core.tb_auth import get_tb_token

logger = logging.getLogger(__name__)
SENSOR_FIELDS = ("temperature", "humidity", "soil_moisture", "ph", "ec", "npk_n", "npk_p", "npk_k", "soil_temp", "salinity", "light", "pump")
SENSOR_ALIASES = {
    "temperature": ("sht_temp", "air_temp", "temp", "temperature"),
    "humidity": ("sht_hum", "air_hum", "hum", "humidity"),
    "soil_moisture": ("soil_moisture", "moisture", "soilMoisture", "soil_hum"),
    "ph": ("ph", "pH"),
    "ec": ("ec", "conductivity", "EC"),
    "npk_n": ("npk_n", "nitrogen", "N", "n"),
    "npk_p": ("npk_p", "phosphorus", "P", "p"),
    "npk_k": ("npk_k", "potassium", "K", "k"),
    "soil_temp": ("soil_temp", "soil_temperature", "temperature"),
    "salinity": ("salinity", "soil_salinity"),
    "light": ("light", "light_level"),
    "pump": ("pump",),
}


def _sensor_values(payload: dict) -> dict:
    normalized = {str(key).lower(): value for key, value in payload.items()}
    values = {}
    for field, aliases in SENSOR_ALIASES.items():
        for alias in aliases:
            value = payload.get(alias, normalized.get(alias.lower()))
            if value is not None:
                try:
                    values[field] = float(value)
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


async def _thingsboard_history(start: datetime, end: datetime, limit: int, tb_device_id: str | None = None) -> list[dict] | None:
    """Return normalized TB history, or None when TB cannot be reached."""
    settings = get_settings()
    target_device_id = tb_device_id or settings.thingsboard_device_id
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

    # 1. Trích xuất các điểm đo theo timestamp
    points: dict[int, dict] = {}
    for field, aliases in SENSOR_ALIASES.items():
        for alias in aliases:
            for point in series.get(alias, []):
                timestamp = int(point["ts"])
                p = points.setdefault(timestamp, {"timestamp": timestamp})
                val = float(point["value"])
                # Ưu tiên alias chính xác hơn (như sht_temp trước temperature), tránh bị 0.0 ghi đè
                if field not in p:
                    p[field] = val
                elif p[field] == 0.0 and val != 0.0:
                    p[field] = val

    # 2. Sắp xếp theo thứ tự thời gian và áp dụng Forward-Fill (LOCF - Last Observation Carried Forward)
    # Nhờ đó các điểm ghi nhận trạng thái bơm (chỉ có key pump) không làm mất các chỉ số nhiệt độ, độ ẩm
    # và biểu đồ không bị đứt đoạn hay drop về 0.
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

    # 3. Đảo ngược lại (mới nhất ở index 0)
    forward_filled.reverse()
    return forward_filled[:limit]


async def get_hardware_history(
    db,
    start: datetime,
    end: datetime,
    limit: int,
    farm_id: UUID | None,
    tb_device_id: str | None = None,
) -> dict:
    tb_items = await _thingsboard_history(start, end, limit, tb_device_id=tb_device_id)
    if tb_items is None:
        return {"source": "thingsboard", "items": []}
    return {"source": "thingsboard", "items": tb_items}