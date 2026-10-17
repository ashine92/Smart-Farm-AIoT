"""
Irrigation Service Package for FAO-56 based irrigation decision support.

This package provides:
- FAO56IrrigationService: Core calculation service wrapping pyfao56
- IrrigationDecisionService: Agronomic decision logic for irrigation recommendations
- CropParameters, SoilParameters: Parameter management with full provenance tracking
"""

from app.services.irrigation.crop_parameters import (
    CalibrationStatus,
    CropParameters,
    DataSourceType,
    IrrigationSystemParameters,
    ParameterValue,
    SoilParameters,
    get_default_md2_parameters,
)
from app.services.irrigation.decision_service import (
    DecisionStatus,
    ForecastRainfallInput,
    IrrigationDecisionService,
    IrrigationQuantity,
    IrrigationRecommendation,
    SensorObservationInput,
    UrgencyLevel,
)
from app.services.irrigation.fao56_service import (
    DailyWeatherRecord,
    FAO56CalculationOutput,
    FAO56DailyResult,
    FAO56IrrigationService,
    InsufficientSoilDataError,
    InsufficientWeatherDataError,
    ModelSimulationError,
    ValueWithProvenance,
    WeatherInputDataset,
    compute_extraterrestrial_radiation_ra,
    estimate_actual_vapor_pressure_ea,
    estimate_solar_radiation_hargreaves,
    saturation_vapor_pressure,
)

__all__ = [
    # Parameters
    "CalibrationStatus",
    "DataSourceType",
    "ParameterValue",
    "CropParameters",
    "SoilParameters",
    "IrrigationSystemParameters",
    "get_default_md2_parameters",
    # Calculation Service
    "FAO56IrrigationService",
    "DailyWeatherRecord",
    "WeatherInputDataset",
    "FAO56DailyResult",
    "FAO56CalculationOutput",
    "ValueWithProvenance",
    "InsufficientWeatherDataError",
    "InsufficientSoilDataError",
    "ModelSimulationError",
    "compute_extraterrestrial_radiation_ra",
    "estimate_solar_radiation_hargreaves",
    "saturation_vapor_pressure",
    "estimate_actual_vapor_pressure_ea",
    # Decision Service
    "IrrigationDecisionService",
    "DecisionStatus",
    "UrgencyLevel",
    "ForecastRainfallInput",
    "SensorObservationInput",
    "IrrigationQuantity",
    "IrrigationRecommendation",
]
