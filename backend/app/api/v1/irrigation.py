"""
FastAPI router for FAO-56 Irrigation Decision Support endpoints.
"""

from datetime import date, datetime
import logging
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.auth import get_current_user
from app.core.dependencies import get_db, require_farm_access
from app.mcp.tools.irrigation_tool import (
    _fetch_weather_dataset,
    _get_farm_profile,
    _get_recent_sensor_observation,
    analyze_irrigation_need,
)
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.irrigation import (
    CropParametersResponse,
    DailyWeatherInputSchema,
    DashboardIrrigationRecommendationResponse,
    FAO56DailyResultSchema,
    IrrigationAnalysisResponse,
    IrrigationAnalyzeRequest,
    IrrigationRecommendationResponse,
    IrrigationScenarioComparisonResponse,
    IrrigationScenarioRunRequest,
    IrrigationSimulationRequest,
    SingleScenarioResult,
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
    db: AsyncSession = Depends(get_db),
):
    """Analyze current irrigation need and root-zone water balance for a farm/plot."""
    farm_id_str = str(req.farm_id) if req.farm_id else (str(current_user.farm_id) if current_user.farm_id else None)
    from app.core.permissions import has_permission, ROLE_PERMISSIONS
    from app.mcp.core.context import ToolExecutionContext, current_tool_context
    if not has_permission(current_user.role, 'irrigation.view'):
        raise HTTPException(403, 'Bạn không có quyền phân tích tưới.')
    if not farm_id_str:
        raise HTTPException(400, 'Vui lòng chọn trang trại.')
    await require_farm_access(UUID(farm_id_str), current_user, db)
    token = current_tool_context.set(ToolExecutionContext(user_id=current_user.id,
        user_role=current_user.role, permissions=ROLE_PERMISSIONS.get(current_user.role, set()),
        allowed_farm_ids={UUID(farm_id_str)}, active_farm_id=UUID(farm_id_str)))
    try:
        tool_res = await analyze_irrigation_need(
            farm_id=farm_id_str, plot_id=req.plot_id, zone_id=req.zone_id,
            date=str(req.target_date) if req.target_date else None,
            include_forecast=req.include_forecast, irrigated_area_m2=req.irrigated_area_m2,
            flow_rate_m3_h=req.flow_rate_m3_h, simulated_days=req.simulation_days)
    finally:
        current_tool_context.reset(token)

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
        status="SUCCESS" if data.get('irrigation_history', {}).get('complete') else "PARTIAL_ESTIMATED",
        recommendation=data["recommendation"],
        latest_daily_result=data.get("latest_daily_water_balance"),
        assumptions=data.get("assumptions", []),
        warnings=data.get("warnings", []),
        data_quality_score=data.get("data_quality_score", 1.0),
        calibration_status=data.get("calibration_status", "UNCALIBRATED"),
        model_version=data.get("model_version", "pyfao56-1.4.3"),
        timestamp=datetime.utcnow().isoformat(),
        zone_id=data.get('zone_id'), irrigation_history=data.get('irrigation_history'),
        daily_water_balance=data.get('daily_water_balance', []),
        timezone=data.get('timezone'), analysis_as_of=data.get('analysis_as_of'),
        input_provenance=data.get('input_provenance', []), weather_data_source=data.get('weather_data_source'),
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
            wind_speed_m_s=r.wind_speed_m_s if r.wind_speed_m_s is not None else 2.0,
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
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve historical water balance sequence for the specified farm."""
    await require_farm_access(farm_id, current_user, db)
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


@router.get(
    "/recommendation/{farm_id}",
    response_model=ApiResponse[DashboardIrrigationRecommendationResponse],
    summary="Khuyến nghị tưới chuẩn hóa cho Dashboard",
)
async def get_dashboard_recommendation(
    farm_id: UUID,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[DashboardIrrigationRecommendationResponse]:
    """Retrieve normalized FAO-56 scientific recommendation for the Dashboard tab."""
    await require_farm_access(farm_id, current_user, db)

    profile = await _get_farm_profile(str(farm_id))
    has_coords = profile.get("has_coordinates", False)

    calc_id = f"FAO56-{str(farm_id)[:8]}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

    if not has_coords:
        return ApiResponse(
            data=DashboardIrrigationRecommendationResponse(
                et0_mm_day=0.0,
                etc_mm_day=0.0,
                soil_water_deficit_mm=0.0,
                effective_rainfall_mm=0.0,
                net_irrigation_mm=0.0,
                gross_irrigation_mm=0.0,
                recommended_irrigation_liters=None,
                estimated_duration_minutes=None,
                recommendation_status="INSUFFICIENT_DATA",
                urgency="NONE",
                rationale_vi="Nông trại chưa được cấu hình tọa độ GPS (Latitude/Longitude). Vui lòng lưu vị trí tại mục Thời tiết để kích hoạt mô hình tính toán FAO-56.",
                input_quality=0.0,
                warnings=["Chưa có tọa độ nông trại."],
                data_sources={"weather": "UNCONFIGURED", "model": "FAO-56"},
                calculation_timestamp=datetime.utcnow().isoformat(),
                calculation_id=calc_id,
                soil_moisture_sensor_pct=None,
                sensor_notes="Chưa thể kích hoạt do thiếu tọa độ.",
                has_coordinates=False,
            ),
            message="Chưa cấu hình tọa độ GPS cho nông trại",
        )

    # Execute FAO-56 analysis
    tool_res = await analyze_irrigation_need(
        farm_id=str(farm_id),
        plot_id="MD2_ZONE_01",
        include_forecast=True,
        irrigated_area_m2=profile.get("area_m2"),
        simulated_days=7,
    )

    if tool_res.isError:
        err_msg = tool_res.content[0].get("text", "") if tool_res.content else "Tính toán thất bại"
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err_msg)

    import json
    data = json.loads(tool_res.content[0]["text"])
    rec = data.get("recommendation", {})
    daily = data.get("latest_daily_water_balance", {})
    qty = rec.get("irrigation_quantity") or {}

    # Extract ET0 & ETc from daily result
    et0_val = daily.get("et0_mm_day", {}).get("value", 0.0) if daily else 0.0
    etc_val = daily.get("etc_mm_day", {}).get("value", 0.0) if daily else 0.0
    rain_val = daily.get("rain_mm", {}).get("value", 0.0) if daily else 0.0
    # Effective rainfall calculation (P > 5mm drops through mulch)
    eff_rain = max(0.0, (rain_val - 5.0) * 0.8) if rain_val > 5.0 else 0.0

    dr = rec.get("root_zone_depletion_mm", 0.0)
    net_mm = qty.get("net_depth_mm", 0.0) if qty else (dr if rec.get("decision_status") in ("IRRIGATION_RECOMMENDED", "POSSIBLE_WATER_STRESS") else 0.0)
    gross_mm = qty.get("gross_depth_mm", 0.0) if qty else (net_mm / 0.85 if net_mm > 0 else 0.0)

    # Get sensor reading if present
    sensor_obs = await _get_recent_sensor_observation(str(farm_id))
    sensor_pct = sensor_obs.soil_moisture_vwc_pct if sensor_obs else None

    resp = DashboardIrrigationRecommendationResponse(
        et0_mm_day=round(et0_val, 2),
        etc_mm_day=round(etc_val, 2),
        soil_water_deficit_mm=round(dr, 2),
        effective_rainfall_mm=round(eff_rain, 2),
        net_irrigation_mm=round(net_mm, 2),
        gross_irrigation_mm=round(gross_mm, 2),
        recommended_irrigation_liters=qty.get("volume_liters") if qty else None,
        estimated_duration_minutes=qty.get("duration_minutes") if qty else None,
        recommendation_status=rec.get("decision_status", "NO_IRRIGATION_NEEDED"),
        urgency=rec.get("urgency", "NONE"),
        rationale_vi=rec.get("rationale_vi", "Hệ thống khuyến nghị dựa trên mô hình cân bằng nước FAO-56."),
        input_quality=data.get("data_quality_score", 1.0),
        warnings=data.get("warnings", []),
        data_sources={
            "weather": data.get("weather_data_source", "OPEN-METEO"),
            "model": "FAO-56 Dual Crop Coefficient (Allen et al. 1998)",
            "crop": "MD2 Pineapple (literature parameters)",
            "telemetry": "ThingsBoard Cloud in-situ sensors" if sensor_pct is not None else "Model estimation only",
        },
        calculation_timestamp=datetime.utcnow().isoformat(),
        calculation_id=calc_id,
        soil_moisture_sensor_pct=sensor_pct,
        sensor_notes=rec.get("sensor_notes"),
        has_coordinates=True,
    )
    return ApiResponse(data=resp)


@router.post(
    "/scenarios",
    response_model=ApiResponse[IrrigationScenarioComparisonResponse],
    summary="Chạy mô phỏng 3 kịch bản tưới (Không tưới, FAO-56, Tùy chỉnh)",
)
async def simulate_irrigation_scenarios(
    req: IrrigationScenarioRunRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ApiResponse[IrrigationScenarioComparisonResponse]:
    """Execute comparative 3-scenario root zone water balance simulation.

    CRITICAL SAFETY GUARDRAIL:
    This endpoint ONLY computes mathematical projections.
    It NEVER actuates real hardware, sends RPCs, or alters device state.
    """
    await require_farm_access(req.farm_id, current_user, db)

    profile = await _get_farm_profile(str(req.farm_id))
    area_m2 = profile.get("area_m2")
    flow_rate = 5.0  # default 5.0 m3/h if not set

    # Run base FAO-56 tool to get current root zone status
    tool_res = await analyze_irrigation_need(
        farm_id=str(req.farm_id),
        plot_id="MD2_ZONE_01",
        include_forecast=True,
        irrigated_area_m2=area_m2,
        simulated_days=7,
    )

    if tool_res.isError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Không thể tính toán dữ liệu cơ sở cho kịch bản mô phỏng.",
        )

    import json
    data = json.loads(tool_res.content[0]["text"])
    rec = data.get("recommendation", {})
    daily = data.get("latest_daily_water_balance", {})

    et0 = daily.get("et0_mm_day", {}).get("value", 3.8)
    etc = daily.get("etc_mm_day", {}).get("value", 1.9)
    taw = rec.get("total_available_water_mm", 45.0)
    raw = rec.get("readily_available_water_mm", 22.5)
    dr_initial = rec.get("root_zone_depletion_mm", 15.0)
    p_eff = 0.85

    rain_val = daily.get("rain_mm", {}).get("value", 0.0)
    eff_rain = max(0.0, (rain_val - 5.0) * 0.8) if rain_val > 5.0 else 0.0

    calc_id = f"SIM-{str(req.farm_id)[:8]}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

    # ── Scenario A: KHÔNG TƯỚI (No Irrigation) ──────────────────────────
    dr_a = min(taw, max(0.0, dr_initial + etc - eff_rain))
    dep_frac_a = (dr_a / taw) if taw > 0 else 0.0
    p = 0.50
    ks_a = 1.0 if dr_a <= raw else max(0.0, (taw - dr_a) / ((1.0 - p) * taw)) if taw > raw else 0.0

    scen_a = SingleScenarioResult(
        scenario_id="A_NO_IRRIGATION",
        title="Kịch bản A — Không tưới",
        description="Không bổ sung nước tưới; diễn biến suy giảm độ ẩm đất tự nhiên qua bốc thoát hơi nước.",
        applied_water_mm=0.0,
        applied_water_liters=0.0,
        etc_mm=round(etc, 2),
        effective_rain_mm=round(eff_rain, 2),
        final_depletion_dr_mm=round(dr_a, 2),
        depletion_fraction=round(dep_frac_a, 3),
        water_stress_ks=round(ks_a, 2),
        deep_percolation_mm=0.0,
        status_label="Chịu hạn (Water Stress)" if dr_a > raw else "Chưa thiếu nước",
        status_color="rose" if dr_a > raw else "emerald",
        warning="Cây dứa có nguy cơ bị ức chế sinh trưởng do thiếu nước tầng rễ." if dr_a > raw else None,
    )

    # ── Scenario B: TƯỚI THEO KHUYẾN NGHỊ FAO-56 ────────────────────────
    # Recommend refilling depletion: Net depth = Dr
    net_b = max(0.0, dr_initial)
    gross_b = net_b / p_eff if p_eff > 0 else net_b
    liters_b = (gross_b / 1000.0 * area_m2 * 1000.0) if area_m2 else None
    dr_b = 0.0  # Refilled to field capacity
    ks_b = 1.0

    scen_b = SingleScenarioResult(
        scenario_id="B_FAO56_RECOMMENDED",
        title="Kịch bản B — Tưới theo FAO-56",
        description="Bổ sung chính xác lượng nước thiếu hụt theo khoa học để đưa độ ẩm về sức chứa ẩm đồng ruộng.",
        applied_water_mm=round(gross_b, 2),
        applied_water_liters=round(liters_b, 1) if liters_b is not None else None,
        etc_mm=round(etc, 2),
        effective_rain_mm=round(eff_rain, 2),
        final_depletion_dr_mm=0.0,
        depletion_fraction=0.0,
        water_stress_ks=1.0,
        deep_percolation_mm=0.0,
        status_label="Tối ưu sinh trưởng",
        status_color="emerald",
        warning=None,
    )

    # ── Scenario C: TƯỚI TÙY CHỈNH (Custom User Input) ──────────────────
    if req.custom_duration_minutes is not None and area_m2 and flow_rate:
        # Convert minutes to depth: volume (m3) = flow_rate (m3/h) * (min/60)
        vol_m3 = flow_rate * (req.custom_duration_minutes / 60.0)
        applied_c_gross = (vol_m3 / area_m2) * 1000.0
    elif req.custom_water_depth_mm is not None:
        applied_c_gross = req.custom_water_depth_mm
    else:
        # Default custom is 50% of recommended gross
        applied_c_gross = round(gross_b * 0.5, 2)

    net_c = applied_c_gross * p_eff
    liters_c = (applied_c_gross / 1000.0 * area_m2 * 1000.0) if area_m2 else None

    # Water balance for C
    dp_c = max(0.0, net_c - dr_initial)
    dr_c = max(0.0, dr_initial - net_c + etc - eff_rain)
    dep_frac_c = (dr_c / taw) if taw > 0 else 0.0
    ks_c = 1.0 if dr_c <= raw else max(0.0, (taw - dr_c) / ((1.0 - p) * taw)) if taw > raw else 0.0

    if dp_c > 3.0:
        c_label = "Dư thừa / Rửa trôi phân"
        c_color = "amber"
        c_warn = f"Tưới quá mức làm thất thoát {dp_c:.1f} mm nước xuống tầng sâu và rửa trôi dinh dưỡng NPK."
    elif dr_c > raw:
        c_label = "Tưới chưa đủ liều"
        c_color = "amber"
        c_warn = f"Lượng nước tưới chưa đủ bù đắp tầng nước dễ tiêu (còn thiếu {dr_c:.1f} mm)."
    else:
        c_label = "Thích hợp"
        c_color = "emerald"
        c_warn = None

    scen_c = SingleScenarioResult(
        scenario_id="C_CUSTOM",
        title="Kịch bản C — Tưới tùy chỉnh",
        description=f"Mô phỏng tác động với lượng nước cấp {applied_c_gross:.1f} mm.",
        applied_water_mm=round(applied_c_gross, 2),
        applied_water_liters=round(liters_c, 1) if liters_c is not None else None,
        etc_mm=round(etc, 2),
        effective_rain_mm=round(eff_rain, 2),
        final_depletion_dr_mm=round(dr_c, 2),
        depletion_fraction=round(dep_frac_c, 3),
        water_stress_ks=round(ks_c, 2),
        deep_percolation_mm=round(dp_c, 2),
        status_label=c_label,
        status_color=c_color,
        warning=c_warn,
    )

    comparison = IrrigationScenarioComparisonResponse(
        farm_id=req.farm_id,
        calculation_id=calc_id,
        target_date=date.today(),
        et0_mm_day=round(et0, 2),
        etc_mm_day=round(etc, 2),
        raw_mm=round(raw, 2),
        taw_mm=round(taw, 2),
        initial_dr_mm=round(dr_initial, 2),
        scenarios=[scen_a, scen_b, scen_c],
    )
    return ApiResponse(data=comparison)
