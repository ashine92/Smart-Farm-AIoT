"""
FastAPI router for FAO-56 Irrigation Decision Support endpoints.
"""

from datetime import date, datetime
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.v1.auth import get_current_user
from app.mcp.tools.irrigation_tool import (
    _fetch_weather_dataset,
    _get_farm_profile,
    _get_recent_sensor_observation,
    analyze_irrigation_need,
)
from app.models.user import User
from app.schemas.irrigation import (
    CropParametersResponse,
    DailyWeatherInputSchema,
    FAO56DailyResultSchema,
    IrrigationAnalysisResponse,
    IrrigationAnalyzeRequest,
    IrrigationRecommendationResponse,
    IrrigationSimulationRequest,
)
from app.services.irrigation import (
    DailyWeatherRecord,
    FAO56CalculationOutput,
    FAO56IrrigationService,
    ForecastRainfallInput,
    IrrigationDecisionService,
    IrrigationSystemParameters,
    SensorObservationInput,
    WeatherInputDataset,
    get_default_md2_parameters,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/irrigation", tags=["Irrigation Decision Support"])


@router.post(
    "/analyze",
    response_model=IrrigationAnalysisResponse,
    summary="Phân tích nhu cầu tưới tiêu cho dứa MD2 (FAO-56)",
)
async def analyze_irrigation(
    req: IrrigationAnalyzeRequest,
    current_user: User = Depends(get_current_user),
):
    """Analyze current irrigation need and root-zone water balance for a farm/plot."""
    farm_id_str = str(req.farm_id) if req.farm_id else (str(current_user.farm_id) if current_user.farm_id else None)
    target_date_str = str(req.target_date) if req.target_date else str(date.today())

    tool_res = await analyze_irrigation_need(
        farm_id=farm_id_str,
        plot_id=req.plot_id or "MD2_ZONE_01",
        date=target_date_str,
        include_forecast=req.include_forecast,
        irrigated_area_m2=req.irrigated_area_m2,
        flow_rate_m3_h=req.flow_rate_m3_h,
        simulated_days=req.simulation_days,
    )

    if tool_res.isError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Phân tích tưới tiêu thất bại: {tool_res.content[0].get('text', '') if tool_res.content else ''}",
        )

    import json
    data = json.loads(tool_res.content[0]["text"])

    return IrrigationAnalysisResponse(
        plot_id=data["plot_id"],
        farm_id=data.get("farm_id"),
        status="SUCCESS",
        recommendation=data["recommendation"],
        latest_daily_result=data.get("latest_daily_water_balance"),
        assumptions=data.get("assumptions", []),
        warnings=data.get("warnings", []),
        data_quality_score=data.get("data_quality_score", 1.0),
        calibration_status=data.get("calibration_status", "UNCALIBRATED"),
        model_version=data.get("model_version", "pyfao56-1.4.3"),
        timestamp=datetime.utcnow().isoformat(),
    )


@router.post(
    "/simulate",
    summary="Chạy mô phỏng cân bằng nước chuỗi ngày tùy biến",
)
async def simulate_custom_sequence(
    req: IrrigationSimulationRequest,
    current_user: User = Depends(get_current_user),
):
    """Execute direct multi-day FAO-56 simulation on user-supplied weather records."""
    records: List[DailyWeatherRecord] = []
    for r in req.records:
        rec = DailyWeatherRecord(
            date=r.date,
            tmax_c=r.tmax_c,
            tmin_c=r.tmin_c,
            rhmax_pct=r.rhmax_pct,
            rhmin_pct=r.rhmin_pct,
            rhmean_pct=r.rhmean_pct,
            wind_speed_m_s=r.wind_speed_m_s or 2.0,
            solar_radiation_mj_m2=r.solar_radiation_mj_m2,
            rain_mm=r.rain_mm,
            irrigation_mm=r.irrigation_mm,
        )
        records.append(rec)

    dataset = WeatherInputDataset(
        latitude=req.latitude,
        elevation_m=req.elevation_m,
        wind_height_m=2.0,
        records=records,
    )

    crop_params, soil_params = get_default_md2_parameters()
    system_params = IrrigationSystemParameters(
        irrigated_area_m2=req.irrigated_area_m2,
        flow_rate_m3_per_hour=req.flow_rate_m3_h,
    )

    calc_service = FAO56IrrigationService()
    try:
        fao_output = calc_service.calculate(
            weather_dataset=dataset,
            crop_params=crop_params,
            soil_params=soil_params,
            system_params=system_params,
            allow_srad_estimation=True,
        )
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Mô phỏng FAO-56 thất bại: {str(e)}",
        )

    forecast_input = None
    if req.forecast_rain_mm > 0:
        forecast_input = ForecastRainfallInput(
            forecast_days=2,
            total_rain_forecast_mm=req.forecast_rain_mm,
            rain_probability_pct=req.forecast_rain_probability_pct,
        )

    sensor_input = None
    if req.soil_moisture_vwc_pct is not None:
        sensor_input = SensorObservationInput(
            soil_moisture_vwc_pct=req.soil_moisture_vwc_pct,
            sensor_status="ONLINE",
        )

    decision_service = IrrigationDecisionService()
    rec = decision_service.evaluate(
        fao56_output=fao_output,
        system_params=system_params,
        forecast=forecast_input,
        sensor=sensor_input,
    )

    return {
        "status": fao_output.status,
        "crop_name": fao_output.crop_name,
        "cultivar": fao_output.cultivar,
        "calibration_status": fao_output.parameter_calibration_status,
        "data_quality_score": fao_output.data_quality_score,
        "assumptions": fao_output.assumptions,
        "warnings": fao_output.warnings,
        "recommendation": rec.to_dict(),
        "daily_results": [r.to_dict() for r in fao_output.daily_results],
    }


@router.get(
    "/parameters/md2",
    response_model=CropParametersResponse,
    summary="Lấy bộ tham số dứa MD2 và đất kèm nguồn gốc (Provenance)",
)
async def get_md2_parameters():
    """Retrieve full crop and soil parameter metadata including scientific references."""
    crop_params, soil_params = get_default_md2_parameters()
    crop_dict = crop_params.to_summary_dict()
    soil_dict = soil_params.to_summary_dict()

    limitations = [
        "Hệ số Kc và Kcb được lấy từ tài liệu FAO-56 (Table 12 & Table 17) cho dứa nói chung; chưa được hiệu chuẩn riêng cho MD2.",
        "Độ dài các giai đoạn sinh trưởng (Lini, Ldev, Lmid, Lend) là ước tính từ cẩm nang canh tác nhiệt đới.",
        "Chu kỳ dứa MD2 bị ảnh hưởng mạnh bởi xử lý ra hoa nhân tạo (ethephon/khí đá); mô hình 4 giai đoạn tuyến tính là xấp xỉ.",
        "Thông số đất (FC, WP, Ze, REW) mặc định là đất thịt (loam); cần xét nghiệm lý tính đất tại vườn để tăng độ chính xác.",
        "Cảm biến độ ẩm đất hiện tại chưa có đường cong hiệu chuẩn %VWC tại thực địa.",
    ]

    return CropParametersResponse(
        crop_name=crop_dict["crop_name"],
        cultivar=crop_dict["cultivar"],
        overall_calibration_status=crop_dict["overall_calibration_status"],
        parameters=crop_dict["parameters"],
        soil_parameters=soil_dict["parameters"],
        limitations=limitations,
    )


@router.get(
    "/history/{farm_id}",
    summary="Lịch sử mô phỏng cân bằng nước gần đây cho nông trại",
)
async def get_irrigation_history(
    farm_id: UUID,
    days: int = Query(7, ge=3, le=30),
    current_user: User = Depends(get_current_user),
):
    """Retrieve historical water balance sequence for the specified farm."""
    profile = await _get_farm_profile(str(farm_id))
    dataset, _, mode = await _fetch_weather_dataset(
        latitude=profile["latitude"],
        longitude=profile["longitude"],
        elevation_m=profile["elevation_m"],
        days=days,
    )

    crop_params, soil_params = get_default_md2_parameters()
    calc = FAO56IrrigationService()
    fao_output = calc.calculate(dataset, crop_params, soil_params)

    return {
        "farm_id": str(farm_id),
        "farm_name": profile["name"],
        "weather_data_source": mode,
        "calibration_status": fao_output.parameter_calibration_status,
        "history": [r.to_dict() for r in fao_output.daily_results],
    }
