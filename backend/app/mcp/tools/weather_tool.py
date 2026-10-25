"""
Weather Tool - OpenWeatherMap API integration through MCP.

Source-of-Truth: Every response MUST include a `source` field:
  - "openweathermap" → live API data
  - "dữ liệu_mẫu"   → sample/fallback data (API key missing)
"""

import logging
import os
from typing import Any, Dict, Optional

import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)

_PLACEHOLDER_KEYS = {"", "your_openweathermap_api_key", "your_api_key"}


def _get_weather_config(latitude: Optional[float], longitude: Optional[float]) -> dict:
    """Centralised config extraction with validation."""
    api_key = os.getenv("WEATHER_API_KEY", "").strip()
    return {
        "api_key": api_key,
        "is_real_key": bool(api_key) and api_key not in _PLACEHOLDER_KEYS,
        "lat": latitude or float(os.getenv("WEATHER_LATITUDE", "10.8231")),
        "lon": longitude or float(os.getenv("WEATHER_LONGITUDE", "106.6297")),
        "base_url": os.getenv("WEATHER_API_URL", "https://api.openweathermap.org/data/2.5").rstrip("/"),
    }


def _sample_current() -> MCPToolResult:
    """Return clearly-marked sample data when API is not configured."""
    logger.warning("Weather API key not configured — returning sample data")
    return MCPToolResult.json_result({
        "temperature": 28.5,
        "humidity": 75,
        "wind_speed": 5.2,
        "rainfall": 0,
        "condition": "Có mây",
        "description": "mây rải rác",
        "icon": "03d",
        "source": "dữ liệu_mẫu",
        "note": "API key chưa được cấu hình. Cài đặt WEATHER_API_KEY trong .env để nhận dữ liệu thực.",
    })


def _sample_forecast(days: int) -> MCPToolResult:
    """Return clearly-marked sample forecast data."""
    logger.warning("Weather API key not configured — returning sample forecast")
    return MCPToolResult.json_result({
        "forecast": [
            {"day": i + 1, "temp_min": 24, "temp_max": 32, "humidity": 70,
             "rain_prob": 30, "condition": "Có mây"}
            for i in range(days)
        ],
        "source": "dữ liệu_mẫu",
        "note": "API key chưa được cấu hình.",
    })


async def get_current_weather(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> MCPToolResult:
    """Get current weather conditions from OpenWeatherMap."""
    cfg = _get_weather_config(latitude, longitude)

    if not cfg["is_real_key"]:
        return _sample_current()

    logger.info(
        "Calling OpenWeatherMap /weather API (lat=%.4f, lon=%.4f)",
        cfg["lat"], cfg["lon"],
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{cfg['base_url']}/weather",
                params={
                    "lat": cfg["lat"],
                    "lon": cfg["lon"],
                    "appid": cfg["api_key"],
                    "units": "metric",
                    "lang": "vi",
                },
            )
            response.raise_for_status()
            data = response.json()

        result = {
            "temperature": data["main"]["temp"],
            "feels_like": data["main"].get("feels_like"),
            "humidity": data["main"]["humidity"],
            "pressure": data["main"].get("pressure"),
            "wind_speed": data["wind"]["speed"],
            "wind_deg": data["wind"].get("deg"),
            "rainfall": data.get("rain", {}).get("1h", 0),
            "condition": data["weather"][0]["main"],
            "description": data["weather"][0]["description"],
            "icon": data["weather"][0]["icon"],
            "visibility": data.get("visibility"),
            "clouds": data.get("clouds", {}).get("all"),
            "source": "openweathermap",
            "location": data.get("name", ""),
            "coord": {"lat": cfg["lat"], "lon": cfg["lon"]},
        }
        logger.info(
            "Weather API success: %.1f°C, %d%% humidity, %s",
            result["temperature"], result["humidity"], result["condition"],
        )
        return MCPToolResult.json_result(result)

    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        if status == 401:
            logger.error("Weather API: Invalid API key (HTTP 401)")
            return MCPToolResult.error(
                "Weather API key không hợp lệ. Kiểm tra WEATHER_API_KEY trong .env."
            )
        logger.error("Weather API HTTP error %d: %s", status, e)
        return MCPToolResult.error(f"Weather API lỗi HTTP {status}: {str(e)}")

    except httpx.TimeoutException:
        logger.error("Weather API timeout (>10s)")
        return MCPToolResult.error("Weather API không phản hồi (timeout). Thử lại sau.")

    except Exception as e:
        logger.error("Weather API error: %s", e, exc_info=True)
        return MCPToolResult.error(f"Weather API failed: {str(e)}")


async def get_weather_forecast(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    days: int = 5,
) -> MCPToolResult:
    """Get weather forecast from OpenWeatherMap."""
    cfg = _get_weather_config(latitude, longitude)

    if not cfg["is_real_key"]:
        return _sample_forecast(days)

    logger.info(
        "Calling OpenWeatherMap /forecast API (lat=%.4f, lon=%.4f, days=%d)",
        cfg["lat"], cfg["lon"], days,
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{cfg['base_url']}/forecast",
                params={
                    "lat": cfg["lat"],
                    "lon": cfg["lon"],
                    "appid": cfg["api_key"],
                    "units": "metric",
                    "lang": "vi",
                    "cnt": days * 8,
                },
            )
            response.raise_for_status()
            data = response.json()

        forecasts = []
        for item in data.get("list", [])[:days * 8:8]:
            forecasts.append({
                "datetime": item["dt_txt"],
                "temperature": item["main"]["temp"],
                "temp_min": item["main"]["temp_min"],
                "temp_max": item["main"]["temp_max"],
                "humidity": item["main"]["humidity"],
                "condition": item["weather"][0]["main"],
                "description": item["weather"][0]["description"],
                "rain_probability": round(item.get("pop", 0) * 100, 1),
            })

        logger.info("Forecast API success: %d forecast entries", len(forecasts))
        return MCPToolResult.json_result({
            "forecast": forecasts,
            "source": "openweathermap",
            "location": data.get("city", {}).get("name", ""),
        })

    except httpx.HTTPStatusError as e:
        status = e.response.status_code
        if status == 401:
            logger.error("Forecast API: Invalid API key (HTTP 401)")
            return MCPToolResult.error(
                "Weather API key không hợp lệ. Kiểm tra WEATHER_API_KEY trong .env."
            )
        logger.error("Forecast API HTTP error %d: %s", status, e)
        return MCPToolResult.error(f"Forecast API lỗi HTTP {status}: {str(e)}")

    except httpx.TimeoutException:
        logger.error("Forecast API timeout (>10s)")
        return MCPToolResult.error("Forecast API không phản hồi (timeout). Thử lại sau.")

    except Exception as e:
        logger.error("Weather forecast error: %s", e, exc_info=True)
        return MCPToolResult.error(f"Forecast failed: {str(e)}")


def register_weather_tools() -> None:
    """Register weather tools."""
    tool_registry.register(
        name="weather.get_current",
        description="Lấy dữ liệu thời tiết thực tế hiện tại tại vị trí nông trại từ dịch vụ khí tượng Open-Meteo API",
        handler=get_current_weather,
        input_schema=ToolInputSchema(
            properties={
                "latitude": {"type": "number", "description": "Vĩ độ (latitude)"},
                "longitude": {"type": "number", "description": "Kinh độ (longitude)"},
            },
        ),
    )
    tool_registry.register(
        name="weather.get_forecast",
        description="Lấy dự báo thời tiết nhiều ngày tới tại vị trí nông trại từ dịch vụ khí tượng Open-Meteo API",
        handler=get_weather_forecast,
        input_schema=ToolInputSchema(
            properties={
                "latitude": {"type": "number", "description": "Vĩ độ (latitude)"},
                "longitude": {"type": "number", "description": "Kinh độ (longitude)"},
                "days": {"type": "integer", "description": "Số ngày dự báo (1-5)", "default": 5},
            },
        ),
    )
