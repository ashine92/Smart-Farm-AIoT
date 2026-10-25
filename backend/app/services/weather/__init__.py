"""
Weather Service Module.
"""

from app.services.weather.base import (
    AbstractWeatherProvider,
    DailyForecastRecord,
    WeatherDatasetResult,
    WeatherObservation,
)
from app.services.weather.open_meteo import OpenMeteoProvider, convert_wind_10m_to_2m
from app.services.weather.open_weather import OpenWeatherProvider
from app.services.weather.service import WeatherService, get_weather_service

__all__ = [
    "AbstractWeatherProvider",
    "DailyForecastRecord",
    "OpenMeteoProvider",
    "OpenWeatherProvider",
    "WeatherDatasetResult",
    "WeatherObservation",
    "WeatherService",
    "convert_wind_10m_to_2m",
    "get_weather_service",
]
