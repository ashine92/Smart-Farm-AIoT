"""
OpenWeatherMap Weather Provider (Secondary / Fallback).
Used when Open-Meteo fails or when explicitly configured.
"""

from datetime import date, datetime, timedelta
import logging
import os
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import get_settings
from app.services.weather.base import (
    AbstractWeatherProvider,
    DailyForecastRecord,
    WeatherDatasetResult,
    WeatherObservation,
)
from app.services.weather.open_meteo import convert_wind_10m_to_2m

logger = logging.getLogger(__name__)

_PLACEHOLDER_KEYS = {"", "your_openweathermap_api_key", "your_api_key"}


class OpenWeatherProvider(AbstractWeatherProvider):
    """Secondary provider using OpenWeatherMap API."""

    def __init__(self, timeout: float = 10.0):
        self.timeout = timeout
        settings = get_settings()
        self.api_key = os.getenv("WEATHER_API_KEY", settings.weather_api_key).strip()
        self.base_url = os.getenv("WEATHER_API_URL", settings.weather_api_url).rstrip("/")

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key) and self.api_key not in _PLACEHOLDER_KEYS

    async def get_current_weather(
        self, latitude: float, longitude: float
    ) -> WeatherObservation:
        """Fetch current weather from OpenWeatherMap."""
        if not self.is_configured:
            raise ValueError("OpenWeatherMap API key is not configured.")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/weather",
                params={
                    "lat": latitude,
                    "lon": longitude,
                    "appid": self.api_key,
                    "units": "metric",
                    "lang": "vi",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        w10 = data.get("wind", {}).get("speed", 2.0)
        w2 = convert_wind_10m_to_2m(w10)
        weather_info = data.get("weather", [{}])[0]

        rain_1h = data.get("rain", {}).get("1h", 0.0)

        return WeatherObservation(
            temperature_c=data.get("main", {}).get("temp"),
            humidity_pct=data.get("main", {}).get("humidity"),
            wind_speed_10m_ms=w10,
            wind_speed_2m_ms=w2,
            rain_mm=float(rain_1h) if rain_1h is not None else 0.0,
            pressure_hpa=data.get("main", {}).get("pressure"),
            uv_index=None,
            condition=weather_info.get("main", "Normal"),
            description=weather_info.get("description", ""),
            icon=weather_info.get("icon", "02d"),
            observed_at=datetime.utcnow(),
            source="openweathermap",
            data_quality="VALIDATED",
        )

    async def get_weather_dataset(
        self,
        latitude: float,
        longitude: float,
        past_days: int = 7,
        forecast_days: int = 5,
    ) -> WeatherDatasetResult:
        """Fetch 5-day forecast from OpenWeatherMap."""
        if not self.is_configured:
            raise ValueError("OpenWeatherMap API key is not configured.")

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(
                f"{self.base_url}/forecast",
                params={
                    "lat": latitude,
                    "lon": longitude,
                    "appid": self.api_key,
                    "units": "metric",
                    "lang": "vi",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        # Parse current condition from first block
        first_item = data.get("list", [{}])[0] if data.get("list") else {}
        w10 = first_item.get("wind", {}).get("speed", 2.0)
        w2 = convert_wind_10m_to_2m(w10)
        w_desc = first_item.get("weather", [{}])[0] if first_item.get("weather") else {}

        current_obs = WeatherObservation(
            temperature_c=first_item.get("main", {}).get("temp"),
            humidity_pct=first_item.get("main", {}).get("humidity"),
            wind_speed_10m_ms=w10,
            wind_speed_2m_ms=w2,
            rain_mm=first_item.get("rain", {}).get("3h", 0.0) or 0.0,
            pressure_hpa=first_item.get("main", {}).get("pressure"),
            uv_index=None,
            condition=w_desc.get("main", "Cloudy"),
            description=w_desc.get("description", ""),
            icon=w_desc.get("icon", "03d"),
            observed_at=datetime.utcnow(),
            source="openweathermap",
            data_quality="VALIDATED",
        )

        # Group 3-hour forecasts by date
        by_date: Dict[date, Dict[str, Any]] = {}
        for item in data.get("list", []):
            dt_txt = item.get("dt_txt", "")
            if not dt_txt:
                continue
            d = datetime.strptime(dt_txt, "%Y-%m-%d %H:%M:%S").date()
            if d not in by_date:
                by_date[d] = {
                    "temps": [],
                    "humidities": [],
                    "winds": [],
                    "rain": 0.0,
                    "pops": [],
                }
            main = item.get("main", {})
            by_date[d]["temps"].append(main.get("temp", 28.0))
            by_date[d]["humidities"].append(main.get("humidity", 70.0))
            by_date[d]["winds"].append(item.get("wind", {}).get("speed", 2.0))
            by_date[d]["rain"] += item.get("rain", {}).get("3h", 0.0) or 0.0
            if "pop" in item:
                by_date[d]["pops"].append(item["pop"] * 100.0)

        records: List[DailyForecastRecord] = []
        today = date.today()
        for d, vals in sorted(by_date.items()):
            tmax = max(vals["temps"]) if vals["temps"] else 32.0
            tmin = min(vals["temps"]) if vals["temps"] else 24.0
            rhmean = sum(vals["humidities"]) / len(vals["humidities"]) if vals["humidities"] else 75.0
            w10_val = sum(vals["winds"]) / len(vals["winds"]) if vals["winds"] else 2.0
            w2_val = convert_wind_10m_to_2m(w10_val)
            pop = max(vals["pops"]) if vals["pops"] else 0.0

            rec = DailyForecastRecord(
                date=d,
                tmax_c=float(tmax),
                tmin_c=float(tmin),
                rhmean_pct=float(rhmean),
                wind_speed_10m_ms=float(w10_val),
                wind_speed_2m_ms=float(w2_val),
                rain_mm=float(vals["rain"]),
                pop_pct=float(pop),
                is_forecast=d > today,
                source="openweathermap",
            )
            records.append(rec)

        return WeatherDatasetResult(
            current=current_obs,
            daily_records=records,
            source="openweathermap",
            fetched_at=datetime.utcnow(),
            warnings=["OpenWeatherMap forecast lacks historical past days; only future days provided."],
        )
