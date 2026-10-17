"""
Standardized Weather Tool.
Distinguishes measured data, forecast data, and estimated variables.
Provides structured contract for agronomic analysis.
"""

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional

from app.mcp.core.tool_registry import tool_registry
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus

logger = logging.getLogger(__name__)


class WeatherTool:
    """Standardized tool for weather observations and forecasts."""

    @staticmethod
    async def get_current_weather() -> StandardizedToolResult:
        """Fetch current weather with explicit source and data quality tags."""
        try:
            raw_res = await tool_registry.execute("weather.get_current", {})
            if raw_res.isError:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.UNAVAILABLE,
                    error_message=f"Dịch vụ thời tiết không phản hồi: {raw_res.content[0]['text']}",
                    source="openweathermap_api",
                )

            text = raw_res.content[0]["text"] if raw_res.content else "{}"
            data = json.loads(text) if isinstance(text, str) else text

            if not data or not isinstance(data, dict):
                return StandardizedToolResult.error_result(
                    status=ToolStatus.MISSING_DATA,
                    error_message="Dữ liệu thời tiết rỗng hoặc không đúng định dạng.",
                    source="openweathermap_api",
                )

            temp = data.get("temperature")
            humidity = data.get("humidity")
            if temp is None or humidity is None:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.MISSING_DATA,
                    error_message="Dữ liệu thời tiết thiếu trường bắt buộc (nhiệt độ hoặc độ ẩm).",
                    source="openweathermap_api",
                )

            # AUDIT-020: Unit conversion check for wind speed
            raw_wind = data.get("wind_speed")
            wind_unit = str(data.get("wind_unit", "")).lower()
            if raw_wind is not None:
                try:
                    w = float(raw_wind)
                    if wind_unit in ("km/h", "kmh"):
                        wind_speed_2m_ms = round(w / 3.6, 2)
                        wind_speed_kmh = round(w, 2)
                    else:
                        # OpenWeatherMap standard metric unit is m/s
                        wind_speed_2m_ms = round(w, 2)
                        wind_speed_kmh = round(w * 3.6, 2)
                except (ValueError, TypeError):
                    wind_speed_2m_ms = 2.0
                    wind_speed_kmh = 7.2
            else:
                wind_speed_2m_ms = 2.0
                wind_speed_kmh = 7.2

            source = data.get("source", "openweathermap")
            quality = DataQuality.VALIDATED if source == "openweathermap" else DataQuality.ESTIMATED

            return StandardizedToolResult.success(
                data={
                    "temperature_c": temp,
                    "humidity_pct": humidity,
                    "rainfall_mm": data.get("rainfall", 0.0),
                    "wind_speed_kmh": wind_speed_kmh,
                    "wind_speed_2m_ms": wind_speed_2m_ms,
                    "condition": data.get("condition") or data.get("description"),
                    "pressure_hpa": data.get("pressure", 1013.25),
                    "data_mode": "MEASURED" if source == "openweathermap" else "SIMULATED",
                },
                source=f"weather_service_{source}",
                quality=quality,
                notes="Dữ liệu mẫu mô phỏng phục vụ phát triển khi chưa cấp API key OpenWeatherMap." if source == "dữ liệu_mẫu" else None,
            )
        except Exception as e:
            logger.error(f"Weather query failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi truy vấn thời tiết: {str(e)}",
                source="openweathermap_api",
            )

    @staticmethod
    async def get_forecast(days: int = 5) -> StandardizedToolResult:
        """Fetch multi-day weather forecast."""
        try:
            raw_res = await tool_registry.execute("weather.get_forecast", {"days": days})
            if raw_res.isError:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.UNAVAILABLE,
                    error_message=f"Không thể lấy dữ liệu dự báo thời tiết: {raw_res.content[0]['text']}",
                    source="openweathermap_forecast",
                )

            text = raw_res.content[0]["text"] if raw_res.content else "{}"
            data = json.loads(text) if isinstance(text, str) else text

            forecasts = data.get("forecast", [])
            # AUDIT-008: Aggregate actual precipitation depth (mm) over 48h window
            total_rain_48h = 0.0
            for f in forecasts[:2]:
                rain_val = f.get("rain_mm") if f.get("rain_mm") is not None else f.get("rain") if f.get("rain") is not None else f.get("precipitation_mm")
                if rain_val is not None:
                    try:
                        total_rain_48h += float(rain_val)
                    except (ValueError, TypeError):
                        pass

            source = data.get("source", "openweathermap")
            quality = DataQuality.VALIDATED if source == "openweathermap" else DataQuality.ESTIMATED

            return StandardizedToolResult.success(
                data={
                    "days_requested": days,
                    "forecast_days": forecasts,
                    "forecast_rain_48h_mm": total_rain_48h,
                    "data_mode": "FORECAST",
                },
                source=f"weather_forecast_{source}",
                quality=quality,
            )
        except Exception as e:
            logger.error(f"Weather forecast failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi dự báo thời tiết: {str(e)}",
                source="openweathermap_forecast",
            )
