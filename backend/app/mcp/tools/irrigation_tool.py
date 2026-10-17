"""
Irrigation Tool - FAO-56 root-zone water balance and irrigation decision support.

This tool executes deterministic FAO-56 calculations using pyfao56 and evaluates
agronomic irrigation recommendations for MD2 pineapple.

Source-of-Truth:
- Scientific calculation: pyfao56 / FAO-56 Penman-Monteith
- Parameters: MD2 Crop & Soil Parameters (FAO-56 literature reference)
- Weather: OpenWeatherMap API / WeatherCache / Simulated fallback
- IoT: Soil moisture telemetry (marked UNIT_UNVERIFIED if uncalibrated)
"""

from datetime import date as dt_date, datetime, timedelta
import logging
import math
import os
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx

from app.core.config import get_settings
from app.core.database import get_session_context
from app.mcp.core.tool_registry import tool_registry
from app.mcp.core.types import MCPToolResult, ToolInputSchema
from app.models.farm import Farm
from app.models.telemetry import Telemetry
from app.services.irrigation import (
    CalibrationStatus,
    CropParameters,
    DailyWeatherRecord,
    DataSourceType,
    DecisionStatus,
    FAO56IrrigationService,
    ForecastRainfallInput,
    IrrigationDecisionService,
    IrrigationSystemParameters,
    SensorObservationInput,
    SoilParameters,
    UrgencyLevel,
    WeatherInputDataset,
    get_default_md2_parameters,
)
from sqlalchemy import select

logger = logging.getLogger(__name__)


async def _get_farm_profile(farm_id_str: Optional[str]) -> Dict[str, Any]:
    """Retrieve farm coordinates and area from database or system settings."""
    settings = get_settings()
    profile = {
        "farm_id": farm_id_str,
        "name": "Nông trại dứa MD2",
        "latitude": settings.weather_latitude,
        "longitude": settings.weather_longitude,
        "area_m2": 1000.0,
        "crop_type": "pineapple",
        "elevation_m": 10.0,
    }

    if not farm_id_str:
        return profile

    try:
        farm_uuid = UUID(farm_id_str)
        async with get_session_context() as db:
            result = await db.execute(select(Farm).where(Farm.id == farm_uuid))
            farm = result.scalars().first()
            if farm:
                profile["name"] = farm.name
                if farm.latitude is not None:
                    profile["latitude"] = farm.latitude
                if farm.longitude is not None:
                    profile["longitude"] = farm.longitude
                if farm.area_m2 is not None and farm.area_m2 > 0:
                    profile["area_m2"] = farm.area_m2
                if farm.crop_type:
                    profile["crop_type"] = farm.crop_type
    except Exception as e:
        logger.warning(f"Could not load farm profile for {farm_id_str}: {e}; using defaults.")

    return profile


async def _get_recent_sensor_observation(farm_id_str: Optional[str]) -> Optional[SensorObservationInput]:
    """Retrieve latest in-situ soil moisture telemetry if available."""
    if not farm_id_str:
        return None

    try:
        farm_uuid = UUID(farm_id_str)
        async with get_session_context() as db:
            stmt = (
                select(Telemetry)
                .where(Telemetry.farm_id == farm_uuid)
                .where(Telemetry.soil_moisture.is_not(None))
                .order_by(Telemetry.recorded_at.desc())
                .limit(1)
            )
            res = await db.execute(stmt)
            telem = res.scalars().first()
            if telem and telem.soil_moisture is not None:
                # Soil moisture is present but uncalibrated (%VWC assumption)
                return SensorObservationInput(
                    soil_moisture_vwc_pct=float(telem.soil_moisture),
                    sensor_status="ONLINE",
                    observed_at=telem.recorded_at,
                )
    except Exception as e:
        logger.warning(f"Telemetry check failed for farm {farm_id_str}: {e}")

    return None


async def _fetch_weather_dataset(
    latitude: float,
    longitude: float,
    elevation_m: float,
    days: int = 7,
    target_dt: Optional[dt_date] = None,
) -> tuple[WeatherInputDataset, Optional[ForecastRainfallInput], str]:
    """Construct daily weather input sequence from live API or realistic simulated fallback."""
    if target_dt is None:
        target_dt = dt_date.today()

    api_key = os.getenv("WEATHER_API_KEY", "").strip()
    is_real_key = bool(api_key) and api_key not in {"", "your_openweathermap_api_key", "your_api_key"}

    records: List[DailyWeatherRecord] = []
    forecast_input: Optional[ForecastRainfallInput] = None
    data_source_mode = "SIMULATED"

    # Start date = target_dt - (days - 1)
    start_date = target_dt - timedelta(days=days - 1)

    if is_real_key:
        try:
            # Query OpenWeatherMap 5-day forecast
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(
                    "https://api.openweathermap.org/data/2.5/forecast",
                    params={
                        "lat": latitude,
                        "lon": longitude,
                        "appid": api_key,
                        "units": "metric",
                    },
                )
                if resp.status_code == 200:
                    data = resp.json()
                    data_source_mode = "OPENWEATHERMAP_API"

                    # Group forecast by date
                    forecast_by_date: Dict[dt_date, Dict[str, Any]] = {}
                    for item in data.get("list", []):
                        dt_txt = item.get("dt_txt", "")
                        if dt_txt:
                            d = datetime.strptime(dt_txt, "%Y-%m-%d %H:%M:%S").date()
                            if d not in forecast_by_date:
                                forecast_by_date[d] = {
                                    "temps": [],
                                    "humidities": [],
                                    "winds": [],
                                    "rain": 0.0,
                                    "pop": [],
                                }
                            main = item.get("main", {})
                            forecast_by_date[d]["temps"].append(main.get("temp", 28.0))
                            forecast_by_date[d]["humidities"].append(main.get("humidity", 70.0))
                            forecast_by_date[d]["winds"].append(item.get("wind", {}).get("speed", 2.0))
                            rain_3h = item.get("rain", {}).get("3h", 0.0)
                            forecast_by_date[d]["rain"] += rain_3h
                            if "pop" in item:
                                forecast_by_date[d]["pop"].append(item["pop"] * 100.0)

                    # Extract forecast rain for next 2 days
                    future_rain = 0.0
                    future_pops = []
                    for f_day in [target_dt + timedelta(days=1), target_dt + timedelta(days=2)]:
                        if f_day in forecast_by_date:
                            future_rain += forecast_by_date[f_day]["rain"]
                            future_pops.extend(forecast_by_date[f_day]["pop"])

                    avg_pop = sum(future_pops) / len(future_pops) if future_pops else 0.0
                    forecast_input = ForecastRainfallInput(
                        forecast_days=2,
                        total_rain_forecast_mm=future_rain,
                        rain_probability_pct=avg_pop,
                        forecast_source="OpenWeatherMap 5-day Forecast",
                    )
        except Exception as e:
            logger.warning(f"Failed to fetch live weather from OWM: {e}; falling back to simulation.")
            data_source_mode = "SIMULATED"

    # Populate daily records for the sequence
    for i in range(days):
        cur_date = start_date + timedelta(days=i)
        doy = int(cur_date.strftime("%j"))

        if data_source_mode == "OPENWEATHERMAP_API" and cur_date in forecast_by_date:
            f_info = forecast_by_date[cur_date]
            tmax = max(f_info["temps"]) if f_info["temps"] else 32.0
            tmin = min(f_info["temps"]) if f_info["temps"] else 24.0
            rhmean = sum(f_info["humidities"]) / len(f_info["humidities"]) if f_info["humidities"] else 75.0
            wind = sum(f_info["winds"]) / len(f_info["winds"]) if f_info["winds"] else 2.0
            rain = f_info["rain"]
            src_type = DataSourceType.API
        else:
            # Realistic baseline for tropical pineapple cultivation (HCMC / Mekong Delta region)
            # Dry/humid tropical conditions
            tmax = 32.5 + 1.0 * math.sin(doy / 15.0)
            tmin = 24.2 + 0.8 * math.cos(doy / 15.0)
            rhmean = 78.0
            wind = 2.2
            rain = 0.0
            src_type = DataSourceType.SIMULATED

        rec = DailyWeatherRecord(
            date=cur_date,
            tmax_c=tmax,
            tmin_c=tmin,
            rhmean_pct=rhmean,
            wind_speed_m_s=wind,
            rain_mm=rain,
            solar_radiation_mj_m2=None,  # Will be estimated via Hargreaves Eq. 50
            srad_source=DataSourceType.ESTIMATED,
            source_notes=f"{src_type.value} baseline record",
        )
        records.append(rec)

    if forecast_input is None:
        forecast_input = ForecastRainfallInput(
            forecast_days=2,
            total_rain_forecast_mm=0.0,
            rain_probability_pct=20.0,
            forecast_source="SIMULATED",
            is_simulated=True,
        )

    dataset = WeatherInputDataset(
        latitude=latitude,
        elevation_m=elevation_m,
        wind_height_m=2.0,
        reference_crop="S",
        records=records,
    )
    return dataset, forecast_input, data_source_mode


async def analyze_irrigation_need(
    farm_id: Optional[str] = None,
    plot_id: Optional[str] = "MD2_ZONE_01",
    date: Optional[str] = None,
    include_forecast: bool = True,
    irrigated_area_m2: Optional[float] = None,
    flow_rate_m3_h: Optional[float] = None,
    simulated_days: int = 7,
    **kwargs,
) -> MCPToolResult:
    """Analyze root-zone water balance and evaluate irrigation recommendation using FAO-56.

    Parameters
    ----------
    farm_id : str, optional
        Farm identifier for retrieving location coordinates and area.
    plot_id : str, optional
        Plot or zone name (default 'MD2_ZONE_01').
    date : str, optional
        Target evaluation date in ISO format YYYY-MM-DD (defaults to today).
    include_forecast : bool
        Whether to adjust decision based on upcoming rainfall forecast.
    irrigated_area_m2 : float, optional
        Plot surface area in m² for volume calculation.
    flow_rate_m3_h : float, optional
        Irrigation system pump flow rate in m³/h for duration calculation.
    simulated_days : int
        Number of historical lookback days for soil water balance simulation (default 7).
    """
    logger.info(
        f"analyze_irrigation_need called for plot={plot_id}, farm={farm_id}, date={date}, days={simulated_days}"
    )

    # 1. Parse target date
    if date:
        try:
            target_dt = dt_date.fromisoformat(date)
        except ValueError:
            return MCPToolResult.error(f"Định dạng ngày không hợp lệ '{date}'. Sử dụng YYYY-MM-DD.")
    else:
        target_dt = dt_date.today()

    # 2. Retrieve Farm profile & configuration
    farm_profile = await _get_farm_profile(farm_id)
    lat = farm_profile["latitude"]
    lon = farm_profile["longitude"]
    elevation = farm_profile["elevation_m"]
    final_area = irrigated_area_m2 if (irrigated_area_m2 and irrigated_area_m2 > 0) else farm_profile["area_m2"]
    final_flow_rate = flow_rate_m3_h if (flow_rate_m3_h and flow_rate_m3_h > 0) else None

    # 3. Retrieve weather dataset
    lookback = max(3, min(30, simulated_days))
    weather_dataset, forecast_input, weather_mode = await _fetch_weather_dataset(
        latitude=lat,
        longitude=lon,
        elevation_m=elevation,
        days=lookback,
        target_dt=target_dt,
    )

    if not include_forecast:
        forecast_input = None

    # 4. Retrieve in-situ sensor telemetry
    sensor_input = await _get_recent_sensor_observation(farm_id)

    # 5. Crop and Soil parameters
    crop_params, soil_params = get_default_md2_parameters()
    system_params = IrrigationSystemParameters(
        irrigated_area_m2=final_area,
        flow_rate_m3_per_hour=final_flow_rate,
    )

    # 6. Execute FAO-56 Calculation Service
    calc_service = FAO56IrrigationService(default_coastal=False)
    try:
        fao_output = calc_service.calculate(
            weather_dataset=weather_dataset,
            crop_params=crop_params,
            soil_params=soil_params,
            system_params=system_params,
            allow_srad_estimation=True,
        )
    except Exception as e:
        logger.error(f"FAO-56 Calculation Service failed: {e}", exc_info=True)
        return MCPToolResult.error(f"Lỗi tính toán mô hình FAO-56: {str(e)}")

    # 7. Execute Irrigation Decision Service
    decision_service = IrrigationDecisionService()
    recommendation = decision_service.evaluate(
        fao56_output=fao_output,
        system_params=system_params,
        forecast=forecast_input,
        sensor=sensor_input,
        theta_fc=soil_params.thetaFC.value,
        theta_wp=soil_params.thetaWP.value,
    )

    # 8. Assemble structured result
    latest_res = fao_output.latest_result
    output_payload = {
        "plot_id": plot_id or "MD2_ZONE_01",
        "farm_id": farm_profile["farm_id"],
        "farm_name": farm_profile["name"],
        "target_date": str(target_dt),
        "weather_data_source": weather_mode,
        "model_version": fao_output.model_version,
        "calibration_status": fao_output.parameter_calibration_status,
        "data_quality_score": fao_output.data_quality_score,
        "recommendation": recommendation.to_dict(),
        "latest_daily_water_balance": latest_res.to_dict() if latest_res else None,
        "simulation_history_days": len(fao_output.daily_results),
        "assumptions": fao_output.assumptions,
        "warnings": fao_output.warnings,
        "scientific_disclaimer": (
            "KẾT QUẢ MÔ HÌNH KHOA HỌC FAO-56 ĐƯỢC CUNG CẤP CHO MỤC ĐÍCH HỖ TRỢ RA QUYẾT ĐỊNH (DECISION SUPPORT). "
            "CÁC THAM SỐ DỨA MD2 HIỆN ĐƯỢC THAM CHIẾU TỪ TÀI LIỆU FAO-56 VÀ CHƯA ĐƯỢC HIỆU CHUẨN THỰC ĐỊA TẠI NÔNG TRẠI. "
            "HỆ THỐNG TUYỆT ĐỐI KHÔNG TỰ ĐỘNG BẬT MÁY BƠM NƯỚC; NGƯỜI VẬN HÀNH CẦN KIỂM TRA THỰC ĐỊA TRƯỚC KHI THỰC HIỆN TƯỚI."
        ),
    }

    return MCPToolResult.json_result(output_payload)


def register_irrigation_tools() -> None:
    """Register irrigation MCP tools in the central tool registry."""
    tool_registry.register(
        name="irrigation.analyze_need",
        description=(
            "Phân tích nhu cầu tưới nước cho vườn dứa MD2 theo chuẩn khoa học FAO-56 Penman-Monteith, "
            "tính toán cân bằng nước vùng rễ (Dr, RAW, TAW, Ks), dự báo mưa và đưa ra khuyến nghị tưới lượng nước tối ưu."
        ),
        handler=analyze_irrigation_need,
        input_schema=ToolInputSchema(
            properties={
                "farm_id": {
                    "type": "string",
                    "description": "ID nông trại (UUID)",
                },
                "plot_id": {
                    "type": "string",
                    "description": "Mã định danh lô/vùng canh tác (ví dụ: 'MD2_ZONE_01')",
                    "default": "MD2_ZONE_01",
                },
                "date": {
                    "type": "string",
                    "description": "Ngày cần phân tích (YYYY-MM-DD). Mặc định là ngày hiện tại.",
                },
                "include_forecast": {
                    "type": "boolean",
                    "description": "Có tính toán lượng mưa dự báo để hoãn tưới hay không (mặc định: true)",
                    "default": True,
                },
                "irrigated_area_m2": {
                    "type": "number",
                    "description": "Diện tích khu vực tưới tính bằng m² để tính thể tích nước (m³)",
                },
                "flow_rate_m3_h": {
                    "type": "number",
                    "description": "Lưu lượng máy bơm tính bằng m³/giờ để tính thời gian tưới",
                },
                "simulated_days": {
                    "type": "integer",
                    "description": "Số ngày mô phỏng cân bằng nước lịch sử (3-30 ngày, mặc định: 7)",
                    "default": 7,
                },
            },
        ),
    )
