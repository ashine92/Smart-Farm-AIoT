"""
Pydantic schemas for FAO-56 Irrigation Decision Support.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class IrrigationAnalyzeRequest(BaseModel):
    """Request schema for irrigation need analysis."""
    farm_id: Optional[UUID] = Field(None, description="Farm identifier")
    plot_id: Optional[str] = Field("MD2_ZONE_01", description="Plot or zone identifier")
    target_date: Optional[date] = Field(None, description="Analysis date (defaults to today)")
    include_forecast: bool = Field(True, description="Whether to evaluate weather forecast")
    irrigated_area_m2: Optional[float] = Field(None, gt=0, description="Plot area in m² override")
    flow_rate_m3_h: Optional[float] = Field(None, gt=0, description="Pump flow rate in m³/h override")
    simulation_days: int = Field(7, ge=1, le=30, description="Historical weather lookback days for water balance")


class DailyWeatherInputSchema(BaseModel):
    """Schema for a single day of weather input."""
    date: date
    tmax_c: float = Field(..., description="Maximum temperature (°C)")
    tmin_c: float = Field(..., description="Minimum temperature (°C)")
    rhmax_pct: Optional[float] = Field(None, ge=0, le=100, description="Maximum relative humidity (%)")
    rhmin_pct: Optional[float] = Field(None, ge=0, le=100, description="Minimum relative humidity (%)")
    rhmean_pct: Optional[float] = Field(None, ge=0, le=100, description="Mean relative humidity (%)")
    wind_speed_m_s: Optional[float] = Field(2.0, ge=0, description="Wind speed at 2m (m/s)")
    solar_radiation_mj_m2: Optional[float] = Field(None, ge=0, description="Solar radiation (MJ/m²/day)")
    rain_mm: float = Field(0.0, ge=0, description="Rainfall depth (mm)")
    irrigation_mm: float = Field(0.0, ge=0, description="Irrigation depth applied (mm)")


class IrrigationSimulationRequest(BaseModel):
    """Request schema for direct custom simulation run."""
    latitude: float = Field(..., ge=-90, le=90, description="Latitude in decimal degrees")
    elevation_m: float = Field(10.0, ge=0, description="Elevation in meters")
    records: List[DailyWeatherInputSchema] = Field(..., min_length=1, description="Daily weather sequence")
    irrigated_area_m2: Optional[float] = Field(None, gt=0)
    flow_rate_m3_h: Optional[float] = Field(None, gt=0)
    forecast_rain_mm: float = Field(0.0, ge=0)
    forecast_rain_probability_pct: float = Field(0.0, ge=0, le=100)
    soil_moisture_vwc_pct: Optional[float] = Field(None, ge=0, le=100)


class ValueWithProvenanceSchema(BaseModel):
    """Tagged numerical value with measurement or computation provenance."""
    value: float
    unit: str
    source_type: str
    description: str = ""
    uncertainty_note: Optional[str] = None


class IrrigationQuantitySchema(BaseModel):
    """Quantified water requirement."""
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


class IrrigationRecommendationResponse(BaseModel):
    """Complete recommendation response."""
    decision_status: str
    urgency: str
    rationale_vi: str
    rationale_en: str
    target_date: date
    root_zone_depletion_mm: float
    readily_available_water_mm: float
    total_available_water_mm: float
    depletion_fraction: float
    water_stress_coefficient_ks: float
    irrigation_quantity: Optional[IrrigationQuantitySchema] = None
    forecast_rain_mm: float = 0.0
    rain_postpone_applied: bool = False
    sensor_conflict_detected: bool = False
    sensor_notes: Optional[str] = None
    calibration_status: str
    data_quality_score: float
    warnings: List[str] = []
    action_items: List[str] = []


class FAO56DailyResultSchema(BaseModel):
    """Single-day simulation result."""
    date: date
    year: int
    doy: int
    et0_mm_day: ValueWithProvenanceSchema
    etc_mm_day: ValueWithProvenanceSchema
    eta_mm_day: ValueWithProvenanceSchema
    taw_mm: ValueWithProvenanceSchema
    raw_mm: ValueWithProvenanceSchema
    dr_mm: ValueWithProvenanceSchema
    depletion_fraction: ValueWithProvenanceSchema
    ks: ValueWithProvenanceSchema
    rain_mm: ValueWithProvenanceSchema
    irrigation_mm: ValueWithProvenanceSchema
    deep_percolation_mm: ValueWithProvenanceSchema
    root_depth_m: ValueWithProvenanceSchema


class IrrigationAnalysisResponse(BaseModel):
    """Full response containing both calculation results and agronomic recommendation."""
    plot_id: str
    farm_id: Optional[str] = None
    status: str
    recommendation: IrrigationRecommendationResponse
    latest_daily_result: Optional[FAO56DailyResultSchema] = None
    assumptions: List[str] = []
    warnings: List[str] = []
    data_quality_score: float
    calibration_status: str
    model_version: str = "pyfao56-1.4.3"
    timestamp: str


class CropParametersResponse(BaseModel):
    """Schema for MD2 parameters retrieval."""
    crop_name: str
    cultivar: str
    overall_calibration_status: str
    parameters: Dict[str, Any]
    soil_parameters: Dict[str, Any]
    limitations: List[str]
