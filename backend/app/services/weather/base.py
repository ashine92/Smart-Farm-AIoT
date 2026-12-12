"""
Weather Provider Base Abstraction and Standardized Schemas.
Follows FAO-56 meteorological observation guidelines.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional


@dataclass
class WeatherObservation:
    """Standardized real-time weather observation."""
    temperature_c: Optional[float]
    humidity_pct: Optional[float]
    wind_speed_10m_ms: Optional[float]
    wind_speed_2m_ms: Optional[float]
    solar_radiation_mj_m2: Optional[float] = None
    rain_mm: float = 0.0
    pressure_hpa: Optional[float] = None
    uv_index: Optional[float] = None
    condition: str = "Unknown"
    description: str = ""
    icon: str = "01d"
    observed_at: datetime = field(default_factory=datetime.utcnow)
    source: str = "unknown"
    data_quality: str = "VALIDATED"  # VALIDATED, ESTIMATED, STALE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "temperature_c": round(self.temperature_c, 1) if self.temperature_c is not None else None,
            "humidity_pct": round(self.humidity_pct, 1) if self.humidity_pct is not None else None,
            "wind_speed_10m_ms": round(self.wind_speed_10m_ms, 2) if self.wind_speed_10m_ms is not None else None,
            "wind_speed_2m_ms": round(self.wind_speed_2m_ms, 2) if self.wind_speed_2m_ms is not None else None,
            "solar_radiation_mj_m2": round(self.solar_radiation_mj_m2, 2) if self.solar_radiation_mj_m2 is not None else None,
            "rain_mm": round(self.rain_mm, 2),
            "pressure_hpa": round(self.pressure_hpa, 1) if self.pressure_hpa is not None else None,
            "uv_index": round(self.uv_index, 1) if self.uv_index is not None else None,
            "condition": self.condition,
            "description": self.description,
            "icon": self.icon,
            "observed_at": self.observed_at.isoformat() if self.observed_at else None,
            "source": self.source,
            "data_quality": self.data_quality,
        }


@dataclass
class DailyForecastRecord:
    """Standardized daily meteorological record for FAO-56 inputs."""
    date: date
    tmax_c: float
    tmin_c: float
    rhmean_pct: Optional[float] = None
    rhmax_pct: Optional[float] = None
    rhmin_pct: Optional[float] = None
    wind_speed_10m_ms: Optional[float] = 2.0
    wind_speed_2m_ms: float = 2.0
    solar_radiation_mj_m2: Optional[float] = None
    rain_mm: float = 0.0
    pop_pct: float = 0.0
    et0_fao_reference_mm: Optional[float] = None
    is_forecast: bool = False
    source: str = "unknown"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "date": str(self.date),
            "tmax_c": round(self.tmax_c, 1),
            "tmin_c": round(self.tmin_c, 1),
            "rhmean_pct": round(self.rhmean_pct, 1) if self.rhmean_pct is not None else None,
            "rhmax_pct": round(self.rhmax_pct, 1) if self.rhmax_pct is not None else None,
            "rhmin_pct": round(self.rhmin_pct, 1) if self.rhmin_pct is not None else None,
            "wind_speed_10m_ms": round(self.wind_speed_10m_ms, 2) if self.wind_speed_10m_ms is not None else None,
            "wind_speed_2m_ms": round(self.wind_speed_2m_ms, 2),
            "solar_radiation_mj_m2": round(self.solar_radiation_mj_m2, 2) if self.solar_radiation_mj_m2 is not None else None,
            "rain_mm": round(self.rain_mm, 2),
            "pop_pct": round(self.pop_pct, 1),
            "et0_fao_reference_mm": round(self.et0_fao_reference_mm, 2) if self.et0_fao_reference_mm is not None else None,
            "is_forecast": self.is_forecast,
            "source": self.source,
        }


@dataclass
class WeatherDatasetResult:
    """Full weather package with current conditions and historical/forecast sequence."""
    current: Optional[WeatherObservation]
    daily_records: List[DailyForecastRecord]
    source: str
    fetched_at: datetime = field(default_factory=datetime.utcnow)
    warnings: List[str] = field(default_factory=list)
    data_version: Optional[str] = None
    request_provenance: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "current": self.current.to_dict() if self.current else None,
            "daily_records": [r.to_dict() for r in self.daily_records],
            "source": self.source,
            "fetched_at": self.fetched_at.isoformat(),
            "warnings": self.warnings,
            "data_version":self.data_version,
            "request_provenance":self.request_provenance,
        }


class AbstractWeatherProvider(ABC):
    """Abstract interface for weather providers."""

    @abstractmethod
    async def get_current_weather(
        self, latitude: float, longitude: float
    ) -> WeatherObservation:
        """Fetch current weather observation."""
        pass

    @abstractmethod
    async def get_weather_dataset(
        self,
        latitude: float,
        longitude: float,
        past_days: int = 7,
        forecast_days: int = 7,
    ) -> WeatherDatasetResult:
        """Fetch multi-day weather dataset for FAO-56 water balance calculations."""
        pass
