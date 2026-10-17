# Phase 5 – Data Contract & Schema Specifications

**Date:** 2026-10-16  
**Status:** COMPLETED  
**Standard:** JSON Schema / Pydantic v2  

---

## 1. Overview

This document specifies the exact request and response schemas, enumerations, units of measurement, and error contracts for the FAO-56 Irrigation Decision Support Tool.

---

## 2. Enums and Standard Codes

### 2.1 DecisionStatus
| Status Code | Meaning |
|---|---|
| `NO_IRRIGATION_NEEDED` | Root-zone depletion $Dr < RAW$. Soil water is sufficient for normal transpiration. |
| `IRRIGATION_RECOMMENDED` | Depletion $Dr \ge RAW$. Readily available water is depleted; refill needed. |
| `POSSIBLE_WATER_STRESS` | $Dr > RAW$ and $K_s < 0.95$. Crop transpiration is inhibited by drought stress. |
| `POSSIBLE_EXCESS_WATER` | $Dr \le 0.0$. Root zone is at or above field capacity; risk of waterlogging. |
| `INSUFFICIENT_DATA` | Required meteorological or soil parameters are missing. |
| `MODEL_UNCALIBRATED` | Parameters are uncalibrated and uncertainty is too high for confident advice. |
| `SENSOR_CONFLICT` | Discrepancy between in-situ sensor VWC and simulated water balance exceeds threshold. |
| `MODEL_ERROR` | pyfao56 numerical failure or non-physical state detected. |

### 2.2 UrgencyLevel
- `NONE`: No action required.
- `LOW`: Monitor conditions or postpone due to forecast rain.
- `MEDIUM`: Schedule irrigation within 24-48 hours.
- `HIGH`: Schedule irrigation immediately to prevent yield loss.
- `CRITICAL`: Severe water stress; immediate intervention needed.

### 2.3 DataSourceType (Provenance Tag)
- `MEASURED`: Physical sensor reading (in-situ).
- `API`: Live data from external API (OpenWeatherMap).
- `COMPUTED`: Calculated via FAO-56 deterministic equations.
- `FORECAST`: Numerical weather prediction model forecast.
- `ESTIMATED`: Scientifically estimated via surrogate formula (e.g. Hargreaves Srad).
- `SIMULATED`: Synthetic baseline used when external data sources are unavailable.

### 2.4 CalibrationStatus
- `LITERATURE_REFERENCE`: Sourced from published FAO-56 tables or agronomic literature.
- `ASSUMED`: Unmeasured estimate (e.g., generic tropical loam soil).
- `FIELD_MEASURED`: Directly measured at the specific farm site.
- `CALIBRATED`: Adjusted via parameter optimization on local experimental datasets.
- `VALIDATED`: Verified against independent field-measured soil water balance data.

---

## 3. MCP Tool Interface Contract: `irrigation.analyze_need`

### 3.1 Input Arguments
```json
{
  "farm_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "plot_id": "MD2_ZONE_01",
  "date": "2026-10-16",
  "include_forecast": true,
  "irrigated_area_m2": 1000.0,
  "flow_rate_m3_h": 5.0,
  "simulated_days": 7
}
```

| Parameter | Type | Required | Default | Unit | Description |
|---|---|---|---|---|---|
| `farm_id` | string (UUID) | No | User's farm | - | Farm ID to fetch coordinates and area |
| `plot_id` | string | No | `"MD2_ZONE_01"` | - | Plot identifier |
| `date` | string (YYYY-MM-DD) | No | Today | - | Target evaluation date |
| `include_forecast` | boolean | No | `true` | - | Whether to check upcoming rain |
| `irrigated_area_m2` | number | No | Farm area | $m^2$ | Wetted plot surface area |
| `flow_rate_m3_h` | number | No | `null` | $m^3/h$ | Pump flow rate for duration calculation |
| `simulated_days` | integer | No | `7` | days | Lookback window for water balance |

### 3.2 Output Schema
```json
{
  "plot_id": "MD2_ZONE_01",
  "farm_id": "3fa85f64-5717-4562-b3fc-2c963f66afa6",
  "farm_name": "Nông trại dứa MD2",
  "target_date": "2026-10-16",
  "weather_data_source": "OPENWEATHERMAP_API",
  "model_version": "pyfao56-1.4.3",
  "calibration_status": "LITERATURE_REFERENCE",
  "data_quality_score": 0.85,
  "recommendation": {
    "decision_status": "IRRIGATION_RECOMMENDED",
    "urgency": "MEDIUM",
    "rationale_vi": "Độ ẩm đất đã đạt ngưỡng cần tưới (Dr = 23.5 mm >= RAW = 22.5 mm). Khuyến nghị tưới bổ sung.",
    "rationale_en": "Soil moisture depletion reached management trigger (Dr = 23.5 mm >= RAW = 22.5 mm).",
    "target_date": "2026-10-16",
    "root_zone_depletion_mm": 23.5,
    "readily_available_water_mm": 22.5,
    "total_available_water_mm": 45.0,
    "depletion_fraction": 0.522,
    "water_stress_coefficient_ks": 0.98,
    "irrigation_quantity": {
      "net_depth_mm": 23.5,
      "gross_depth_mm": 27.65,
      "application_efficiency": 0.85,
      "irrigated_area_m2": 1000.0,
      "volume_m3": 27.65,
      "volume_liters": 27650.0,
      "flow_rate_m3_h": 5.0,
      "duration_hours": 5.53,
      "duration_minutes": 331.8,
      "duration_calculation_note": null
    },
    "forecast_rain_mm": 2.0,
    "rain_postpone_applied": false,
    "sensor_conflict_detected": false,
    "sensor_notes": "Cảm biến đo: 21.4% VWC. Mô hình ước tính: 22.1% VWC.",
    "calibration_status": "LITERATURE_REFERENCE",
    "data_quality_score": 0.85,
    "warnings": [
      "Crop parameters have calibration status 'LITERATURE_REFERENCE'."
    ],
    "action_items": [
      "Chuẩn bị hệ thống tưới theo liều lượng khuyến nghị."
    ]
  },
  "latest_daily_water_balance": {
    "date": "2026-10-16",
    "year": 2026,
    "doy": 289,
    "et0_mm_day": {"value": 4.42, "unit": "mm/day", "source_type": "ESTIMATED"},
    "etc_mm_day": {"value": 1.33, "unit": "mm/day", "source_type": "COMPUTED"},
    "eta_mm_day": {"value": 1.31, "unit": "mm/day", "source_type": "COMPUTED"},
    "taw_mm": {"value": 45.0, "unit": "mm", "source_type": "COMPUTED"},
    "raw_mm": {"value": 22.5, "unit": "mm", "source_type": "COMPUTED"},
    "dr_mm": {"value": 23.5, "unit": "mm", "source_type": "COMPUTED"},
    "depletion_fraction": {"value": 0.522, "unit": "-", "source_type": "COMPUTED"},
    "ks": {"value": 0.98, "unit": "-", "source_type": "COMPUTED"},
    "rain_mm": {"value": 0.0, "unit": "mm", "source_type": "MEASURED"},
    "irrigation_mm": {"value": 0.0, "unit": "mm", "source_type": "MEASURED"},
    "deep_percolation_mm": {"value": 0.0, "unit": "mm", "source_type": "COMPUTED"},
    "root_depth_m": {"value": 0.30, "unit": "m", "source_type": "COMPUTED"}
  },
  "scientific_disclaimer": "KẾT QUẢ MÔ HÌNH KHOA HỌC FAO-56 ĐƯỢC CUNG CẤP CHO MỤC ĐÍCH HỖ TRỢ RA QUYẾT ĐỊNH..."
}
```

---

## 4. REST API Endpoint Specifications

1. `POST /api/v1/irrigation/analyze`
   - **Request:** `IrrigationAnalyzeRequest`
   - **Response:** `IrrigationAnalysisResponse`
2. `POST /api/v1/irrigation/simulate`
   - **Request:** `IrrigationSimulationRequest`
   - **Response:** Detailed daily time-series array + summary recommendation
3. `GET /api/v1/irrigation/parameters/md2`
   - **Response:** Full dictionary of $K_c$, $K_{cb}$, stages, soil properties, and literature sources
4. `GET /api/v1/irrigation/history/{farm_id}`
   - **Response:** Historical water balance simulation series
