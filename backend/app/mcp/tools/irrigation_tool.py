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
    """Retrieve farm coordinates and area from database without hardcoded fallbacks."""
    settings = get_settings()
    profile = {
        "farm_id": farm_id_str,
        "name": None,
        "latitude": None,
        "longitude": None,
        "area_m2": None,  # Do not invent 1000m2
        "crop_type": "pineapple",
        "elevation_m": settings.irrigation_elevation_m,
        "has_coordinates": False,
    }

    if not farm_id_str:
        return profile

    try:
        farm_uuid = UUID(farm_id_str)
        async with get_session_context() as db:
            result = await db.execute(select(Farm).where(Farm.id == farm_uuid))
            farm = result.scalars().first()
            if farm:
                profile["found"] = True
                profile["name"] = farm.name
                if farm.latitude is not None and farm.longitude is not None:
                    profile["latitude"] = farm.latitude
                    profile["longitude"] = farm.longitude
                    profile["has_coordinates"] = True
                if farm.area_m2 is not None and farm.area_m2 > 0:
                    profile["area_m2"] = farm.area_m2
                if farm.crop_type:
                    profile["crop_type"] = farm.crop_type
    except Exception as e:
        logger.warning(f"Could not load farm profile for {farm_id_str}: {e}; no substitute location will be used.")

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
    """Construct daily weather input sequence from real Open-Meteo / OpenWeather API data."""
    if target_dt is None:
        target_dt = dt_date.today()

    from app.services.weather import get_weather_service
    weather_svc = get_weather_service()

    try:
        ws_result = await weather_svc.fetch_dataset(
            latitude=latitude,
            longitude=longitude,
            past_days=days,
            forecast_days=3,
        )
        data_source_mode = ws_result.source.upper()
        if any(flag in data_source_mode for flag in ('FALLBACK', 'OFFLINE', 'MOCK', 'DEMO', 'SIMULAT')):
            raise ValueError('Nguồn thời tiết không phải dữ liệu thực đã xác minh.')

    except Exception as e:
        logger.error(f"Failed to fetch weather dataset from providers: {e}")
        ws_result = None
        data_source_mode = "FALLBACK_MINIMAL"

    records: List[DailyWeatherRecord] = []
    forecast_input: Optional[ForecastRainfallInput] = None
    start_date = target_dt - timedelta(days=days - 1)

    if ws_result and ws_result.daily_records:
        # Map provider records by date
        rec_by_date = {r.date: r for r in ws_result.daily_records}

        for i in range(days):
            cur_date = start_date + timedelta(days=i)
            if cur_date in rec_by_date:
                fr = rec_by_date[cur_date]
                rec = DailyWeatherRecord(
                    date=cur_date,
                    tmax_c=fr.tmax_c,
                    tmin_c=fr.tmin_c,
                    rhmean_pct=fr.rhmean_pct,
                    rhmax_pct=fr.rhmax_pct,
                    rhmin_pct=fr.rhmin_pct,
                    wind_speed_m_s=fr.wind_speed_2m_ms,
                    solar_radiation_mj_m2=fr.solar_radiation_mj_m2,
                    rain_mm=fr.rain_mm,
                    srad_source=DataSourceType.API if fr.solar_radiation_mj_m2 is not None else DataSourceType.ESTIMATED,
                    source_notes=f"{fr.source} daily observation",
                )
            else:
                raise ValueError('Thiếu dữ liệu thời tiết cho ngày ' + str(cur_date))
            records.append(rec)

        # Build forecast rain input for next 2 days
        f_rain = 0.0
        f_pops = []
        for offset in (1, 2):
            f_d = target_dt + timedelta(days=offset)
            if f_d in rec_by_date:
                f_rain += rec_by_date[f_d].rain_mm
                f_pops.append(rec_by_date[f_d].pop_pct)

        avg_pop = sum(f_pops) / len(f_pops) if f_pops else 0.0
        forecast_input = ForecastRainfallInput(
            forecast_days=2,
            total_rain_forecast_mm=f_rain,
            rain_probability_pct=avg_pop,
            forecast_source=ws_result.source,
            is_simulated=False,
        ) if len(f_pops) == 2 else None
    else:
        raise ValueError('Chưa có dữ liệu thời tiết thực đủ để phân tích tưới.')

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

    # 0. Farm scope validation
    from app.mcp.core.context import current_tool_context
    from app.models.enums import UserRole
    ctx = current_tool_context.get()
    if not ctx:
        return MCPToolResult.error('Bạn cần đăng nhập và chọn trang trại để phân tích tưới.')
    if not farm_id and ctx and ctx.active_farm_id:
        farm_id = str(ctx.active_farm_id)
    if farm_id:
        try:
            f_uuid = UUID(str(farm_id))
            if f_uuid not in (ctx.allowed_farm_ids or set()):
                return MCPToolResult.error(
                    f"FORBIDDEN_FARM_SCOPE: Bạn không có quyền phân tích tưới tiêu cho nông trại {farm_id}."
                )
        except ValueError:
            return MCPToolResult.error(f"Định dạng farm_id không hợp lệ: {farm_id}")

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
    from app.mcp.core.operational_policy import public_error
    if not farm_profile.get('found'):
        return public_error('FARM_PROFILE_UNAVAILABLE', 'Chưa thể lấy hồ sơ trang trại để phân tích tưới. Vui lòng thử lại sau.')
    if not farm_profile.get('has_coordinates'):
        return public_error('IRRIGATION_LOCATION_MISSING', 'Chưa thể phân tích tưới vì trang trại chưa có đủ tọa độ GPS để lấy thời tiết đúng vị trí. Vui lòng cập nhật GPS trước.')
    lat = farm_profile["latitude"]
    lon = farm_profile["longitude"]
    elevation = farm_profile["elevation_m"]
    final_area = irrigated_area_m2 if (irrigated_area_m2 and irrigated_area_m2 > 0) else farm_profile["area_m2"]
    final_flow_rate = flow_rate_m3_h if (flow_rate_m3_h and flow_rate_m3_h > 0) else None
    input_sources = {'irrigated_area_m2':'authenticated_api_input' if irrigated_area_m2 else 'registered_farm_area',
                     'flow_rate_m3_h':'authenticated_api_input' if flow_rate_m3_h else 'missing'}
    if getattr(ctx, '_original_request', None) is not None:
        from app.agents.irrigation_inputs import positive
        from app.agents.operational_requests import irrigation_slots
        literal = irrigation_slots(ctx._original_request)
        grant = getattr(ctx, '_irrigation_verified_inputs', {})
        trusted = grant if grant.get('farm_id')==str(farm_id) else {}
        area = literal.get('irrigated_area_m2', trusted.get('irrigated_area_m2'))
        flow = literal.get('flow_rate_m3_h', trusted.get('flow_rate_m3_h'))
        final_area = area if positive(area) else farm_profile['area_m2']
        final_flow_rate = flow if positive(flow) else None
        input_sources = dict(getattr(ctx, '_irrigation_input_provenance', {}))
        from app.agents.irrigation_inputs import needs_irrigation_volume_or_duration
        require_quant = needs_irrigation_volume_or_duration(
            ctx._original_request,
            is_multi_part=bool(getattr(ctx, '_is_multi_part_turn', False)),
        )
        if require_quant and (not positive(final_area) or not positive(final_flow_rate)):
            from app.agents.irrigation_inputs import request_missing
            safe = {'farm_id':str(farm_id),'plot_id':plot_id,'date':str(target_dt),
                    'include_forecast':include_forecast,'simulated_days':simulated_days}
            if positive(final_area):safe['irrigated_area_m2']=final_area
            if positive(final_flow_rate):safe['flow_rate_m3_h']=final_flow_rate
            return MCPToolResult.json_result({'status':'clarification_required',
                'interaction':request_missing(safe,ctx),'message':'Cần bổ sung diện tích/lưu lượng thực trước khi tính lượng nước và thời gian.'})

    # 3. Retrieve weather dataset
    lookback = max(3, min(30, simulated_days))
    try:
        weather_dataset, forecast_input, weather_mode = await _fetch_weather_dataset(
            latitude=lat,
            longitude=lon,
            elevation_m=elevation,
            days=lookback,
            target_dt=target_dt,
        )
    except Exception:
        return public_error('IRRIGATION_WEATHER_UNAVAILABLE', 'Chưa có đủ dữ liệu thời tiết thực cho giai đoạn cần phân tích. Chưa thể đưa ra khuyến nghị tưới có căn cứ.')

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
        "include_forecast": include_forecast,
        "input_provenance": input_sources,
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
            "Tính toán cân bằng nước vùng rễ thời gian thực trong ngày (FAO-56 Penman-Monteith: Dr, RAW, TAW, Ks) "
            "cho lô dứa MD2 cụ thể của nông trại hiện tại để kiểm tra cây hôm nay có bị thiếu nước hay cần tưới bao nhiêu mm. "
            "KHÔNG dùng cho câu hỏi kiến thức chung về chu kỳ bao nhiêu ngày tưới 1 lần, tưới bao lâu hay kỹ thuật tưới mùa khô (hãy dùng knowledge.search)."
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
        required_permission="irrigation.view",
        aliases=["irrigation.calculate_balance", "fao56_tool.calculate_crop_water_balance", "fao56.calculate"],
        additional_search_text="kiểm tra thiếu nước hôm nay cân bằng nước vùng rễ fao56 etc et0 kc raw taw dr ks tưới bao nhiêu mm lô dứa hiện tại",
        tags=["irrigation", "fao56", "water_balance", "agronomy"],
        category="irrigation",
    )
