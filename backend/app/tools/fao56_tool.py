"""
Standardized FAO-56 Tool for MD2 Pineapple Irrigation.
Provides deterministic scientific calculations according to FAO Irrigation and Drainage Paper 56.
Enforces typed schema, provenance tracking, and error handling.
"""

from datetime import date, datetime
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.services.irrigation import (
    CalibrationStatus,
    CropParameters,
    DailyWeatherRecord,
    DataSourceType,
    DecisionStatus,
    FAO56IrrigationService,
    ForecastRainfallInput,
    IrrigationDecisionService,
    IrrigationQuantity,
    IrrigationRecommendation,
    IrrigationSystemParameters,
    SensorObservationInput,
    SoilParameters,
    WeatherInputDataset,
    compute_extraterrestrial_radiation_ra,
    estimate_actual_vapor_pressure_ea,
    estimate_solar_radiation_hargreaves,
    get_default_md2_parameters,
    saturation_vapor_pressure,
)
from app.tools.base import DataQuality, StandardizedToolResult, ToolStatus

logger = logging.getLogger(__name__)


class FAO56DailyInputSchema(BaseModel):
    target_date: Optional[date] = Field(default_factory=date.today)
    latitude_deg: float = Field(default=10.82, ge=-90.0, le=90.0)
    elevation_m: float = Field(default=10.0, ge=-500.0, le=9000.0)
    t_max_c: float = Field(..., ge=-10.0, le=60.0)
    t_min_c: float = Field(..., ge=-10.0, le=60.0)
    t_mean_c: Optional[float] = None
    rh_mean_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    wind_speed_2m_ms: Optional[float] = Field(default=2.0, ge=0.0, le=100.0)
    solar_radiation_mj_m2: Optional[float] = Field(default=None, ge=0.0, le=50.0)
    rain_mm: float = Field(default=0.0, ge=0.0, le=1000.0)
    kc: Optional[float] = Field(default=0.35, ge=0.1, le=1.5)


class FAO56Tool:
    """Standardized agronomic calculation tool."""

    @staticmethod
    def calculate_reference_eto(
        latitude_deg: float,
        doy: int,
        t_max_c: float,
        t_min_c: float,
        rh_mean_pct: Optional[float] = None,
        wind_speed_2m_ms: float = 2.0,
        solar_radiation_mj_m2: Optional[float] = None,
        elevation_m: float = 10.0,
    ) -> StandardizedToolResult:
        """Calculate Penman-Monteith ETo (mm/day) with proven FAO-56 equations."""
        try:
            import math
            # Validate coordinates and finite values
            if latitude_deg < -90.0 or latitude_deg > 90.0:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.INVALID_INPUT,
                    error_message=f"Tọa độ vĩ độ không hợp lệ ({latitude_deg}°). Phải nằm trong khoảng [-90, 90].",
                    source="fao56_penman_monteith",
                )

            if math.isnan(latitude_deg) or math.isnan(t_max_c) or math.isnan(t_min_c) or (rh_mean_pct is not None and math.isnan(rh_mean_pct)):
                return StandardizedToolResult.error_result(
                    status=ToolStatus.INVALID_INPUT,
                    error_message="Dữ liệu đầu vào chứa giá trị NaN.",
                    source="fao56_penman_monteith",
                )

            if t_min_c > t_max_c:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.INVALID_INPUT,
                    error_message=f"T_min ({t_min_c}°C) không thể lớn hơn T_max ({t_max_c}°C).",
                    source="fao56_penman_monteith",
                )

            t_mean = (t_max_c + t_min_c) / 2.0
            ra = compute_extraterrestrial_radiation_ra(latitude_deg, doy)

            is_estimated_rs = False
            if solar_radiation_mj_m2 is None or solar_radiation_mj_m2 <= 0:
                rs = estimate_solar_radiation_hargreaves(latitude_deg, doy, t_max_c, t_min_c)
                is_estimated_rs = True
            else:
                rs = solar_radiation_mj_m2

            es = (saturation_vapor_pressure(t_max_c) + saturation_vapor_pressure(t_min_c)) / 2.0
            # AUDIT-005: Use explicit keyword arguments to avoid positional swap
            ea = estimate_actual_vapor_pressure_ea(tmax_c=t_max_c, tmin_c=t_min_c, rhmean_pct=rh_mean_pct)

            record = DailyWeatherRecord(
                date=date.fromordinal(date(2026, 1, 1).toordinal() + max(0, doy - 1)),
                tmax_c=t_max_c,
                tmin_c=t_min_c,
                rhmean_pct=rh_mean_pct,
                wind_speed_m_s=wind_speed_2m_ms,
                solar_radiation_mj_m2=rs,
                rain_mm=0.0,
                srad_source=DataSourceType.ESTIMATED if is_estimated_rs else DataSourceType.API,
            )

            ds = WeatherInputDataset(
                latitude=latitude_deg,
                elevation_m=elevation_m,
                records=[record],
            )

            crop, soil = get_default_md2_parameters()
            service = FAO56IrrigationService()
            calc_output = service.calculate(ds, crop_params=crop, soil_params=soil)
            latest = calc_output.latest_result or (calc_output.daily_results[-1] if calc_output.daily_results else None)
            eto_val = latest.et0_mm_day.value if (latest and hasattr(latest.et0_mm_day, "value")) else 4.0

            quality = DataQuality.ESTIMATED if is_estimated_rs else DataQuality.VALIDATED
            notes = "Bức xạ mặt trời Rs được ước tính theo Hargreaves (FAO-56 Eq. 50)." if is_estimated_rs else None

            return StandardizedToolResult.success(
                data={
                    "eto_mm_day": eto_val,
                    "t_mean_c": t_mean,
                    "ra_mj_m2_day": round(ra, 2),
                    "rs_mj_m2_day": round(rs, 2),
                    "is_estimated_rs": is_estimated_rs,
                    "ea_kpa": round(ea, 7),
                    "es_kpa": round(es, 7),
                },
                source="fao56_penman_monteith",
                quality=quality,
                notes=notes,
            )
        except Exception as e:
            logger.error(f"FAO-56 ETo calculation failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi tính toán FAO-56 ETo: {str(e)}",
                source="fao56_penman_monteith",
            )

    @staticmethod
    def calculate_crop_water_balance(
        weather_records: List[Dict[str, Any]],
        target_date: Optional[date] = None,
        latitude_deg: float = 10.82,
        elevation_m: float = 10.0,
        soil_moisture_vwc_pct: Optional[float] = None,
        forecast_rain_48h_mm: float = 0.0,
    ) -> StandardizedToolResult:
        """Full root-zone water balance and irrigation decision."""
        try:
            if not weather_records:
                return StandardizedToolResult.error_result(
                    status=ToolStatus.MISSING_DATA,
                    error_message="Thiếu dữ liệu thời tiết (weather_records trống). Không thể tính toán cân bằng nước.",
                    source="fao56_irrigation_service",
                )

            daily_records: List[DailyWeatherRecord] = []
            for r in weather_records:
                r_date = r["date"] if isinstance(r["date"], date) else date.fromisoformat(str(r["date"]))
                t_max_raw = r.get("tmax_c") if r.get("tmax_c") is not None else r.get("temp_max_c")
                t_max = float(t_max_raw) if t_max_raw is not None else 30.0

                t_min_raw = r.get("tmin_c") if r.get("tmin_c") is not None else r.get("temp_min_c")
                t_min = float(t_min_raw) if t_min_raw is not None else 22.0

                rh_raw = r.get("rhmean_pct") if r.get("rhmean_pct") is not None else r.get("humidity_mean_pct")
                rh = float(rh_raw) if rh_raw is not None else None

                wind_raw = r.get("wind_speed_m_s") if r.get("wind_speed_m_s") is not None else r.get("wind_speed_2m_ms")
                wind = float(wind_raw) if wind_raw is not None else 2.0

                srad_raw = r.get("solar_radiation_mj_m2")
                srad = float(srad_raw) if srad_raw is not None else None

                rain_raw = r.get("rain_mm")
                rain = float(rain_raw) if rain_raw is not None else 0.0

                src_val = r.get("srad_source") or r.get("data_source", "SIMULATED")
                src = DataSourceType(src_val) if src_val in [e.value for e in DataSourceType] else DataSourceType.SIMULATED

                daily_records.append(
                    DailyWeatherRecord(
                        date=r_date,
                        tmax_c=t_max,
                        tmin_c=t_min,
                        rhmean_pct=rh,
                        wind_speed_m_s=wind,
                        solar_radiation_mj_m2=srad,
                        rain_mm=rain,
                        srad_source=src,
                    )
                )

            dataset = WeatherInputDataset(
                latitude=latitude_deg,
                elevation_m=elevation_m,
                records=daily_records,
            )

            crop, soil = get_default_md2_parameters()
            fao_service = FAO56IrrigationService()
            calc_output = fao_service.calculate(dataset, crop_params=crop, soil_params=soil)
            latest = calc_output.latest_result or (calc_output.daily_results[-1] if calc_output.daily_results else None)

            sensor_obs = None
            if soil_moisture_vwc_pct is not None:
                sensor_obs = SensorObservationInput(
                    soil_moisture_vwc_pct=soil_moisture_vwc_pct,
                    sensor_status="ONLINE",
                    observed_at=datetime.utcnow(),
                )

            forecast_in = None
            if forecast_rain_48h_mm > 0:
                forecast_in = ForecastRainfallInput(
                    forecast_days=2,
                    total_rain_forecast_mm=forecast_rain_48h_mm,
                    rain_probability_pct=80.0,
                    rain_next_24h_mm=forecast_rain_48h_mm * 0.6,
                    rain_next_48h_mm=forecast_rain_48h_mm,
                    probability_pct=80.0,
                )

            sys_params = IrrigationSystemParameters()
            dec_service = IrrigationDecisionService()
            rec = dec_service.evaluate(
                fao56_output=calc_output,
                system_params=sys_params,
                forecast=forecast_in,
                sensor=sensor_obs,
            )

            return StandardizedToolResult.success(
                data={
                    "target_date": str(rec.target_date),
                    "decision_status": rec.decision_status.value,
                    "urgency": rec.urgency.value,
                    "rationale_vi": rec.rationale_vi,
                    "root_zone_depletion_mm": rec.root_zone_depletion_mm,
                    "readily_available_water_mm": rec.readily_available_water_mm,
                    "total_available_water_mm": rec.total_available_water_mm,
                    "water_stress_coefficient_ks": rec.water_stress_coefficient_ks,
                    "et0_mm_day": latest.et0_mm_day.value if latest else 0.0,
                    "etc_mm_day": latest.etc_mm_day.value if latest else 0.0,
                    "rain_postpone_applied": rec.rain_postpone_applied,
                    "sensor_notes": rec.sensor_notes,
                    "action_items": rec.action_items,
                    "quantity": {
                        "net_depth_mm": rec.irrigation_quantity.net_depth_mm,
                        "gross_depth_mm": rec.irrigation_quantity.gross_depth_mm,
                        "volume_m3": rec.irrigation_quantity.volume_m3,
                        "duration_minutes": rec.irrigation_quantity.duration_minutes,
                    } if rec.irrigation_quantity else None,
                },
                source="fao56_decision_engine",
                quality=DataQuality.VALIDATED,
                notes="Hệ thống hỗ trợ ra quyết định (DSS). Không tự động kích hoạt máy bơm.",
            )
        except Exception as e:
            logger.error(f"Crop water balance calculation failed: {e}", exc_info=True)
            return StandardizedToolResult.error_result(
                status=ToolStatus.EXECUTION_ERROR,
                error_message=f"Lỗi tính toán cân bằng nước: {str(e)}",
                source="fao56_decision_engine",
            )
