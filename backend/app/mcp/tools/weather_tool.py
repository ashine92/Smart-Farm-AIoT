"""
Weather Tool - Pure Open-Meteo Meteorological Service Integration through MCP.

Source-of-Truth: Every response MUST include a `source` field:
  - "open-meteo"     → live meteorological data from Open-Meteo at the real farm GPS / geocoded location
  - "database_cache" → fresh cached Open-Meteo observation from PostgreSQL (`weather_cache`, TTL 900s)
"""

from datetime import datetime, timezone
import json
import logging
import os
from typing import Any, Dict, Optional, Tuple
from uuid import UUID

import httpx

from app.citations.provenance import record_source, weather_receipt
from app.mcp.core.context import current_tool_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.services.weather.open_meteo import WMO_CODE_MAP, convert_wind_10m_to_2m

logger = logging.getLogger(__name__)

OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER_CACHE_FRESH_TTL_SECONDS = 900

# Provincial agricultural centroids used ONLY when a Farm record has a `location` name
# in PostgreSQL without explicit `latitude`/`longitude` and live geocoding is unreachable.
VN_LOCATION_FALLBACK_COORDS: Dict[str, Tuple[float, float]] = {
    "tien giang": (10.4493, 106.3420),
    "tiền giang": (10.4493, 106.3420),
    "tân phước": (10.4833, 106.2333),
    "dak lak": (12.6667, 108.0500),
    "đắk lắk": (12.6667, 108.0500),
    "dong nai": (10.9574, 106.8427),
    "đồng nai": (10.9574, 106.8427),
    "lam dong": (11.9404, 108.4583),
    "lâm đồng": (11.9404, 108.4583),
    "ptithcm": (10.847965, 106.786405),
    "hcm": (10.82513, 106.624461),
    "hồ chí minh": (10.82513, 106.624461),
}


def _resolve_active_farm_id(farm_id: Optional[str]) -> Optional[str]:
    if farm_id and str(farm_id).strip() and str(farm_id) not in ("00000000-0000-0000-0000-000000000000", "ALL"):
        return str(farm_id).strip()
    ctx = current_tool_context.get()
    if ctx:
        if getattr(ctx, "active_farm_id", None):
            return str(ctx.active_farm_id)
        allowed = getattr(ctx, "allowed_farm_ids", None) or set()
        if len(allowed) == 1:
            return str(next(iter(allowed)))
    return None


def _get_default_coordinates(latitude: Optional[float], longitude: Optional[float]) -> dict:
    """Extract coordinates with explicit None checks (preserving valid 0 / integer values)."""
    return {
        "lat": latitude if latitude is not None else float(os.getenv("WEATHER_LATITUDE", "10.82513")),
        "lon": longitude if longitude is not None else float(os.getenv("WEATHER_LONGITUDE", "106.624461")),
    }


async def _geocode_farm_location(location_text: Optional[str]) -> Tuple[Optional[float], Optional[float]]:
    """Resolve coordinates for a farm whose DB row has `location` text but NULL `latitude`/`longitude`."""
    if not location_text or not location_text.strip():
        return None, None
    loc_clean = location_text.strip()
    loc_low = loc_clean.casefold()
    for key, (plat, plon) in VN_LOCATION_FALLBACK_COORDS.items():
        if key in loc_low:
            return plat, plon
    try:
        async with httpx.AsyncClient(timeout=4.0) as client:
            resp = await client.get(
                OPEN_METEO_GEOCODE_URL,
                params={"name": loc_clean, "count": 1, "language": "vi", "format": "json"},
            )
            if resp.status_code == 200:
                results = (resp.json() or {}).get("results") or []
                if results:
                    return float(results[0]["latitude"]), float(results[0]["longitude"])
    except Exception as exc:
        logger.debug("Open-Meteo geocoding skipped for '%s': %s", loc_clean, exc)
    return None, None


def _build_connection_error_result(
    action_type: str,
    target_location: str,
    original_error: str,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Build a helpful Vietnamese error message when Open-Meteo is unreachable."""
    farm_ref = f" (Mã nông trại: `{farm_id}`)" if farm_id and farm_id != "00000000-0000-0000-0000-000000000000" else ""
    return MCPToolResult.error(
        f"❌ **MẤT KẾT NỐI TỚI DỊCH VỤ KHÍ TƯỢNG OPEN-METEO**\n\n"
        f"- **Thao tác yêu cầu:** {action_type} tại **{target_location}**{farm_ref}\n"
        f"- **Nguyên nhân chi tiết:** Dịch vụ Open-Meteo API (`https://api.open-meteo.com`) không thể kết nối hoặc phản hồi quá thời gian quy định.\n"
        f"- **Chi tiết kỹ thuật:** `{original_error}`\n\n"
        f"💡 **Hướng giải quyết & Công cụ thay thế đề xuất:**\n"
        f"1. **Kiểm tra dữ liệu trạm quan trắc IoT nội bộ:** Gọi công cụ **`database.query_sensors`** để xem nhiệt độ và độ ẩm thực tế từ cảm biến.\n"
        f"2. **Kiểm tra đường truyền mạng:** Đảm bảo máy chủ có kết nối Internet tới `api.open-meteo.com`."
    )


CACHE_FIELD_UNITS = {
    "temperature_c": "°C",
    "humidity_pct": "%",
    "rain_mm": "mm",
    "pressure_hpa": "hPa",
    "wind_speed_10m_ms": "m/s",
    "wind_speed_2m_ms": "m/s",
}


async def _fetch_weather_cache_for_farm(
    farm_id: Optional[str],
    *,
    require_fresh: bool = False,
) -> Optional[Dict[str, Any]]:
    """Lookup the latest Open-Meteo weather_cache entry in PostgreSQL for farm_id and record provenance."""
    if not farm_id or farm_id in ("00000000-0000-0000-0000-000000000000", "ALL"):
        return None
    try:
        import asyncpg
        from app.core.config import get_settings

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=2.0)
        try:
            row = await conn.fetchrow(
                """
                SELECT wc.data, wc.source, wc.fetched_at, f.name AS farm_name, f.location, f.latitude, f.longitude
                FROM weather_cache wc
                JOIN farms f ON wc.farm_id = f.id
                WHERE wc.farm_id = $1::uuid
                ORDER BY wc.fetched_at DESC
                LIMIT 1
                """,
                UUID(str(farm_id)),
            )
        finally:
            await conn.close()
        if not row:
            return None
        raw = row["data"]
        if isinstance(raw, str):
            raw = json.loads(raw)
        if not isinstance(raw, dict):
            return None

        fetched_at = row["fetched_at"]
        age_seconds = 0.0
        fetched_iso = None
        if isinstance(fetched_at, datetime):
            ft = fetched_at if fetched_at.tzinfo else fetched_at.replace(tzinfo=timezone.utc)
            age_seconds = max(0.0, (datetime.now(timezone.utc) - ft).total_seconds())
            fetched_iso = ft.isoformat()

        if require_fresh and age_seconds > WEATHER_CACHE_FRESH_TTL_SECONDS:
            return None

        cur = raw.get("current") if isinstance(raw.get("current"), dict) else {}
        fields = [
            {"parameter": k, "value": cur[k], "unit": CACHE_FIELD_UNITS.get(k)}
            for k in cur
            if k in CACHE_FIELD_UNITS and cur[k] is not None
        ]
        obs_time = cur.get("observed_at") or cur.get("time")
        record_source(
            "weather_cache",
            f"weather_cache · {row['farm_name'] or farm_id}",
            provider=str(row["source"] or "open-meteo"),
            state="cached",
            scope={
                "farm_id": str(farm_id),
                "farm_name": row["farm_name"],
                "location": row["location"],
                "latitude": row["latitude"],
                "longitude": row["longitude"],
                "cache_age_seconds": round(age_seconds, 1),
                "cache_freshness_limit_seconds": WEATHER_CACHE_FRESH_TTL_SECONDS,
            },
            data_time=obs_time if obs_time else None,
            retrieved_at=fetched_iso,
            fields=fields,
            limitations=["Dữ liệu cache thời tiết trong PostgreSQL, không phải quan trắc cảm biến trực tiếp tại ruộng."],
        )

        raw = dict(raw)
        raw["_farm_name"] = row["farm_name"]
        raw["_location"] = row["location"]
        raw["_lat"] = row["latitude"]
        raw["_lon"] = row["longitude"]
        raw["_fetched_at"] = fetched_iso
        raw["_cache_age_seconds"] = round(age_seconds, 1)
        return raw
    except Exception as e:
        logger.debug("weather_cache lookup skipped: %s", e)
    return None


async def _fetch_farm_coordinates(
    farm_id: Optional[str],
) -> tuple[Optional[float], Optional[float], Optional[str], Optional[str]]:
    """Fetch coordinates, name, and location for farm_id from PostgreSQL (or active session DB)."""
    if not farm_id or farm_id in ("00000000-0000-0000-0000-000000000000", "ALL"):
        return None, None, None, None
    # Prefer SQLAlchemy session context so handler_span records database provenance and supports SQLite tests
    try:
        from sqlalchemy import select
        from app.core.database import get_session_context
        from app.models.farm import Farm

        async with get_session_context() as db:
            farm = (await db.execute(select(Farm).where(Farm.id == UUID(str(farm_id))))).scalars().first()
            if farm is not None:
                return farm.latitude, farm.longitude, farm.name, farm.location
    except Exception as orm_err:
        logger.debug("SQLAlchemy farm coordinates lookup fallback (%s): %s", farm_id, orm_err)

    try:
        import asyncpg
        from app.core.config import get_settings

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=2.0)
        try:
            row = await conn.fetchrow(
                "SELECT name, location, latitude, longitude FROM farms WHERE id = $1::uuid",
                UUID(str(farm_id)),
            )
        finally:
            await conn.close()
        if row:
            return row["latitude"], row["longitude"], row["name"], row["location"]
    except Exception as e:
        logger.debug("Failed to fetch coordinates for farm %s: %s", farm_id, e)
    return None, None, None, None


async def _resolve_target_farm_and_coords(
    farm_id: Optional[str],
    latitude: Optional[float],
    longitude: Optional[float],
) -> Tuple[Optional[str], float, float, str, Optional[str], str]:
    """
    Resolve `(effective_farm_id, lat, lon, target_name, farm_location, coord_origin)`
    prioritizing explicit coordinates if given, then the real Farm's GPS in PostgreSQL,
    then geocoding the real Farm's `location` string if GPS columns are NULL.
    """
    eff_farm_id = _resolve_active_farm_id(farm_id)
    target_lat = latitude
    target_lon = longitude
    target_name = "Khu vực canh tác"
    target_loc: Optional[str] = None
    coord_origin = "explicit_coordinates" if (latitude is not None and longitude is not None) else "default_fallback"

    if eff_farm_id:
        f_lat, f_lon, f_name, f_loc = await _fetch_farm_coordinates(eff_farm_id)
        if f_name:
            target_name = f_name
        if f_loc:
            target_loc = f_loc
        if target_lat is None or target_lon is None:
            if f_lat is not None and f_lon is not None:
                target_lat, target_lon = f_lat, f_lon
                coord_origin = "farm_gps_database"
            elif f_loc:
                g_lat, g_lon = await _geocode_farm_location(f_loc)
                if g_lat is not None and g_lon is not None:
                    target_lat, target_lon = g_lat, g_lon
                    coord_origin = "farm_location_geocoded"

    coords = _get_default_coordinates(target_lat, target_lon)
    return eff_farm_id, coords["lat"], coords["lon"], target_name, target_loc, coord_origin


def _format_cached_current(eff_farm_id: Optional[str], cached: Dict[str, Any]) -> MCPToolResult:
    cur = cached["current"]
    wind_ms = cur.get("wind_speed_10m_ms") if cur.get("wind_speed_10m_ms") is not None else (cur.get("wind_speed_2m_ms") or 0.0)
    wind_kmh = round(float(wind_ms) * 3.6, 1)
    return MCPToolResult.json_result({
        "farm_id": eff_farm_id,
        "farm_name": cached.get("_farm_name"),
        "location": cached.get("_location") or cached.get("_farm_name"),
        "temperature": cur.get("temperature_c"),
        "humidity": cur.get("humidity_pct"),
        "wind_speed": wind_kmh,
        "wind_speed_10m_ms": round(float(wind_ms), 2),
        "rainfall": cur.get("rain_mm", 0.0),
        "pressure": cur.get("pressure_hpa"),
        "condition": cur.get("condition") or cur.get("description") or "Có mây",
        "description": cur.get("description") or cur.get("condition") or "",
        "observed_at": cur.get("observed_at") or cached.get("_fetched_at") or cached.get("fetched_at"),
        "timezone": cached.get("timezone") or "Asia/Ho_Chi_Minh",
        "source": "database_cache",
        "coord": {"lat": cached.get("_lat"), "lon": cached.get("_lon")},
    })


async def get_current_weather(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Get current weather conditions at the real farm location from Open-Meteo (or fresh 15m DB cache)."""
    eff_farm_id = _resolve_active_farm_id(farm_id)

    # 1. Check fresh local database cache first (<= 15 minutes old) when no custom lat/lon override
    if latitude is None and longitude is None:
        fresh_cached = await _fetch_weather_cache_for_farm(eff_farm_id, require_fresh=True)
        if fresh_cached and isinstance(fresh_cached.get("current"), dict):
            return _format_cached_current(eff_farm_id, fresh_cached)

    # 2. Resolve real farm coordinates from PostgreSQL
    eff_farm_id, lat, lon, target_name, target_loc, coord_origin = await _resolve_target_farm_and_coords(
        eff_farm_id, latitude, longitude
    )

    logger.info(
        "Calling Open-Meteo /forecast API for current weather (farm=%s, name=%s, lat=%.5f, lon=%.5f, origin=%s)",
        eff_farm_id, target_name, lat, lon, coord_origin,
    )

    # 3. Call live Open-Meteo API with canonical m/s wind unit
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,precipitation,weather_code",
        "wind_speed_unit": "ms",
        "timezone": "Asia/Ho_Chi_Minh",
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(OPEN_METEO_BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()

        weather_receipt("Open-Meteo", OPEN_METEO_BASE_URL, params, data)

        curr = data.get("current", {})
        curr_units = data.get("current_units", {}) or {}
        wmo_code = curr.get("weather_code", 0)
        cond_vi, cond_en, icon = WMO_CODE_MAP.get(wmo_code, ("Có mây", "partly cloudy", "03d"))
        w10_raw = curr.get("wind_speed_10m")
        wind_unit = str(curr_units.get("wind_speed_10m") or "m/s").lower()
        if w10_raw is None:
            w10_ms = 0.0
            w10_kmh = 0.0
        elif "km" in wind_unit:
            w10_kmh = float(w10_raw)
            w10_ms = w10_kmh / 3.6
        else:
            w10_ms = float(w10_raw)
            w10_kmh = w10_ms * 3.6
        w2_ms = convert_wind_10m_to_2m(w10_kmh) if w10_raw is not None else 2.0

        display_label = f"{target_name} ({target_loc})" if target_loc and target_loc.lower() not in target_name.lower() else target_name
        result = {
            "farm_id": eff_farm_id,
            "farm_name": display_label,
            "location": target_loc or target_name,
            "temperature": curr.get("temperature_2m"),
            "humidity": curr.get("relative_humidity_2m"),
            "pressure": curr.get("surface_pressure"),
            "wind_speed": round(w10_kmh, 1),
            "wind_speed_10m_ms": round(w10_ms, 2),
            "wind_speed_2m_ms": round(float(w2_ms), 2),
            "rainfall": curr.get("precipitation", 0.0) if curr.get("precipitation") is not None else 0.0,
            "condition": cond_vi,
            "description": cond_en,
            "icon": icon,
            "observed_at": curr.get("time"),
            "timezone": data.get("timezone") or "Asia/Ho_Chi_Minh",
            "source": "open-meteo",
            "coordinate_source": coord_origin,
            "coord": {"lat": lat, "lon": lon},
        }
        return MCPToolResult.json_result(result)

    except Exception as e:
        # Offline resilience: fallback to stale database cache if available (with provenance stale warning)
        if eff_farm_id:
            stale_cached = await _fetch_weather_cache_for_farm(eff_farm_id, require_fresh=False)
            if stale_cached and isinstance(stale_cached.get("current"), dict):
                return _format_cached_current(eff_farm_id, stale_cached)
        logger.error("Open-Meteo API error: %s", e)
        return _build_connection_error_result(
            action_type="Lấy dữ liệu thời tiết hiện tại",
            target_location=target_name,
            original_error=str(e),
            farm_id=eff_farm_id,
        )


async def get_weather_forecast(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    days: int = 5,
    farm_id: Optional[str] = None,
    granularity: str = "daily",
    hours_ahead: int = 24,
) -> MCPToolResult:
    """Single forecast tool: daily weather or hourly temperature, humidity, wind, and precipitation at real farm GPS."""
    eff_farm_id = _resolve_active_farm_id(farm_id)
    if granularity not in ("daily", "hourly"):
        return MCPToolResult.error("granularity phải là 'daily' hoặc 'hourly'.")
    if granularity == "hourly":
        from app.mcp.tools.forecast_tool import predict_environment
        result = await predict_environment(farm_id=eff_farm_id, hours_ahead=hours_ahead)
    else:
        result = await _get_daily_weather_forecast(latitude, longitude, days, eff_farm_id)
    if result.isError:
        return result
    payload = json.loads(result.content[0]["text"])
    payload["granularity"] = granularity
    payload['timezone'] = payload.get('timezone') or 'Asia/Ho_Chi_Minh'
    if granularity == "hourly":
        payload["source"] = "open-meteo"
        payload["forecast"] = [
            {
                "datetime": item["forecast_time"],
                "temperature": item["predicted_temperature"],
                "humidity": item["predicted_humidity"],
                "wind_speed_10m_ms": item.get("wind_speed_10m_ms"),
                "precipitation_mm": item.get("precipitation_mm"),
                "condition": item["condition_evaluation"],
            }
            for item in payload.get("predictions", [])
        ]
    requested = hours_ahead if granularity=='hourly' else days
    payload['coverage'] = {'requested':requested,'returned':len(payload.get('forecast',[])),
                           'complete':len(payload.get('forecast',[]))>=requested}
    return MCPToolResult.json_result(payload)


def _format_cached_forecast(eff_farm_id: Optional[str], cached: Dict[str, Any], days: int) -> MCPToolResult:
    daily = cached["daily_records"]
    fc_rows = [d for d in daily if d.get("is_forecast")] or daily[-max(int(days or 5), 1):]
    forecasts = []
    for idx, d in enumerate(fc_rows[:max(int(days or 5), 1)], 1):
        rain_mm = float(d.get("rain_mm") or 0.0)
        pop = float(d.get("pop_pct") or 0.0)
        cond = "Mưa rào" if rain_mm >= 5.0 else ("Có mưa nhỏ" if rain_mm > 0.5 or pop >= 70 else "Có mây / Nắng nhẹ")
        forecasts.append({
            "day": d.get("date") or f"Ngày {idx}",
            "datetime": d.get("date"),
            "temp_min": d.get("tmin_c"),
            "temp_max": d.get("tmax_c"),
            "humidity": d.get("rhmean_pct") or d.get("rhmax_pct"),
            "rain_prob": pop,
            "rain_mm": rain_mm,
            "et0_mm": d.get("et0_fao_reference_mm"),
            "condition": cond,
        })
    return MCPToolResult.json_result({
        "farm_id": eff_farm_id,
        "farm_name": cached.get("_farm_name"),
        "location": cached.get("_location"),
        "forecast": forecasts,
        "source": "database_cache",
        "coord": {"lat": cached.get("_lat"), "lon": cached.get("_lon")},
    })


async def _get_daily_weather_forecast(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    days: int = 5,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Get weather forecast at the real farm location from Open-Meteo (or fresh 15m DB cache)."""
    eff_farm_id = _resolve_active_farm_id(farm_id)
    req_days = min(max(int(days or 5), 1), 7)

    if latitude is None and longitude is None:
        fresh_cached = await _fetch_weather_cache_for_farm(eff_farm_id, require_fresh=True)
        if fresh_cached and isinstance(fresh_cached.get("daily_records"), list) and fresh_cached["daily_records"]:
            return _format_cached_forecast(eff_farm_id, fresh_cached, req_days)

    eff_farm_id, lat, lon, target_name, target_loc, coord_origin = await _resolve_target_farm_and_coords(
        eff_farm_id, latitude, longitude
    )

    logger.info(
        "Calling Open-Meteo /forecast API for %d-day forecast (farm=%s, name=%s, lat=%.5f, lon=%.5f)",
        req_days, eff_farm_id, target_name, lat, lon,
    )

    params = {
        "latitude": lat,
        "longitude": lon,
        "daily": (
            "temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,"
            "wind_speed_10m_max,precipitation_sum,precipitation_probability_max,"
            "et0_fao_evapotranspiration,weather_code"
        ),
        "wind_speed_unit": "ms",
        "forecast_days": req_days,
        "timezone": "Asia/Ho_Chi_Minh",
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(OPEN_METEO_BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()

        weather_receipt("Open-Meteo", OPEN_METEO_BASE_URL, params, data)

        daily_data = data.get("daily", {})
        dates = daily_data.get("time", [])
        t_max_arr = daily_data.get("temperature_2m_max", [])
        t_min_arr = daily_data.get("temperature_2m_min", [])
        rh_arr = daily_data.get("relative_humidity_2m_mean", [])
        rain_arr = daily_data.get("precipitation_sum", [])
        pop_arr = daily_data.get("precipitation_probability_max", [])
        et0_arr = daily_data.get("et0_fao_evapotranspiration", [])
        code_arr = daily_data.get("weather_code", [])

        forecasts = []
        for i in range(min(len(dates), req_days)):
            code = code_arr[i] if i < len(code_arr) else 0
            cond_vi, _, _ = WMO_CODE_MAP.get(code, ("Có mây", "partly cloudy", "03d"))
            forecasts.append({
                "day": dates[i],
                "datetime": dates[i],
                "temp_min": t_min_arr[i] if i < len(t_min_arr) else None,
                "temp_max": t_max_arr[i] if i < len(t_max_arr) else None,
                "humidity": rh_arr[i] if i < len(rh_arr) else None,
                "rain_prob": pop_arr[i] if i < len(pop_arr) else 0,
                "rain_mm": rain_arr[i] if i < len(rain_arr) else 0.0,
                "et0_mm": et0_arr[i] if i < len(et0_arr) else None,
                "condition": cond_vi,
            })

        display_label = f"{target_name} ({target_loc})" if target_loc and target_loc.lower() not in target_name.lower() else target_name
        return MCPToolResult.json_result({
            "farm_id": eff_farm_id,
            "farm_name": display_label,
            "location": target_loc or target_name,
            "forecast": forecasts,
            "source": "open-meteo",
            "coordinate_source": coord_origin,
            "coord": {"lat": lat, "lon": lon},
        })

    except Exception as e:
        if eff_farm_id:
            stale_cached = await _fetch_weather_cache_for_farm(eff_farm_id, require_fresh=False)
            if stale_cached and isinstance(stale_cached.get("daily_records"), list) and stale_cached["daily_records"]:
                return _format_cached_forecast(eff_farm_id, stale_cached, req_days)
        logger.error("Open-Meteo forecast error: %s", e)
        return _build_connection_error_result(
            action_type=f"Dự báo thời tiết {req_days} ngày tới",
            target_location=target_name,
            original_error=str(e),
            farm_id=eff_farm_id,
        )


def register_weather_tools() -> None:
    """Register weather tools with Open-Meteo provider and automatic active farm binding."""
    tool_registry.register(
        name="weather.get_current",
        description="Lấy dữ liệu thời tiết thực tế hiện tại tại vị trí nông trại đang chọn từ dịch vụ khí tượng Open-Meteo API (backend tự nạp tọa độ GPS từ nông trại thực tế)",
        handler=get_current_weather,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "UUID của nông trại (tùy chọn, tự động lấy từ nông trại đang chọn)"},
                "latitude": {"type": "number", "description": "Vĩ độ tùy chọn (bỏ trống để tự lấy GPS của nông trại)"},
                "longitude": {"type": "number", "description": "Kinh độ tùy chọn (bỏ trống để tự lấy GPS của nông trại)"},
            },
        ),
        category="weather",
        operation_kind="weather_current",
        tags=["weather", "current_weather", "open-meteo", "meteorology", "rain", "temperature", "wind"],
        additional_search_text=(
            "thời tiết hiện tại bây giờ hôm nay ngoài trời nắng mưa gió áp suất khí quyển "
            "nhiệt độ ngoài trời độ ẩm ngoài trời current weather today outdoor conditions"
        ),
    )
    tool_registry.register(
        name="weather.get_forecast",
        description="Dự báo thời tiết tại nông trại từ Open-Meteo theo ngày (1-7 ngày: nhiệt độ, mưa, ETo) hoặc theo giờ (1-72 giờ: nhiệt độ, độ ẩm, cảnh báo). Backend tự nạp tọa độ GPS từ nông trại thực tế.",
        handler=get_weather_forecast,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "UUID của nông trại (tùy chọn, tự động lấy từ nông trại đang chọn)"},
                "latitude": {"type": "number", "description": "Vĩ độ tùy chọn (bỏ trống để tự lấy GPS của nông trại)"},
                "longitude": {"type": "number", "description": "Kinh độ tùy chọn (bỏ trống để tự lấy GPS của nông trại)"},
                "days": {"type": "integer", "description": "Số ngày dự báo (1-7, mặc định 5)", "default": 5},
                "granularity": {"type": "string", "enum": ["daily", "hourly"], "default": "daily", "description": "daily: theo ngày; hourly: theo giờ"},
                "hours_ahead": {"type": "integer", "minimum": 1, "maximum": 72, "default": 24, "description": "Số giờ dự báo khi granularity=hourly"},
            },
        ),
        category="weather",
        operation_kind="weather_forecast",
        tags=["weather", "forecast", "open-meteo", "rain_forecast", "et0", "meteorology"],
        additional_search_text=(
            "dự báo thời tiết dự báo mưa thời tiết ngày mai vài ngày tới tuần tới mấy ngày tới "
            "theo giờ từng giờ lượng mưa sắp tới weather forecast tomorrow next days rain probability"
        ),
    )
