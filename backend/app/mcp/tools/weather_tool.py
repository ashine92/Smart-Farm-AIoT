"""
Weather Tool - OpenWeatherMap API integration through MCP.
"""

import logging
import os
from typing import Any, Dict, Optional

import httpx

from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema

logger = logging.getLogger(__name__)


async def get_current_weather(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
) -> MCPToolResult:
    """Get current weather conditions from OpenWeatherMap."""
    api_key = os.getenv("WEATHER_API_KEY", "")
    lat = latitude or float(os.getenv("WEATHER_LATITUDE", "10.8231"))
    lon = longitude or float(os.getenv("WEATHER_LONGITUDE", "106.6297"))
    base_url = os.getenv("WEATHER_API_URL", "https://api.openweathermap.org/data/2.5")

    if not api_key or api_key == "your_openweathermap_api_key":
        # Return sample data when API key not configured
        return MCPToolResult.json_result({
            "temperature": 28.5,
            "humidity": 75,
            "wind_speed": 5.2,
            "rainfall": 0,
            "condition": "Có mây",
            "description": "mây rải rác",
            "icon": "03d",
            "source": "dữ liệu_mẫu",
        })

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{base_url}/weather",
                params={
                    "lat": lat,
                    "lon": lon,
                    "appid": api_key,
                    "units": "metric",
                },
            )
            response.raise_for_status()
            data = response.json()

        result = {
            "temperature": data["main"]["temp"],
            "humidity": data["main"]["humidity"],
            "wind_speed": data["wind"]["speed"],
            "rainfall": data.get("rain", {}).get("1h", 0),
            "condition": data["weather"][0]["main"],
            "description": data["weather"][0]["description"],
            "icon": data["weather"][0]["icon"],
        }
        return MCPToolResult.json_result(result)
    except Exception as e:
        logger.error(f"Weather API error: {e}")
        return MCPToolResult.error(f"Weather API failed: {str(e)}")


async def get_weather_forecast(
    latitude: Optional[float] = None,
    longitude: Optional[float] = None,
    days: int = 5,
) -> MCPToolResult:
    """Get weather forecast from OpenWeatherMap."""
    api_key = os.getenv("WEATHER_API_KEY", "")
    lat = latitude or float(os.getenv("WEATHER_LATITUDE", "10.8231"))
    lon = longitude or float(os.getenv("WEATHER_LONGITUDE", "106.6297"))
    base_url = os.getenv("WEATHER_API_URL", "https://api.openweathermap.org/data/2.5")

    if not api_key or api_key == "your_openweathermap_api_key":
        return MCPToolResult.json_result({
            "forecast": [
                {"day": i + 1, "temp_min": 24, "temp_max": 32, "humidity": 70, "rain_prob": 30, "condition": "Có mây"}
                for i in range(days)
            ],
            "source": "dữ liệu_mẫu",
        })

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                f"{base_url}/forecast",
                params={
                    "lat": lat,
                    "lon": lon,
                    "appid": api_key,
                    "units": "metric",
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
                "rain_probability": item.get("pop", 0) * 100,
            })

        return MCPToolResult.json_result({"forecast": forecasts})
    except Exception as e:
        logger.error(f"Weather forecast error: {e}")
        return MCPToolResult.error(f"Forecast failed: {str(e)}")


def register_weather_tools() -> None:
    """Register weather tools."""
    tool_registry.register(
        name="weather.get_current",
        description="Get current weather conditions for the farm location",
        handler=get_current_weather,
        input_schema=ToolInputSchema(
            properties={
                "latitude": {"type": "number", "description": "Latitude"},
                "longitude": {"type": "number", "description": "Longitude"},
            },
        ),
    )
    tool_registry.register(
        name="weather.get_forecast",
        description="Get weather forecast for the next days",
        handler=get_weather_forecast,
        input_schema=ToolInputSchema(
            properties={
                "latitude": {"type": "number", "description": "Latitude"},
                "longitude": {"type": "number", "description": "Longitude"},
                "days": {"type": "integer", "description": "Forecast days", "default": 5},
            },
        ),
    )
