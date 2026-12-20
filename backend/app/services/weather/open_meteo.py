"""
Open-Meteo Weather Provider Implementation.
Provides high quality, free meteorological observations and forecast sequences
with direct support for FAO-56 solar radiation, reference ET0, and past days.
"""

from datetime import date, datetime
import logging
import math
from typing import Any, Dict, List, Optional
import httpx

from app.services.weather.base import (
    AbstractWeatherProvider,
    DailyForecastRecord,
    WeatherDatasetResult,
    WeatherObservation,
)

logger = logging.getLogger(__name__)

# WMO Weather code translation
WMO_CODE_MAP = {
    0: ("Trời quang mây", "clear sky", "01d"),
    1: ("Chủ yếu trời quang", "mainly clear", "02d"),
    2: ("Có mây một phần", "partly cloudy", "03d"),
    3: ("Trời u ám nhiều mây", "overcast", "04d"),
    45: ("Có sương mù", "fog", "50d"),
    48: ("Sương mù băng giá", "depositing rime fog", "50d"),
    51: ("Mưa phùn nhẹ", "light drizzle", "09d"),
    53: ("Mưa phùn vừa", "moderate drizzle", "09d"),
    55: ("Mưa phùn dày đặc", "dense drizzle", "09d"),
    61: ("Mưa nhỏ", "slight rain", "10d"),
    63: ("Mưa vừa", "moderate rain", "10d"),
    65: ("Mưa to", "heavy rain", "10d"),
    71: ("Tuyết rơi nhẹ", "slight snow", "13d"),
    73: ("Tuyết rơi vừa", "moderate snow", "13d"),
    75: ("Tuyết rơi dày", "heavy snow", "13d"),
    80: ("Mưa rào nhẹ", "slight rain showers", "09d"),
    81: ("Mưa rào vừa", "moderate rain showers", "09d"),
    82: ("Mưa rào dữ dội", "violent rain showers", "09d"),
    95: ("Có dông sét", "thunderstorm", "11d"),
    96: ("Dông sét kèm mưa đá nhẹ", "thunderstorm with slight hail", "11d"),
    99: ("Dông sét kèm mưa đá mạnh", "thunderstorm with heavy hail", "11d"),
}


def convert_wind_10m_to_2m(wind_10m_ms: float) -> float:
    """Convert wind speed at 10m to 2m height using FAO-56 Eq. 47 logarithmic profile.

    u2 = uz * 4.87 / ln(67.8 * z - 5.42)
    For z = 10m:
    factor = 4.87 / ln(672.58) = 4.87 / 6.51114 = 0.74795 ~ 0.748
    """
    if wind_10m_ms is None or math.isnan(wind_10m_ms):
        return 2.0
    u2 = wind_10m_ms * (4.87 / math.log(67.8 * 10.0 - 5.42))
    return max(0.5, round(u2, 2))


class OpenMeteoProvider(AbstractWeatherProvider):
    """Primary weather provider using Open-Meteo API."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(self, timeout: float = 3.5):
        self.timeout = timeout

    async def get_current_weather(
        self, latitude: float, longitude: float
    ) -> WeatherObservation:
        """Fetch current weather from Open-Meteo."""
        params = {
            "wind_speed_unit": "ms",
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,precipitation,weather_code",
            "timezone": "Asia/Ho_Chi_Minh",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(self.BASE_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
            from app.citations.provenance import weather_receipt
            weather_receipt('Open-Meteo', self.BASE_URL, params, data)

        curr = data.get("current", {})
        wmo_code = curr.get("weather_code", 0)
        cond_vi, cond_en, icon = WMO_CODE_MAP.get(wmo_code, ("Thời tiết bình thường", "typical weather", "02d"))

        w10 = curr.get("wind_speed_10m")
        w2 = convert_wind_10m_to_2m(w10) if w10 is not None else 2.0

        return WeatherObservation(
            temperature_c=curr.get("temperature_2m"),
            humidity_pct=curr.get("relative_humidity_2m"),
            wind_speed_10m_ms=w10,
            wind_speed_2m_ms=w2,
            rain_mm=curr.get("precipitation", 0.0) or 0.0,
            pressure_hpa=curr.get("surface_pressure"),
            uv_index=None,
            condition=cond_vi,
            description=cond_en,
            icon=icon,
            observed_at=datetime.utcnow(),
            source="open-meteo",
            data_quality="MODELLED_NOT_OBSERVED",
        )

    async def get_weather_dataset(
        self,
        latitude: float,
        longitude: float,
        past_days: int = 7,
        forecast_days: int = 7,
    ) -> WeatherDatasetResult:
        """Fetch historical + forecast sequence from Open-Meteo."""
        params = {
            "wind_speed_unit": "ms",
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,surface_pressure,wind_speed_10m,precipitation,weather_code",
            "daily": (
                "temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean,"
                "relative_humidity_2m_max,relative_humidity_2m_min,wind_speed_10m_mean,"
                "precipitation_sum,precipitation_probability_max,shortwave_radiation_sum,"
                "et0_fao_evapotranspiration,weather_code"
            ),
            "past_days": past_days,
            "forecast_days": forecast_days,
            "timezone": "Asia/Ho_Chi_Minh",
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.get(self.BASE_URL, params=params)
            resp.raise_for_status()
            data = resp.json()
            from app.citations.provenance import weather_receipt
            weather_receipt('Open-Meteo', self.BASE_URL, params, data)

        # Parse current
        curr = data.get("current", {})
        wmo_code = curr.get("weather_code", 0)
        cond_vi, cond_en, icon = WMO_CODE_MAP.get(wmo_code, ("Bình thường", "typical", "02d"))
        w10 = curr.get("wind_speed_10m")
        w2 = convert_wind_10m_to_2m(w10) if w10 is not None else 2.0

        current_obs = WeatherObservation(
            temperature_c=curr.get("temperature_2m"),
            humidity_pct=curr.get("relative_humidity_2m"),
            wind_speed_10m_ms=w10,
            wind_speed_2m_ms=w2,
            rain_mm=curr.get("precipitation", 0.0) or 0.0,
            pressure_hpa=curr.get("surface_pressure"),
            uv_index=None,
            condition=cond_vi,
            description=cond_en,
            icon=icon,
            observed_at=datetime.utcnow(),
            source="open-meteo",
            data_quality="MODELLED_NOT_OBSERVED",
        )

        daily = data.get("daily", {})
        dates_raw = daily.get("time", [])
        tmaxs = daily.get("temperature_2m_max", [])
        tmins = daily.get("temperature_2m_min", [])
        rhmeans = daily.get("relative_humidity_2m_mean", [])
        rhmaxs = daily.get("relative_humidity_2m_max", [])
        rhmins = daily.get("relative_humidity_2m_min", [])
        winds_10m = daily.get("wind_speed_10m_mean", [])
        rains = daily.get("precipitation_sum", [])
        pops = daily.get("precipitation_probability_max", [])
        srads = daily.get("shortwave_radiation_sum", [])
        et0_refs = daily.get("et0_fao_evapotranspiration", [])

        from zoneinfo import ZoneInfo
        today = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
        records: List[DailyForecastRecord] = []

        for i, dt_str in enumerate(dates_raw):
            try:
                rec_date = datetime.strptime(dt_str, "%Y-%m-%d").date()
            except Exception:
                continue

            if any(i >= len(v) or v[i] is None for v in (tmaxs,tmins,winds_10m,rains)):
                raise ValueError('WEATHER_DATA_INCOMPLETE:'+dt_str)
            tmax = tmaxs[i]
            tmin = tmins[i]
            rhmean = rhmeans[i] if i < len(rhmeans) else None
            rhmax = rhmaxs[i] if i < len(rhmaxs) else None
            rhmin = rhmins[i] if i < len(rhmins) else None
            w10_val = winds_10m[i] if i < len(winds_10m) else 2.5
            w2_val = convert_wind_10m_to_2m(w10_val)
            rain_val = rains[i] if i < len(rains) and rains[i] is not None else 0.0
            if not all(math.isfinite(float(v)) for v in (tmax,tmin,w10_val,rain_val)) or tmax<tmin or w10_val<0 or rain_val<0:
                raise ValueError('WEATHER_DATA_INVALID:'+dt_str)
            pop_val = pops[i] if i < len(pops) and pops[i] is not None else 0.0
            srad_val = srads[i] if i < len(srads) else None
            et0_val = et0_refs[i] if i < len(et0_refs) else None

            rec = DailyForecastRecord(
                date=rec_date,
                tmax_c=float(tmax),
                tmin_c=float(tmin),
                rhmean_pct=float(rhmean) if rhmean is not None else None,
                rhmax_pct=float(rhmax) if rhmax is not None else None,
                rhmin_pct=float(rhmin) if rhmin is not None else None,
                wind_speed_10m_ms=float(w10_val) if w10_val is not None else None,
                wind_speed_2m_ms=float(w2_val),
                solar_radiation_mj_m2=float(srad_val) if srad_val is not None else None,
                rain_mm=float(rain_val),
                pop_pct=float(pop_val),
                et0_fao_reference_mm=float(et0_val) if et0_val is not None else None,
                is_forecast=rec_date >= today,
                source="open-meteo",
            )
            records.append(rec)

        return WeatherDatasetResult(
            current=current_obs,
            daily_records=records,
            source="open-meteo",
            fetched_at=datetime.utcnow(),
            warnings=[],
            data_version='open-meteo-ms-mean-v2',
            request_provenance={'endpoint':self.BASE_URL,'method':'GET','parameters':params,
                'response_current_time':curr.get('time'),
                'response_units':data.get('daily_units',{}),'data_kind':'forecast model with past_days, not station observations',
                'wind_normalization':'daily mean at 10m, m/s -> FAO56 Eq47 at 2m; floor 0.5 m/s',
                'fetched_at':datetime.utcnow().isoformat()+'Z'},
        )
