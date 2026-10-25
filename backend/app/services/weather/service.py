"""
Unified Weather Service with Provider Fallback and Database Caching.
"""

from datetime import date, datetime, timedelta
import logging
from typing import Any, Dict, Optional
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_session_context
from app.models.farm import Farm
from app.models.weather_cache import WeatherCache
from app.services.weather.base import (
    AbstractWeatherProvider,
    WeatherDatasetResult,
    WeatherObservation,
)
from app.services.weather.open_meteo import OpenMeteoProvider
from app.services.weather.open_weather import OpenWeatherProvider

logger = logging.getLogger(__name__)


class WeatherService:
    """Manages weather observations, provider fallback, and caching."""

    CACHE_TTL_MINUTES = 15

    def __init__(
        self,
        primary_provider: Optional[AbstractWeatherProvider] = None,
        secondary_provider: Optional[AbstractWeatherProvider] = None,
    ):
        self.primary_provider = primary_provider or OpenMeteoProvider()
        self.secondary_provider = secondary_provider or OpenWeatherProvider()

    async def get_current_for_farm(
        self,
        farm_id: UUID,
        db: Optional[AsyncSession] = None,
        force_refresh: bool = False,
    ) -> WeatherObservation:
        """Fetch current weather for a farm using cached data or fallback providers."""
        async def _query(s: AsyncSession) -> tuple[Optional[float], Optional[float], Optional[WeatherCache]]:
            # Load farm location
            farm = await s.get(Farm, farm_id)
            if not farm:
                raise ValueError(f"Farm {farm_id} not found")
            if farm.latitude is None or farm.longitude is None:
                raise ValueError(f"Farm {farm_id} does not have coordinates configured.")

            # Check cache
            cached_entry = None
            if not force_refresh:
                stmt = (
                    select(WeatherCache)
                    .where(WeatherCache.farm_id == farm_id)
                    .where(WeatherCache.forecast_date == date.today())
                    .order_by(WeatherCache.fetched_at.desc())
                    .limit(1)
                )
                res = await s.execute(stmt)
                cached = res.scalars().first()
                if cached and cached.fetched_at:
                    now = datetime.now(cached.fetched_at.tzinfo)
                    if (now - cached.fetched_at).total_seconds() < self.CACHE_TTL_MINUTES * 60:
                        cached_entry = cached

            return farm.latitude, farm.longitude, cached_entry

        if db:
            lat, lon, cached = await _query(db)
        else:
            async with get_session_context() as s:
                lat, lon, cached = await _query(s)

        if cached and "current" in cached.data and cached.data["current"]:
            c_dict = cached.data["current"]
            return WeatherObservation(
                temperature_c=c_dict.get("temperature_c"),
                humidity_pct=c_dict.get("humidity_pct"),
                wind_speed_10m_ms=c_dict.get("wind_speed_10m_ms"),
                wind_speed_2m_ms=c_dict.get("wind_speed_2m_ms"),
                solar_radiation_mj_m2=c_dict.get("solar_radiation_mj_m2"),
                rain_mm=c_dict.get("rain_mm", 0.0),
                pressure_hpa=c_dict.get("pressure_hpa"),
                uv_index=c_dict.get("uv_index"),
                condition=c_dict.get("condition", "Normal"),
                description=c_dict.get("description", ""),
                icon=c_dict.get("icon", "01d"),
                observed_at=datetime.fromisoformat(c_dict["observed_at"]) if c_dict.get("observed_at") else datetime.utcnow(),
                source=cached.source,
                data_quality="CACHED",
            )

        # Cache miss or expired: fetch fresh dataset
        dataset = await self.fetch_dataset(lat, lon)

        # Store in cache
        await self._cache_dataset(farm_id, dataset, db)

        if dataset.current:
            return dataset.current
        raise ValueError("Weather provider returned no current observation.")

    async def fetch_dataset(
        self,
        latitude: float,
        longitude: float,
        past_days: int = 7,
        forecast_days: int = 7,
    ) -> WeatherDatasetResult:
        """Fetch dataset with automatic fallback."""
        # 1. Try Primary (Open-Meteo)
        try:
            logger.info("Fetching weather dataset from Open-Meteo for (%.4f, %.4f)", latitude, longitude)
            return await self.primary_provider.get_weather_dataset(
                latitude, longitude, past_days=past_days, forecast_days=forecast_days
            )
        except Exception as e:
            logger.warning("Primary weather provider (Open-Meteo) failed: %s; trying secondary.", e)

        # 2. Try Secondary (OpenWeatherMap)
        try:
            logger.info("Fetching weather dataset from OpenWeatherMap fallback for (%.4f, %.4f)", latitude, longitude)
            res = await self.secondary_provider.get_weather_dataset(
                latitude, longitude, past_days=past_days, forecast_days=min(5, forecast_days)
            )
            res.warnings.append("Fallback to OpenWeatherMap: Historical past days are estimated or unavailable.")
            return res
        except Exception as e2:
            logger.warning("Secondary weather provider failed: %s", e2)

        # 3. Graceful offline fallback: FAO-56 Climatological Baseline
        logger.warning("All online weather providers failed; activating FAO-56 Climatological Baseline fallback.")
        return self._generate_offline_dataset(latitude, longitude, past_days, forecast_days)

    def _generate_offline_dataset(
        self,
        latitude: float,
        longitude: float,
        past_days: int = 7,
        forecast_days: int = 7,
    ) -> WeatherDatasetResult:
        """Generate a scientifically valid FAO-56 baseline dataset when all online APIs are unreachable."""
        from datetime import date, datetime, timedelta
        from app.services.irrigation.fao56_service import (
            compute_extraterrestrial_radiation_ra,
            estimate_solar_radiation_hargreaves,
            FAO56IrrigationService,
        )
        from app.services.weather.base import DailyForecastRecord, WeatherDatasetResult, WeatherObservation

        today = date.today()
        daily_records: list[DailyForecastRecord] = []
        fao_svc = FAO56IrrigationService()

        # Typical tropical / sub-tropical climatological values (Southern Vietnam)
        tmax = 32.0
        tmin = 23.5
        tmean = (tmax + tmin) / 2.0
        rh_mean = 76.0
        wind_10m = 2.4
        wind_2m = 1.8

        start_day = -past_days
        end_day = forecast_days

        for offset in range(start_day, end_day):
            target_date = today + timedelta(days=offset)
            doy = target_date.timetuple().tm_yday
            rs = estimate_solar_radiation_hargreaves(latitude, doy, tmax, tmin)
            et0 = fao_svc._fallback_et0(
                lat_deg=latitude,
                doy=doy,
                tmax=tmax,
                tmin=tmin,
                srad=rs,
                wind=wind_2m,
                elevation_m=10.0,
                rhmean=rh_mean,
            )
            daily_records.append(
                DailyForecastRecord(
                    date=target_date,
                    tmax_c=tmax,
                    tmin_c=tmin,
                    rhmean_pct=rh_mean,
                    rhmax_pct=92.0,
                    rhmin_pct=60.0,
                    wind_speed_10m_ms=wind_10m,
                    wind_speed_2m_ms=wind_2m,
                    solar_radiation_mj_m2=round(rs, 2),
                    rain_mm=0.0,
                    pop_pct=20.0,
                    et0_fao_reference_mm=round(et0, 2),
                    is_forecast=(offset >= 0),
                    source="offline-climatology",
                )
            )

        current_obs = WeatherObservation(
            temperature_c=29.0,
            humidity_pct=rh_mean,
            wind_speed_10m_ms=wind_10m,
            wind_speed_2m_ms=wind_2m,
            solar_radiation_mj_m2=round(estimate_solar_radiation_hargreaves(latitude, today.timetuple().tm_yday, tmax, tmin), 2),
            rain_mm=0.0,
            pressure_hpa=1010.0,
            uv_index=6.0,
            condition="Nắng nhẹ (Ngoại tuyến)",
            description="offline baseline",
            icon="02d",
            observed_at=datetime.utcnow(),
            source="offline-climatology",
            data_quality="OFFLINE_ESTIMATE",
        )

        return WeatherDatasetResult(
            current=current_obs,
            daily_records=daily_records,
            source="offline-climatology",
            fetched_at=datetime.utcnow(),
            warnings=[
                "Cảnh báo: Không thể kết nối dịch vụ thời tiết trực tuyến. "
                "Hệ thống đang sử dụng dữ liệu khí hậu tham chiếu FAO-56 (Hargreaves Radiation Baseline) để duy trì hỗ trợ ra quyết định liên tục."
            ],
        )

    async def _cache_dataset(
        self,
        farm_id: UUID,
        dataset: WeatherDatasetResult,
        db: Optional[AsyncSession] = None,
    ) -> None:
        """Save dataset to weather_cache table."""
        async def _save(s: AsyncSession):
            cache_entry = WeatherCache(
                farm_id=farm_id,
                forecast_date=date.today(),
                source=dataset.source,
                data=dataset.to_dict(),
            )
            s.add(cache_entry)
            await s.commit()

        try:
            if db:
                await _save(db)
            else:
                async with get_session_context() as s:
                    await _save(s)
        except Exception as e:
            logger.warning("Failed to cache weather data: %s", e)

    async def invalidate_cache(self, farm_id: UUID, db: Optional[AsyncSession] = None) -> None:
        """Delete all cached weather records for a farm upon location update."""
        async def _del(s: AsyncSession):
            stmt = delete(WeatherCache).where(WeatherCache.farm_id == farm_id)
            await s.execute(stmt)
            await s.commit()

        if db:
            await _del(db)
        else:
            async with get_session_context() as s:
                await _del(s)


_default_weather_service: Optional[WeatherService] = None


def get_weather_service() -> WeatherService:
    global _default_weather_service
    if _default_weather_service is None:
        _default_weather_service = WeatherService()
    return _default_weather_service
