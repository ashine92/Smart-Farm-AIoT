"""
Weather Tool - Pure Open-Meteo Meteorological Service Integration through MCP.

Source-of-Truth: Every response MUST include a `source` field:
  - "open-meteo"   → live or cached meteorological data from Open-Meteo
  - "database_cache" → cached Open-Meteo observation from PostgreSQL
"""

import logging
import os
from typing import Any, Dict, Optional

import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.services.weather.open_meteo import WMO_CODE_MAP, convert_wind_10m_to_2m

logger = logging.getLogger(__name__)

OPEN_METEO_BASE_URL = "https://api.open-meteo.com/v1/forecast"


def _get_default_coordinates(latitude: Optional[float], longitude: Optional[float]) -> dict:
    """Extract coordinates with fallback to configured farm/defaults."""
    return {
        "lat": latitude or float(os.getenv("WEATHER_LATITUDE", "10.847965")),
        "lon": longitude or float(os.getenv("WEATHER_LONGITUDE", "106.786405")),
    }


def _build_connection_error_result(
    action_type: str,
    target_location: str,
    original_error: str,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Build a helpful Vietnamese error message when Open-Meteo is unreachable.
    Notifies the user clearly and recommends actionable steps or alternative tools."""
    farm_ref = f" (Mã nông trại: `{farm_id}`)" if farm_id and farm_id != "00000000-0000-0000-0000-000000000000" else ""
    return MCPToolResult.error(
        f"❌ **MẤT KẾT NỐI TỚI DỊCH VỤ KHÍ TƯỢNG OPEN-METEO**\n\n"
        f"- **Thao tác yêu cầu:** {action_type} tại **{target_location}**{farm_ref}\n"
        f"- **Nguyên nhân chi tiết:** Dịch vụ Open-Meteo API (`https://api.open-meteo.com`) không thể kết nối hoặc phản hồi quá thời gian quy định.\n"
        f"- **Chi tiết kỹ thuật:** `{original_error}`\n\n"
        f"💡 **Hướng giải quyết & Công cụ thay thế đề xuất:**\n"
        f"1. **Kiểm tra dữ liệu trạm quan trắc IoT nội bộ:** Nếu bạn cần biết nhiệt độ, độ ẩm hoặc lượng mưa thực tế tại nông trại, bạn có thể gọi công cụ **`database.query_sensors`** bằng lệnh: `Tra cứu dữ liệu cảm biến mới nhất trạm SENSOR_2`.\n"
        f"2. **Tra cứu thông tin thời tiết qua Internet (Web Search):** Bạn có thể dùng công cụ **`web.search`** bằng cách gõ: `Tìm trên mạng dự báo thời tiết tại {target_location}`.\n"
        f"3. **Kiểm tra đường truyền mạng:** Đảm bảo hệ thống có kết nối Internet ra ngoài để truy cập cổng API `api.open-meteo.com`.\n"
        f"4. **Thử lại sau ít phút:** Dịch vụ Open-Meteo có thể gặp sự cố nghẽn mạng tạm thời."
    )


async def _fetch_weather_cache_for_farm(farm_id: Optional[str]) -> Optional[Dict[str, Any]]:
    """Lookup the latest Open-Meteo weather_cache entry in PostgreSQL for farm_id."""
    if not farm_id or farm_id in ("00000000-0000-0000-0000-000000000000", "ALL"):
        return None
    try:
        import asyncpg
        import json
        from uuid import UUID
        from app.core.config import get_settings

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=2.0)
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
        await conn.close()
        if not row:
            return None
        raw = row["data"]
        if isinstance(raw, str):
            raw = json.loads(raw)
        if isinstance(raw, dict):
            from app.citations.provenance import record_source
            from app.services.weather.service import WeatherService
            from datetime import datetime,timezone
            fetched=row['fetched_at'];fetched=fetched.replace(tzinfo=timezone.utc) if fetched.tzinfo is None else fetched
            age=max(0,(datetime.now(timezone.utc)-fetched).total_seconds())
            current=raw.get('current') or {}
            # Units come from WeatherObservation.to_dict's typed contract, not
            # a model-generated interpretation of cached values.
            units={'temperature_c':'°C','humidity_pct':'%','wind_speed_10m_ms':'m/s',
                   'wind_speed_2m_ms':'m/s','rain_mm':'mm','pressure_hpa':'hPa'}
            record_source('weather_cache','Cache thời tiết của trang trại',provider=row['source'],state='forecast_model',
                scope={'farm_id':str(farm_id),'latitude':row['latitude'],'longitude':row['longitude'],'cache_fetched_at':str(row['fetched_at']),
                       'cache_age_seconds':round(age,3),'cache_freshness_limit_seconds':WeatherService.CACHE_TTL_MINUTES*60},
                data_time=(raw.get('request_provenance') or {}).get('response_current_time'),
                fields=[{'parameter':key,'value':current[key],'unit':unit} for key,unit in units.items() if key in current],
                limitations=['Cache không phải số đo tại ruộng; thời điểm lưu cache khác thời điểm dữ liệu.'])
            raw["_farm_name"] = row["farm_name"]
            raw["_location"] = row["location"]
            raw["_lat"] = row["latitude"]
            raw["_lon"] = row["longitude"]
            return raw
    except Exception as e:
        logger.debug(f"weather_cache lookup skipped: {e}")
    return None


async def _fetch_farm_coordinates(farm_id: Optional[str]) -> tuple[Optional[float], Optional[float], Optional[str], Optional[str]]:
    """Fetch coordinates and name for farm_id from database if available."""
    if not farm_id or farm_id in ("00000000-0000-0000-0000-000000000000", "ALL"):
        return None, None, None, None
    try:
        import asyncpg
        from uuid import UUID
        from app.core.config import get_settings

        db_url = get_settings().async_database_url.replace("+asyncpg", "")
        conn = await asyncpg.connect(db_url, timeout=2.0)
        row = await conn.fetchrow(
            "SELECT name, location, latitude, longitude FROM farms WHERE id = $1::uuid",
            UUID(str(farm_id)),
        )
        await conn.close()
        if row:
            return row["latitude"], row["longitude"], row["name"], row["location"]
    except Exception as e:
        logger.debug(f"Failed to fetch coordinates for farm {farm_id}: {e}")
    return None, None, None, None


async def get_current_weather(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Get current weather conditions exclusively from Open-Meteo (live API or farm database cache)."""
    # 1. Check local database cache first
    cached = await _fetch_weather_cache_for_farm(farm_id)
    if cached and isinstance(cached.get("current"), dict):
        cur = cached["current"]
        wind_ms = cur.get("wind_speed_10m_ms") or cur.get("wind_speed_2m_ms") or 0
        return MCPToolResult.json_result({
            "farm_id": farm_id,
            "farm_name": cached.get("_farm_name"),
            "location": cached.get("_location"),
            "temperature": cur.get("temperature_c"),
            "humidity": cur.get("humidity_pct"),
            "wind_speed": round(float(wind_ms), 1),
            "rainfall": cur.get("rain_mm", 0.0),
            "pressure": cur.get("pressure_hpa"),
            "condition": cur.get("condition") or cur.get("description") or "Có mây",
            "description": cur.get("description") or cur.get("condition") or "",
            "observed_at": (cached.get('request_provenance') or {}).get('response_current_time'),
            "source": cached.get("source", "open-meteo"),
            "coord": {"lat": cached.get("_lat"), "lon": cached.get("_lon")},
        })

    # 2. Determine target coordinates
    target_lat = latitude
    target_lon = longitude
    target_name = "Khu vực canh tác"
    if farm_id:
        f_lat, f_lon, f_name, f_loc = await _fetch_farm_coordinates(farm_id)
        if f_lat is not None and f_lon is not None:
            target_lat, target_lon = f_lat, f_lon
        if f_name:
            target_name = f_name

    coords = _get_default_coordinates(target_lat, target_lon)
    lat = coords["lat"]
    lon = coords["lon"]

    logger.info("Calling Open-Meteo /forecast API for current weather (lat=%.4f, lon=%.4f)", lat, lon)

    # 3. Call Open-Meteo API
    params = {
        "latitude": lat,
        "longitude": lon,
        "wind_speed_unit": "ms",
        "current": "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,precipitation,weather_code",
        "timezone": "Asia/Ho_Chi_Minh",
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(OPEN_METEO_BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()
            from app.citations.provenance import weather_receipt
            weather_receipt('Open-Meteo', OPEN_METEO_BASE_URL, params, data)

        curr = data.get("current", {})
        wmo_code = curr.get("weather_code", 0)
        cond_vi, cond_en, icon = WMO_CODE_MAP.get(wmo_code, ("Có mây", "partly cloudy", "03d"))
        w10 = curr.get("wind_speed_10m")
        w2 = convert_wind_10m_to_2m(w10) if w10 is not None else 2.0

        result = {
            "farm_id": farm_id,
            "farm_name": target_name,
            "location": target_name,
            "temperature": curr.get("temperature_2m"),
            "humidity": curr.get("relative_humidity_2m"),
            "pressure": curr.get("surface_pressure"),
            "wind_speed": round(float(w10 or 0.0), 1),
            "wind_speed_2m_ms": round(float(w2), 2),
            "rainfall": curr.get("precipitation", 0.0) or 0.0,
            "condition": cond_vi,
            "description": cond_en,
            "icon": icon,
            "observed_at": curr.get("time"),
            "source": "open-meteo",
            "coord": {"lat": lat, "lon": lon},
        }
        return MCPToolResult.json_result(result)

    except httpx.TimeoutException:
        logger.error("Open-Meteo API timeout (>8s)")
        return _build_connection_error_result(
            action_type="Lấy dữ liệu thời tiết hiện tại",
            target_location=target_name,
            original_error="Quá thời gian kết nối tới máy chủ Open-Meteo (>8s timeout)",
            farm_id=farm_id,
        )

    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        logger.error("Open-Meteo API HTTP error %d: %s", status, e)
        return _build_connection_error_result(
            action_type="Lấy dữ liệu thời tiết hiện tại",
            target_location=target_name,
            original_error=f"Máy chủ Open-Meteo trả về lỗi HTTP {status}",
            farm_id=farm_id,
        )

    except Exception as e:
        logger.error("Open-Meteo API error: %s", e, exc_info=True)
        return _build_connection_error_result(
            action_type="Lấy dữ liệu thời tiết hiện tại",
            target_location=target_name,
            original_error=str(e),
            farm_id=farm_id,
        )


async def get_weather_forecast(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    days: int = 5,
    farm_id: Optional[str] = None,
    granularity: str = "daily",
    hours_ahead: int = 24,
) -> MCPToolResult:
    """Single forecast tool: daily weather or hourly temperature/humidity at farm GPS."""
    import json
    if granularity not in ("daily", "hourly"):
        return MCPToolResult.error("granularity phải là 'daily' hoặc 'hourly'.")
    if granularity == "hourly":
        from app.mcp.tools.forecast_tool import predict_environment
        result = await predict_environment(farm_id=farm_id, hours_ahead=hours_ahead)
    else:
        result = await _get_daily_weather_forecast(latitude, longitude, days, farm_id)
    if result.isError:
        return result
    payload = json.loads(result.content[0]["text"])
    payload["granularity"] = granularity
    if granularity == "hourly":
        payload["source"] = "open-meteo"
        payload["forecast"] = [
            {"datetime": item["forecast_time"], "temperature": item["predicted_temperature"],
             "humidity": item["predicted_humidity"], "condition": item["condition_evaluation"]}
            for item in payload.get("predictions", [])
        ]
    return MCPToolResult.json_result(payload)


async def _get_daily_weather_forecast(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    days: int = 5,
    farm_id: Optional[str] = None,
) -> MCPToolResult:
    """Get weather forecast exclusively from Open-Meteo (live API or farm database cache)."""
    # 1. Check local database cache first
    cached = await _fetch_weather_cache_for_farm(farm_id)
    if cached and isinstance(cached.get("daily_records"), list) and cached["daily_records"]:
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
            "farm_id": farm_id,
            "farm_name": cached.get("_farm_name"),
            "location": cached.get("_location"),
            "forecast": forecasts,
            "source": cached.get("source", "open-meteo"),
        })

    # 2. Determine target coordinates
    target_lat = latitude
    target_lon = longitude
    target_name = "Khu vực canh tác"
    if farm_id:
        f_lat, f_lon, f_name, f_loc = await _fetch_farm_coordinates(farm_id)
        if f_lat is not None and f_lon is not None:
            target_lat, target_lon = f_lat, f_lon
        if f_name:
            target_name = f_name

    coords = _get_default_coordinates(target_lat, target_lon)
    lat = coords["lat"]
    lon = coords["lon"]
    req_days = min(max(int(days or 5), 1), 7)

    logger.info("Calling Open-Meteo /forecast API for %d-day forecast (lat=%.4f, lon=%.4f)", req_days, lat, lon)

    # 3. Call Open-Meteo API
    params = {
        "latitude": lat,
        "longitude": lon,
        "wind_speed_unit": "ms",
        "daily": (
            "temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,"
            "wind_speed_10m_max,precipitation_sum,precipitation_probability_max,"
            "et0_fao_evapotranspiration,weather_code"
        ),
        "forecast_days": req_days,
        "timezone": "Asia/Ho_Chi_Minh",
    }

    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            response = await client.get(OPEN_METEO_BASE_URL, params=params)
            response.raise_for_status()
            data = response.json()
            from app.citations.provenance import weather_receipt
            weather_receipt('Open-Meteo', OPEN_METEO_BASE_URL, params, data)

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

        return MCPToolResult.json_result({
            "farm_id": farm_id,
            "farm_name": target_name,
            "location": target_name,
            "forecast": forecasts,
            "source": "open-meteo",
            "coord": {"lat": lat, "lon": lon},
        })

    except httpx.TimeoutException:
        logger.error("Open-Meteo forecast API timeout (>8s)")
        return _build_connection_error_result(
            action_type=f"Dự báo thời tiết {req_days} ngày tới",
            target_location=target_name,
            original_error="Quá thời gian kết nối tới máy chủ Open-Meteo (>8s timeout)",
            farm_id=farm_id,
        )

    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        logger.error("Open-Meteo forecast API HTTP error %d: %s", status, e)
        return _build_connection_error_result(
            action_type=f"Dự báo thời tiết {req_days} ngày tới",
            target_location=target_name,
            original_error=f"Máy chủ Open-Meteo trả về lỗi HTTP {status}",
            farm_id=farm_id,
        )

    except Exception as e:
        logger.error("Open-Meteo forecast error: %s", e, exc_info=True)
        return _build_connection_error_result(
            action_type=f"Dự báo thời tiết {req_days} ngày tới",
            target_location=target_name,
            original_error=str(e),
            farm_id=farm_id,
        )


def register_weather_tools() -> None:
    """Register weather tools with Open-Meteo provider."""
    tool_registry.register(
        name="weather.get_current",
        operation_kind="weather_current",
        description="Lấy dữ liệu thời tiết thực tế hiện tại tại vị trí nông trại từ dịch vụ khí tượng Open-Meteo API",
        handler=get_current_weather,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "UUID của nông trại (tùy chọn)"},
                "latitude": {"type": "number", "description": "Vĩ độ (latitude)"},
                "longitude": {"type": "number", "description": "Kinh độ (longitude)"},
            },
        ),
    )
    tool_registry.register(
        name="weather.get_forecast",
        operation_kind="weather_forecast",
        description="Dự báo thời tiết từ Open-Meteo theo ngày (1-7 ngày: nhiệt độ, mưa, ETo) hoặc theo giờ (1-72 giờ: nhiệt độ, độ ẩm, cảnh báo). Không phải mô hình dự báo riêng trong nhà màng.",
        handler=get_weather_forecast,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {"type": "string", "description": "UUID của nông trại (tùy chọn)"},
                "latitude": {"type": "number", "description": "Vĩ độ (latitude)"},
                "longitude": {"type": "number", "description": "Kinh độ (longitude)"},
                "days": {"type": "integer", "description": "Số ngày dự báo (1-7)", "default": 5},
                "granularity": {"type": "string", "enum": ["daily", "hourly"], "default": "daily", "description": "daily: theo ngày; hourly: theo giờ, cần farm_id có tọa độ GPS"},
                "hours_ahead": {"type": "integer", "minimum": 1, "maximum": 72, "default": 24, "description": "Số giờ dự báo khi granularity=hourly"},
            },
        ),
    )

