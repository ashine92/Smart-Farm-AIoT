# Standardized Tool Contracts & API Reference

All agent tools in the system implement the universal `StandardizedToolResult` contract, providing typed inputs, typed outputs, provenance metadata, and explicit error taxonomy.

---

## 1. Universal Tool Result Contract

```json
{
  "status": "success | partial_success | invalid_input | missing_data | unavailable | timeout | unauthorized | execution_error",
  "data": {
    "key": "value"
  },
  "error": "Error description string or null",
  "metadata": {
    "source": "thingsboard_telemetry | open_meteo | fao56_engine | qdrant | iot_controller",
    "timestamp": "2026-10-16T10:00:00Z",
    "quality": "validated | estimated | unverified | raw",
    "trace_id": "uuid-v4",
    "notes": "Agronomic context or calibration caveats"
  }
}
```

### Tool Status Taxonomy

| Status | Code Meaning | Recovery / Fallback Behavior |
|---|---|---|
| `success` | Operation completed normally with verified data | Proceed to response synthesis |
| `partial_success` | Primary operation completed but some non-critical fields estimated or pending confirmation | Warn user in output and proceed |
| `invalid_input` | Parameter validation failed (e.g. negative temperature in Kelvin, missing plot ID) | Prompt user for valid parameters |
| `missing_data` | Upstream returned empty dataset (e.g. no sensor readings in last 24h) | Fallback to weather/FAO-56 model with explicit notice |
| `unavailable` | Upstream service or DB is offline | Graceful degradation, explain connectivity issue |
| `timeout` | Upstream HTTP/MQTT request exceeded deadline (5000ms) | Controlled exit without crashing or hanging |
| `unauthorized` | Action blocked by safety interlock or lacking human confirmation | Explain safety rule violation |
| `execution_error` | Uncaught internal python exception | Log traceback, return friendly error notice |

---

## 2. Tool Classification & Catalog

| Tool Name | Python Path | Operation Type | Side Effects | Timeout |
|---|---|---|---|---|
| `fao56_tool.calculate_crop_water_balance` | `app.tools.fao56_tool.FAO56Tool` | Compute | No (Read-Only) | 3000ms |
| `fao56_tool.calculate_reference_eto` | `app.tools.fao56_tool.FAO56Tool` | Compute | No (Read-Only) | 1000ms |
| `sensor_tool.get_latest_telemetry` | `app.tools.sensor_tool.SensorTool` | Query | No (Read-Only) | 5000ms |
| `weather_tool.get_current_weather` | `app.tools.weather_tool.WeatherTool` | Query | No (Read-Only) | 5000ms |
| `weather_tool.get_forecast` | `app.tools.weather_tool.WeatherTool` | Query | No (Read-Only) | 5000ms |
| `rag_tool.search_knowledge` | `app.tools.rag_tool.RAGTool` | Query | No (Read-Only) | 4000ms |
| `iot_control_tool.request_device_control` | `app.tools.iot_control_tool.IoTControlTool` | Actuation | **YES (Physical)** | 5000ms |
| `iot_control_tool.confirm_and_execute_control`| `app.tools.iot_control_tool.IoTControlTool` | Actuation | **YES (Physical)** | 5000ms |

---

## 3. Tool Specifications

### 3.1. FAO-56 Crop Water Balance Tool
- **Inputs:**
  - `weather_records` (List[Dict]): Daily weather records (tmax, tmin, rh, wind, solar radiation, rain).
  - `target_date` (date): Date of evaluation.
  - `soil_moisture_vwc_pct` (Optional[float]): Real-time telemetry moisture reading for cross-validation.
  - `forecast_rain_48h_mm` (float): Upcoming forecasted rainfall.
- **Outputs (`data` object):**
  - `decision_status`: `NO_IRRIGATION_NEEDED` | `IRRIGATION_RECOMMENDED` | `POSSIBLE_WATER_STRESS` | `POSSIBLE_EXCESS_WATER`.
  - `root_zone_depletion_mm` ($D_r$): Depleted soil water in millimeters.
  - `readily_available_water_mm` (RAW): Readily available water ($p \times \text{TAW}$).
  - `total_available_water_mm` (TAW): Total available soil water.
  - `water_stress_coefficient_ks` ($K_s$): Transpiration reduction factor ($0.0 \le K_s \le 1.0$).
  - `quantity`: Object containing `net_depth_mm`, `gross_depth_mm`, `volume_m3`, and `duration_minutes`.

### 3.2. Sensor Telemetry Tool
- **Inputs:**
  - `farm_id` (str): Identifier of farm plot.
  - `hours` (int): History window.
- **Outputs (`data` object):**
  - `cleaned_values`: Dict of validated telemetry values (`soil_moisture`, `temperature`, `humidity`, `ec`, `ph`).
  - `validation_flags`: Plausibility checks and calibration warnings.
  - `metadata.quality`: `validated` if passed range and freshness checks, else `unverified`.

### 3.3. IoT Control Tool (Safety Governed)
- **Inputs:**
  - `device_id` (str): Unique hardware identifier.
  - `action` (str): `"on"` or `"off"`.
  - `soil_moisture_pct` (Optional[float]): Current soil moisture reading.
  - `forecast_rain_mm` (float): Rain expected in next 48h.
  - `is_confirmed` (bool): True if accompanied by human confirmation token.
- **Safety Policy:**
  - If `soil_moisture_pct >= 38.0%`: Returns `status: unauthorized` (soil saturated).
  - If `forecast_rain_mm >= 15.0mm`: Returns `status: unauthorized` (heavy rain expected).
  - If `is_confirmed == False`: Returns `status: partial_success`, generates a cryptographically random token, and sets `requires_confirmation: true`. **Does NOT actuate the relay.**
  - If `is_confirmed == True`: Executes MQTT RPC publish and logs immutable audit record.
