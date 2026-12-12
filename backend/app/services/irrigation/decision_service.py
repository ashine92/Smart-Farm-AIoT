"""
Irrigation Decision Support Service.

Translates scientific outputs from FAO56IrrigationService and IoT/weather conditions
into actionable agronomic recommendations for MD2 pineapple.

IMPORTANT SAFETY GUARDRAILS:
1. This service DOES NOT directly actuate pumps or hardware.
2. Recommendations are advisory and require farmer/operator review.
3. MD2 pineapple parameters are currently literature-based (UNCALIBRATED);
   decision outputs reflect this limitation explicitly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from app.services.irrigation.crop_parameters import (
    CalibrationStatus,
    DataSourceType,
    IrrigationSystemParameters,
)
from app.services.irrigation.fao56_service import (
    FAO56CalculationOutput,
    FAO56DailyResult,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Decision Status Enums
# ---------------------------------------------------------------------------
class DecisionStatus(str, Enum):
    """Agronomic recommendation status."""
    NO_IRRIGATION_NEEDED = "NO_IRRIGATION_NEEDED"
    IRRIGATION_RECOMMENDED = "IRRIGATION_RECOMMENDED"
    POSSIBLE_WATER_STRESS = "POSSIBLE_WATER_STRESS"
    POSSIBLE_EXCESS_WATER = "POSSIBLE_EXCESS_WATER"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    MODEL_UNCALIBRATED = "MODEL_UNCALIBRATED"
    SENSOR_CONFLICT = "SENSOR_CONFLICT"
    MODEL_ERROR = "MODEL_ERROR"


class UrgencyLevel(str, Enum):
    """Urgency level for irrigation action."""
    NONE = "NONE"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


# ---------------------------------------------------------------------------
# Input / Output Data Models
# ---------------------------------------------------------------------------
@dataclass
class ForecastRainfallInput:
    """Forecast rainfall data for irrigation scheduling."""
    forecast_days: int = 2
    total_rain_forecast_mm: float = 0.0
    rain_probability_pct: float = 0.0
    forecast_source: str = "OpenWeatherMap"
    is_simulated: bool = False
    rain_next_24h_mm: Optional[float] = None
    rain_next_48h_mm: Optional[float] = None
    probability_pct: Optional[float] = None

    def __post_init__(self):
        if self.rain_next_48h_mm is not None and self.total_rain_forecast_mm == 0.0:
            self.total_rain_forecast_mm = float(self.rain_next_48h_mm)
        if self.probability_pct is not None and self.rain_probability_pct == 0.0:
            self.rain_probability_pct = float(self.probability_pct)



@dataclass
class SensorObservationInput:
    """Observed in-situ sensor data for validation/conflict check."""
    soil_moisture_vwc_pct: Optional[float] = None  # Volumetric Water Content % (0-100)
    soil_water_tension_kpa: Optional[float] = None
    sensor_depth_cm: Optional[float] = None
    sensor_status: str = "ONLINE"  # ONLINE, OFFLINE, ANOMALOUS
    observed_at: Optional[datetime] = None
    device_id: Optional[str] = None


@dataclass
class IrrigationQuantity:
    """Quantified irrigation volume and duration."""
    net_depth_mm: float
    gross_depth_mm: float
    application_efficiency: float
    irrigated_area_m2: Optional[float] = None
    volume_m3: Optional[float] = None
    volume_liters: Optional[float] = None
    flow_rate_m3_h: Optional[float] = None
    duration_hours: Optional[float] = None
    duration_minutes: Optional[float] = None
    duration_calculation_note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "net_depth_mm": round(self.net_depth_mm, 2),
            "gross_depth_mm": round(self.gross_depth_mm, 2),
            "application_efficiency": self.application_efficiency,
            "irrigated_area_m2": self.irrigated_area_m2,
            "volume_m3": round(self.volume_m3, 3) if self.volume_m3 is not None else None,
            "volume_liters": round(self.volume_liters, 1) if self.volume_liters is not None else None,
            "flow_rate_m3_h": self.flow_rate_m3_h,
            "duration_hours": round(self.duration_hours, 2) if self.duration_hours is not None else None,
            "duration_minutes": round(self.duration_minutes, 1) if self.duration_minutes is not None else None,
            "duration_calculation_note": self.duration_calculation_note,
        }


@dataclass
class IrrigationRecommendation:
    """Structured irrigation decision result."""
    decision_status: DecisionStatus
    urgency: UrgencyLevel
    rationale_vi: str
    rationale_en: str
    target_date: date
    root_zone_depletion_mm: float
    readily_available_water_mm: float
    total_available_water_mm: float
    depletion_fraction: float
    water_stress_coefficient_ks: float
    irrigation_quantity: Optional[IrrigationQuantity] = None
    forecast_rain_mm: float = 0.0
    rain_postpone_applied: bool = False
    sensor_conflict_detected: bool = False
    sensor_notes: Optional[str] = None
    calibration_status: str = "UNCALIBRATED"
    data_quality_score: float = 1.0
    warnings: List[str] = field(default_factory=list)
    action_items: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "decision_status": self.decision_status.value,
            "urgency": self.urgency.value,
            "rationale_vi": self.rationale_vi,
            "rationale_en": self.rationale_en,
            "target_date": str(self.target_date),
            "root_zone_depletion_mm": round(self.root_zone_depletion_mm, 2),
            "readily_available_water_mm": round(self.readily_available_water_mm, 2),
            "total_available_water_mm": round(self.total_available_water_mm, 2),
            "depletion_fraction": round(self.depletion_fraction, 3),
            "water_stress_coefficient_ks": round(self.water_stress_coefficient_ks, 3),
            "irrigation_quantity": self.irrigation_quantity.to_dict() if self.irrigation_quantity else None,
            "forecast_rain_mm": round(self.forecast_rain_mm, 2),
            "rain_postpone_applied": self.rain_postpone_applied,
            "sensor_conflict_detected": self.sensor_conflict_detected,
            "sensor_notes": self.sensor_notes,
            "calibration_status": self.calibration_status,
            "data_quality_score": round(self.data_quality_score, 2),
            "warnings": self.warnings,
            "action_items": self.action_items,
        }


# ---------------------------------------------------------------------------
# Decision Logic Service
# ---------------------------------------------------------------------------
class IrrigationDecisionService:
    """Decision logic layer connecting FAO-56 scientific outputs to farmer guidance."""

    def __init__(
        self,
        forecast_rain_threshold_mm: float = 8.0,
        rain_probability_threshold_pct: float = 60.0,
        sensor_conflict_threshold_pct: float = 12.0,  # 12% VWC discrepancy
    ):
        self.forecast_rain_threshold_mm = forecast_rain_threshold_mm
        self.rain_probability_threshold_pct = rain_probability_threshold_pct
        self.sensor_conflict_threshold_pct = sensor_conflict_threshold_pct

    def evaluate(
        self,
        fao56_output: FAO56CalculationOutput,
        system_params: Optional[IrrigationSystemParameters] = None,
        forecast: Optional[ForecastRainfallInput] = None,
        sensor: Optional[SensorObservationInput] = None,
        theta_fc: float = 0.30,
        theta_wp: float = 0.15,
    ) -> IrrigationRecommendation:
        """Evaluate irrigation need for the latest simulation date.

        Parameters
        ----------
        fao56_output : FAO56CalculationOutput
            Output from FAO56IrrigationService.
        system_params : IrrigationSystemParameters, optional
            System specs (efficiency, flow rate, area).
        forecast : ForecastRainfallInput, optional
            Upcoming rainfall forecast.
        sensor : SensorObservationInput, optional
            Soil moisture telemetry reading.
        theta_fc : float
            Soil field capacity (volumetric fraction).
        theta_wp : float
            Soil wilting point (volumetric fraction).

        Returns
        -------
        IrrigationRecommendation
            Comprehensive recommendation with quantities and rationale.
        """
        if system_params is None:
            system_params = IrrigationSystemParameters()

        warnings: List[str] = list(fao56_output.warnings)
        action_items: List[str] = []

        # Check for model calculation errors
        if fao56_output.status == "ERROR" or not fao56_output.daily_results:
            return IrrigationRecommendation(
                decision_status=DecisionStatus.MODEL_ERROR,
                urgency=UrgencyLevel.NONE,
                rationale_vi="Mô hình FAO-56 không thể tính toán cân bằng nước do thiếu dữ liệu hoặc lỗi tham số.",
                rationale_en="FAO-56 model cannot compute soil water balance due to missing data or invalid parameters.",
                target_date=date.today(),
                root_zone_depletion_mm=0.0,
                readily_available_water_mm=0.0,
                total_available_water_mm=0.0,
                depletion_fraction=0.0,
                water_stress_coefficient_ks=1.0,
                calibration_status=fao56_output.parameter_calibration_status,
                data_quality_score=0.0,
                warnings=warnings,
                action_items=["Kiểm tra lại dữ liệu khí tượng và cấu hình đất."],
            )

        latest: FAO56DailyResult = fao56_output.latest_result or fao56_output.daily_results[-1]
        target_date = latest.date
        dr = latest.dr_mm.value
        raw = latest.raw_mm.value
        taw = latest.taw_mm.value
        ks = latest.ks.value
        depletion_fraction = latest.depletion_fraction.value
        calib_status = fao56_output.parameter_calibration_status

        if fao56_output.irrigation_history_complete is False:
            return IrrigationRecommendation(
                decision_status=DecisionStatus.INSUFFICIENT_DATA, urgency=UrgencyLevel.NONE,
                rationale_vi='Chưa đủ lịch sử lượng tưới hoặc hiệu suất áp dụng. Cân bằng nước đang là kịch bản phần dữ liệu đã xác định; chưa thể kết luận cần hay không cần tưới.',
                rationale_en='Incomplete irrigation history: known-portion scenario only; no definitive irrigation recommendation.',
                target_date=target_date, root_zone_depletion_mm=dr, readily_available_water_mm=raw,
                total_available_water_mm=taw, depletion_fraction=depletion_fraction, water_stress_coefficient_ks=ks,
                calibration_status=calib_status, data_quality_score=fao56_output.data_quality_score,
                warnings=warnings, action_items=['Kiểm tra mapping khu tưới, lưu lượng hiệu chuẩn, hiệu suất và khoảng mất telemetry.'])

        # 1. Sensor check & conflict detection
        sensor_conflict = False
        sensor_notes: Optional[str] = None
        if sensor is not None and (sensor.soil_moisture_vwc_pct is not None or sensor.sensor_status in {'OFFLINE','ANOMALOUS','UNIT_UNVERIFIED'}):
            if sensor.sensor_status == 'UNIT_UNVERIFIED':
                warnings.append('Chưa có hiệu chuẩn độ ẩm cảm biến sang VWC; không so sánh trực tiếp với trữ lượng vùng rễ.')
                sensor_notes='Raw soil moisture; calibration/VWC basis unverified; excluded from model conflict calculation.'
            elif sensor.sensor_status == "OFFLINE":
                warnings.append("Cảm biến độ ẩm đất đang ngoại tuyến; quyết định dựa hoàn toàn vào mô hình FAO-56.")
                sensor_notes = "Sensor OFFLINE; relying exclusively on water balance model."
            elif sensor.sensor_status == "ANOMALOUS":
                warnings.append("Cảm biến độ ẩm đất gửi giá trị bất thường; bỏ qua giá trị cảm biến.")
                sensor_notes = "Sensor ANOMALOUS; discarded from decision logic."
            else:
                # Compare sensor VWC with model equivalent VWC
                # Model VWC approx = theta_fc - (Dr / (1000 * Zr))
                zr = latest.root_depth_m.value
                model_vwc_fraction = theta_fc - (dr / (1000.0 * zr)) if zr > 0 else theta_fc
                model_vwc_pct = max(0.0, min(100.0, model_vwc_fraction * 100.0))
                sensor_vwc_pct = sensor.soil_moisture_vwc_pct

                discrepancy = abs(sensor_vwc_pct - model_vwc_pct)
                sensor_notes = (
                    f"Cảm biến đo: {sensor_vwc_pct:.1f}% VWC. Mô hình ước tính: {model_vwc_pct:.1f}% VWC "
                    f"(Độ lệch: {discrepancy:.1f}%)."
                )

                if discrepancy > self.sensor_conflict_threshold_pct:
                    sensor_conflict = True
                    warnings.append(
                        f"Phát hiện mâu thuẫn giữa cảm biến ({sensor_vwc_pct:.1f}%) và mô hình ({model_vwc_pct:.1f}%). "
                        "Cần kiểm tra độ ngập ẩm cục bộ, rò rỉ béc tưới hoặc vị trí cắm que đo."
                    )

        # 2. Forecast rain check
        forecast_rain_mm = 0.0
        rain_postpone_applied = False
        if forecast is not None and forecast.total_rain_forecast_mm > 0.0:
            forecast_rain_mm = forecast.total_rain_forecast_mm
            # If rain probability is high and expected rain covers at least 50% of deficit or >= threshold
            if (
                forecast.rain_probability_pct >= self.rain_probability_threshold_pct
                and forecast_rain_mm >= self.forecast_rain_threshold_mm
            ):
                rain_postpone_applied = True

        # 3. Decision Evaluation
        # Default decision branch
        if dr <= 0.0:
            status = DecisionStatus.POSSIBLE_EXCESS_WATER
            urgency = UrgencyLevel.NONE
            rat_vi = (
                f"Độ ẩm đất đang bão hòa hoặc đạt sức chứa ẩm đồng ruộng (Dr = {dr:.1f} mm). "
                "Không cần tưới; đề phòng ngập úng rễ nếu mưa kéo dài."
            )
            rat_en = (
                f"Soil is at or above field capacity (Dr = {dr:.1f} mm). "
                "No irrigation needed; monitor drainage to prevent root rot."
            )
            action_items.append("Tắt hệ thống tưới.")
            action_items.append("Kiểm tra rãnh thoát nước nếu có mưa to.")

        elif ks < 0.95 and dr > raw:
            # Plant is under water stress
            if rain_postpone_applied and forecast_rain_mm >= dr:
                status = DecisionStatus.NO_IRRIGATION_NEEDED
                urgency = UrgencyLevel.LOW
                rat_vi = (
                    f"Cây dứa bắt đầu chịu hạn (Dr = {dr:.1f} mm > RAW = {raw:.1f} mm, Ks = {ks:.2f}), "
                    f"nhưng dự báo có mưa {forecast_rain_mm:.1f} mm trong {forecast.forecast_days} ngày tới. "
                    "Khuyến nghị tạm hoãn tưới để tận dụng nước mưa."
                )
                rat_en = (
                    f"Water stress detected (Dr = {dr:.1f} mm > RAW = {raw:.1f} mm, Ks = {ks:.2f}), "
                    f"but upcoming rain ({forecast_rain_mm:.1f} mm) is forecasted. Irrigation postponed."
                )
                action_items.append(f"Theo dõi thực tế lượng mưa {forecast.forecast_days} ngày tới.")
            else:
                status = DecisionStatus.POSSIBLE_WATER_STRESS
                urgency = UrgencyLevel.HIGH if ks < 0.8 else UrgencyLevel.MEDIUM
                rat_vi = (
                    f"Cây dứa MD2 đang chịu hạn (Ks = {ks:.2f} < 1.0; suy giảm độ ẩm Dr = {dr:.1f} mm vượt ngưỡng RAW = {raw:.1f} mm). "
                    "Cần bổ sung nước tưới để tránh suy giảm sinh trưởng và phát triển chồi/quả."
                )
                rat_en = (
                    f"Water stress active (Ks = {ks:.2f} < 1.0; depletion Dr = {dr:.1f} mm exceeds RAW = {raw:.1f} mm). "
                    "Immediate irrigation recommended to protect vegetative growth and fruit sizing."
                )
                action_items.append("Kích hoạt lịch tưới theo lưu lượng khuyến nghị.")

        elif dr >= raw:
            # Readily available water depleted, time to irrigate
            if rain_postpone_applied:
                status = DecisionStatus.NO_IRRIGATION_NEEDED
                urgency = UrgencyLevel.LOW
                rat_vi = (
                    f"Độ ẩm đất đã cạn kiệt tầng nước dễ tiêu (Dr = {dr:.1f} mm >= RAW = {raw:.1f} mm), "
                    f"tuy nhiên dự báo có mưa {forecast_rain_mm:.1f} mm với xác suất {forecast.rain_probability_pct:.0f}%. "
                    "Tạm hoãn tưới để tránh thừa nước."
                )
                rat_en = (
                    f"Readily available water depleted (Dr = {dr:.1f} mm >= RAW = {raw:.1f} mm), "
                    f"but {forecast_rain_mm:.1f} mm rain is forecasted with {forecast.rain_probability_pct:.0f}% chance. "
                    "Postponing irrigation."
                )
                action_items.append("Kiểm tra lại độ ẩm sau khi hết đợt mưa.")
            else:
                status = DecisionStatus.IRRIGATION_RECOMMENDED
                urgency = UrgencyLevel.MEDIUM
                rat_vi = (
                    f"Độ ẩm đất đã đạt ngưỡng cần tưới (Dr = {dr:.1f} mm >= RAW = {raw:.1f} mm, TAW = {taw:.1f} mm). "
                    "Khuyến nghị tưới bổ sung để đưa độ ẩm về mức tối ưu (Sức chứa ẩm đồng ruộng)."
                )
                rat_en = (
                    f"Soil moisture depletion reached management trigger (Dr = {dr:.1f} mm >= RAW = {raw:.1f} mm). "
                    "Irrigation recommended to refill the root zone to field capacity."
                )
                action_items.append("Chuẩn bị hệ thống tưới theo liều lượng khuyến nghị.")

        else:
            # dr < raw and dr > 0
            status = DecisionStatus.NO_IRRIGATION_NEEDED
            urgency = UrgencyLevel.NONE
            rat_vi = (
                f"Độ ẩm đất vẫn nằm trong vùng nước dễ tiêu (Dr = {dr:.1f} mm < RAW = {raw:.1f} mm). "
                f"Cây dứa MD2 hấp thụ nước bình thường, không bị stress (Ks = {ks:.2f}). Chưa cần tưới."
            )
            rat_en = (
                f"Root zone water depletion is within readily available storage (Dr = {dr:.1f} mm < RAW = {raw:.1f} mm). "
                f"Pineapple transpiration is uninhibited (Ks = {ks:.2f}). No irrigation needed."
            )
            action_items.append("Duy trì giám sát định kỳ.")

        # Sensor conflict override if dramatic
        if sensor_conflict:
            # Keep primary agronomic status but add warning and sensor status note
            warnings.append(
                "Trạng thái SENSOR_CONFLICT được ghi nhận. Khuyến nghị kiểm tra thực địa trước khi can thiệp."
            )

        # 4. Irrigation Quantity Calculation
        if rain_postpone_applied and forecast and 'dự báo' not in rat_vi.lower():
            rat_vi+=f' Dự báo mô hình có {forecast_rain_mm:.1f} mm trong {forecast.forecast_days} ngày; đây là thông tin dự báo để theo dõi/hoãn tưới, chưa phải lượng mưa đã quan trắc tại ruộng.'
        irrigation_quantity: Optional[IrrigationQuantity] = None
        if status in [DecisionStatus.IRRIGATION_RECOMMENDED, DecisionStatus.POSSIBLE_WATER_STRESS]:
            eff = system_params.efficiency.value
            net_depth = max(0.0, dr)
            gross_depth = net_depth / eff if eff > 0 else net_depth

            area = system_params.irrigated_area_m2
            flow_rate = system_params.flow_rate_m3_per_hour

            volume_m3 = None
            volume_l = None
            duration_h = None
            duration_min = None
            duration_note = None

            if area is not None and area > 0:
                volume_m3 = (gross_depth / 1000.0) * area
                volume_l = volume_m3 * 1000.0

                if flow_rate is not None and flow_rate > 0:
                    duration_h = volume_m3 / flow_rate
                    duration_min = duration_h * 60.0
                else:
                    duration_note = "Chưa cấu hình lưu lượng máy bơm/hệ thống béc (flow_rate_m3_h); không thể tính thời gian bật bơm."
            else:
                duration_note = "Chưa cấu hình diện tích lô canh tác (irrigated_area_m2); chỉ tính được độ sâu nước tưới (mm)."

            irrigation_quantity = IrrigationQuantity(
                net_depth_mm=net_depth,
                gross_depth_mm=gross_depth,
                application_efficiency=eff,
                irrigated_area_m2=area,
                volume_m3=volume_m3,
                volume_liters=volume_l,
                flow_rate_m3_h=flow_rate,
                duration_hours=duration_h,
                duration_minutes=duration_min,
                duration_calculation_note=duration_note,
            )

        if calib_status not in {'CALIBRATED','VALIDATED','FIELD_MEASURED'}:
            rat_vi='Theo mô hình với tham số chưa hiệu chuẩn thực địa: '+rat_vi+' Đây chưa phải xác nhận tình trạng cây/đất thực tế.'
        return IrrigationRecommendation(
            decision_status=status,
            urgency=urgency,
            rationale_vi=rat_vi,
            rationale_en=rat_en,
            target_date=target_date,
            root_zone_depletion_mm=dr,
            readily_available_water_mm=raw,
            total_available_water_mm=taw,
            depletion_fraction=depletion_fraction,
            water_stress_coefficient_ks=ks,
            irrigation_quantity=irrigation_quantity,
            forecast_rain_mm=forecast_rain_mm,
            rain_postpone_applied=rain_postpone_applied,
            sensor_conflict_detected=sensor_conflict,
            sensor_notes=sensor_notes,
            calibration_status=calib_status,
            data_quality_score=fao56_output.data_quality_score,
            warnings=warnings,
            action_items=action_items,
        )
