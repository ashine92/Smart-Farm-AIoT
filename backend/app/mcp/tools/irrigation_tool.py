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

from datetime import date as dt_date, datetime, timedelta, timezone
import logging
import math
import os
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx

from app.core.config import get_settings
from app.core.turn_trace import component_span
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
            from app.models.device import Device
            stmt = (
                select(Telemetry)
                .join(Device,Device.id==Telemetry.device_id)
                .where(Telemetry.farm_id == farm_uuid)
                .where(Device.farm_id == farm_uuid)
                .where(Telemetry.soil_moisture.is_not(None))
                .order_by(Telemetry.recorded_at.desc())
                .limit(1)
            )
            res = await db.execute(stmt)
            telem = res.scalars().first()
            if telem and telem.soil_moisture is not None:
                from app.sensors.sensor_registry import TemporalFreshnessPolicy
                value=float(telem.soil_moisture)
                observed=telem.recorded_at
                if observed and observed.tzinfo is None:observed=observed.replace(tzinfo=timezone.utc)
                status='UNIT_UNVERIFIED'
                device=await db.get(Device,telem.device_id)
                from app.services.safety_inputs import fresh_vwc
                from app.core.config import settings
                if device and fresh_vwc(value,observed,device.metadata_,datetime.now(timezone.utc),settings.safety_sensor_max_age_seconds) is not None:status='ONLINE'
                if not math.isfinite(value) or not 0<=value<=100:value=None;status='ANOMALOUS'
                elif observed and observed>datetime.now(timezone.utc):value=None;status='ANOMALOUS'
                elif not observed or (datetime.now(timezone.utc)-observed).total_seconds()>TemporalFreshnessPolicy.from_settings().max_fresh_age_seconds:status='OFFLINE'
                # Soil moisture is present but uncalibrated (%VWC assumption)
                return SensorObservationInput(
                    soil_moisture_vwc_pct=value,
                    sensor_status=status,
                    observed_at=telem.recorded_at,
                    device_id=str(telem.device_id),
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
        from zoneinfo import ZoneInfo
        target_dt = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()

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
                    rain_source=DataSourceType.FORECAST if fr.is_forecast else DataSourceType.API,
                    srad_source=DataSourceType.API if fr.solar_radiation_mj_m2 is not None else DataSourceType.ESTIMATED,
                    source_notes=f"{fr.source} forecast-model daily aggregate; not station observation; is_forecast={fr.is_forecast}",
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
        provenance=getattr(ws_result,'request_provenance',{}),
        wind_height_m=2.0,
        reference_crop="S",
        records=records,
    )
    return dataset, forecast_input, data_source_mode


async def analyze_irrigation_need(
    farm_id: Optional[str] = None,
    plot_id: Optional[str] = None,
    zone_id: Optional[str] = None,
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
        Explicit plot or zone name, if known; absent means farm-level analysis.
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
    if 'irrigation.view' not in (ctx.permissions or set()):
        return MCPToolResult.error('Bạn không có quyền phân tích tưới.')
    if plot_id and zone_id and plot_id != zone_id:
        return MCPToolResult.error('Khu tưới được yêu cầu không thống nhất; chưa thay bằng đối tượng khác.')
    requested_zone = zone_id or plot_id
    analysis_as_of = datetime.now(timezone.utc)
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
        from zoneinfo import ZoneInfo
        target_dt = datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')).date()
    from zoneinfo import ZoneInfo
    if target_dt > analysis_as_of.astimezone(ZoneInfo('Asia/Ho_Chi_Minh')).date():
        return MCPToolResult.error('Phân tích lịch sử tưới không sử dụng ngày tương lai.')

    # 2. Retrieve Farm profile & configuration
    with component_span('irrigation_farm_db'):
        farm_profile = await _get_farm_profile(farm_id)
    from app.mcp.core.operational_policy import public_error
    if not farm_profile.get('found'):
        return public_error('FARM_PROFILE_UNAVAILABLE', 'Chưa thể lấy hồ sơ trang trại để phân tích tưới. Vui lòng thử lại sau.')
    if not farm_profile.get('has_coordinates'):
        return public_error('IRRIGATION_LOCATION_MISSING', 'Chưa thể phân tích tưới vì trang trại chưa có đủ tọa độ GPS để lấy thời tiết đúng vị trí. Vui lòng cập nhật GPS trước.')
    lat = farm_profile["latitude"]
    lon = farm_profile["longitude"]
    elevation = farm_profile["elevation_m"]
    if any(v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0) for v in (irrigated_area_m2,flow_rate_m3_h)):
        return public_error('IRRIGATION_INVALID_PARAMETER','Diện tích/lưu lượng phải lớn hơn 0 khi dùng để tính lượng/thời gian tưới; chưa thay bằng default.')
    # Tool overrides describe a planned recommendation, never historical area/flow.
    final_area = irrigated_area_m2
    final_flow_rate = flow_rate_m3_h if (flow_rate_m3_h and flow_rate_m3_h > 0) else None

    # 3. Retrieve weather dataset
    lookback = max(3, min(30, simulated_days))
    try:
        with component_span('irrigation_weather'):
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

    from app.services.irrigation.delivery_history import load_delivery_history
    try:
        with component_span('irrigation_delivery_db'):
            delivery = await load_delivery_history(farm_id, requested_zone,
                [record.date for record in weather_dataset.records], analysis_as_of)
    except (ValueError, KeyError) as error:
        return public_error('IRRIGATION_HISTORY_SCOPE_INVALID', 'Chưa xác minh được mapping đúng farm/khu tưới hoặc phiên bản cấu hình. Vui lòng kiểm tra cấu hình khu tưới; chưa thay bằng khu khác.')
    if delivery['timezone'] != 'Asia/Ho_Chi_Minh':
        return public_error('IRRIGATION_WEATHER_TIMEZONE_MISMATCH', 'Múi giờ khu tưới chưa khớp ngày của nguồn thời tiết hiện tại. Chưa ghép hai chuỗi theo ngày khác nhau.')
    by_day = {row['date']: row for row in delivery['days']}
    for record in weather_dataset.records:
        row = by_day[str(record.date)]
        record.irrigation_mm = row['fao56_input_gross_mm']
        record.irrigation_efficiency = row['fao56_efficiency']
        measured = row['model_ready'] and all(interval['source_type'].startswith('MEASURED') for interval in row['intervals'])
        record.irrigation_source = DataSourceType.MEASURED if measured else DataSourceType.ESTIMATED if row['model_ready'] else DataSourceType.ASSUMED
    weather_dataset.irrigation_history = delivery
    mapped_intervals = [interval for row in delivery['days'] for interval in row['intervals'] if interval.get('area_m2') is not None]
    latest_interval = mapped_intervals[-1] if mapped_intervals else None
    if latest_interval:
        if final_area is not None and not math.isclose(final_area, latest_interval['area_m2']):
            return public_error('IRRIGATION_AREA_SCOPE_MISMATCH', 'Diện tích yêu cầu không khớp phiên bản diện tích khu tưới. Chưa dùng diện tích khác để tính lịch sử.')
        final_area = latest_interval['area_m2']

    # 4. Retrieve in-situ sensor telemetry
    # Farm-wide VWC is not a zone measurement and is never assimilated into Dr.
    with component_span('irrigation_sensor_db'):
        sensor_input = None if delivery.get('zone_id') or 'telemetry.view' not in (ctx.permissions or set()) else await _get_recent_sensor_observation(farm_id)

    # 5. Crop and Soil parameters
    crop_params, soil_params = get_default_md2_parameters()
    system_params = IrrigationSystemParameters(
        irrigated_area_m2=final_area,
        flow_rate_m3_per_hour=final_flow_rate,
    )
    if latest_interval and latest_interval.get('efficiency'):
        system_params.efficiency.value = latest_interval['efficiency']['value']
        system_params.efficiency.source_reference = latest_interval['efficiency']['source_reference']
        system_params.efficiency.notes = 'Hiệu suất được cấu hình theo phiên bản khu tưới; không khẳng định đã đo thực địa.'

    # 6. Execute FAO-56 Calculation Service
    calc_service = FAO56IrrigationService(default_coastal=False)
    try:
        with component_span('irrigation_fao56'):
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
    parameter_provenance = []
    for group,params in (('crop',crop_params),('soil',soil_params),('system',system_params)):
        for key,value in vars(params).items():
            if hasattr(value,'source_reference'):
                configured = group == 'system' and key == 'efficiency' and latest_interval and latest_interval.get('efficiency')
                parameter_provenance.append({'parameter':group+'.'+key,'value':value.value,'unit':value.unit,
                    'source':value.source_reference,'source_type':'configured' if configured else 'default','calibration_status':value.calibration_status.value,
                    'timestamp':None if configured else value.last_updated,'normalization':'as defined in model units','fallback_reason':None if configured else 'No site-specific configuration available in farm schema','notes':value.notes})
    parameter_provenance += [
        {'parameter':'location','value':{'latitude':lat,'longitude':lon},'unit':'degrees','source':'Farm GPS','source_type':'configured','timestamp':None},
        {'parameter':'elevation','value':elevation,'unit':'m','source':'irrigation_elevation_m','source_type':'default','timestamp':None},
        {'parameter':'area','value':final_area,'unit':'m²','source':latest_interval['area_source'] if latest_interval else 'tool planning argument','source_type':'configured' if final_area is not None else 'missing','timestamp':None},
        {'parameter':'flow','value':final_flow_rate,'unit':'m³/h','source':'tool planning argument; not historical calibration','source_type':'assumed' if final_flow_rate is not None else 'missing','timestamp':None},
        {'parameter':'sensor','value':sensor_input.soil_moisture_vwc_pct if sensor_input else None,'unit':'raw %; VWC unverified','source':'latest farm telemetry','source_type':'measured' if sensor_input else 'missing','quality':sensor_input.sensor_status if sensor_input else 'missing','device_id':sensor_input.device_id if sensor_input else None,'timestamp':sensor_input.observed_at.isoformat() if sensor_input and sensor_input.observed_at else None,'normalization':'No conversion to root-zone depletion; calibration missing'},
    ]
    for rec in weather_dataset.records:
        for key,unit in (('tmax_c','°C'),('tmin_c','°C'),('rhmean_pct','%'),('wind_speed_m_s','m/s'),('solar_radiation_mj_m2','MJ/m²/day'),('rain_mm','mm/day')):
            parameter_provenance.append({'parameter':'weather.'+key,'value':getattr(rec,key),'unit':unit,'source':weather_mode,'source_type':'forecast_model','timestamp':str(rec.date),'normalization':rec.source_notes})
    for day in delivery['days']:
        parameter_provenance.append({'parameter':'irrigation_history.' + day['date'],
            'value':day['irrigation_gross_mm'], 'unit':'mm gross/day',
            'source':'thingsboard.timeseries + versioned Device.metadata.irrigation_zones',
            'source_type':'derived' if day['model_ready'] else 'missing', 'timestamp':day['end'],
            'quality':day['status'], 'normalization':'gross = L / m²; net = gross × efficiency; ieff applied once by pyfao56',
            'fallback_reason':None if day['model_ready'] else 'Kịch bản chỉ gồm phần đã xác định; phần chưa biết không phải 0 đã đo.'})
        fao_output.warnings.extend(w for w in day['warnings'] if w not in fao_output.warnings)
    fao_output.warnings.append('Ngày hiện tại dùng thời tiết tổng hợp mô hình cả ngày; lượng tưới chỉ lấy đến thời điểm phân tích. Dr là cuối ngày mô hình, không phải VWC quan trắc.')
    output_payload = {
        "plot_id": delivery.get('zone_id') or requested_zone,
        "zone_id": delivery.get('zone_id') or requested_zone,
        "farm_id": farm_profile["farm_id"],
        "farm_name": farm_profile["name"],
        "target_date": str(target_dt),
        "timezone":delivery['timezone'],
        "analysis_as_of":analysis_as_of.isoformat(),
        "irrigation_history":delivery,
        "daily_water_balance":[row.to_dict() for row in fao_output.daily_results],
        "input_provenance":parameter_provenance,
        "weather_data_source": weather_mode,
        "weather_request":weather_dataset.provenance,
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
        operation_kind="irrigation_analysis",
        description=(
            "Phân tích nhu cầu tưới; không gửi lệnh và không tự bật bơm. Tính toán cân bằng nước vùng rễ thời gian thực trong ngày (FAO-56 Penman-Monteith: Dr, RAW, TAW, Ks) "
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
                },
                "zone_id": {"type":"string", "description":"ID khu tưới đã cấu hình; phải thống nhất với plot_id nếu truyền cả hai."},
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
