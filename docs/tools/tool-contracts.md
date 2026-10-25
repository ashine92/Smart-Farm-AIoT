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

## 2. Tool Classification & Catalog (19 Canonical MCP Tools)

| Tool Name | Python Handler | Category / Domain | Side Effects | Timeout |
|---|---|---|---|---|
| `irrigation.analyze_need` | `app.mcp.tools.irrigation_tool.analyze_need` | Agronomy / FAO-56 | No (Read-Only) | 5000ms |
| `classify_pineapple_disease` | `app.mcp.tools.vision_tool.classify_pineapple_disease` | Computer Vision & AI Inference | No (Read-Only) | 15000ms |
| `vision.detect_disease` (alias) | `app.mcp.tools.vision_tool.detect_disease` | Computer Vision & AI Inference | No (Read-Only) | 15000ms |
| `database.query_sensors` | `app.mcp.tools.database_tool.query_sensors` | IoT Telemetry | No (Read-Only) | 5000ms |
| `database.get_devices` | `app.mcp.tools.database_tool.get_devices` | Device Management | No (Read-Only) | 5000ms |
| `database.get_alarms` | `app.mcp.tools.database_tool.get_alarms` | Alert & Monitoring | No (Read-Only) | 5000ms |
| `device.control` | `app.mcp.tools.database_tool.control_device` | IoT Actuation | **YES (Physical RPC)** | 5000ms |
| `knowledge.search` | `app.mcp.tools.rag_tool.search_knowledge` | Knowledge Base (Hybrid RAG) | No (Read-Only) | 5000ms |
| `weather.get_current` | `app.mcp.tools.weather_tool.get_current_weather` | Meteorology (Open-Meteo) | No (Read-Only) | 5000ms |
| `weather.get_forecast` | `app.mcp.tools.weather_tool.get_weather_forecast` | Meteorology (Open-Meteo) | No (Read-Only) | 5000ms |
| `notification.send` | `app.mcp.tools.notification_tool.send_notification` | Communication | **YES (Email/Webhook)** | 5000ms |
| `filesystem.write_report` | `app.mcp.tools.filesystem_tool.write_report` | Reporting | **YES (File Write)** | 5000ms |
| `filesystem.read_file` | `app.mcp.tools.filesystem_tool.read_file` | Reporting | No (Read-Only) | 5000ms |
| `filesystem.list_reports` | `app.mcp.tools.filesystem_tool.list_reports` | Reporting | No (Read-Only) | 3000ms |
| `web.search` | `app.mcp.tools.web_search.web_search` | Information Retrieval | No (Read-Only) | 6000ms |
| `system.request_tool_creation` | `app.mcp.tools.system_tool.request_tool_creation` | System & Meta | **YES (Ticket Creation)** | 3000ms |
| `forecast.predict_yield` | `app.mcp.tools.forecast_tool.predict_yield` | Predictive AI (XGBoost) | No (Read-Only) | 5000ms |
| `forecast.predict_environment` | `app.mcp.tools.forecast_tool.predict_environment` | Predictive AI (LSTM) | No (Read-Only) | 5000ms |
| `qr.generate` | `app.mcp.tools.qr_tool.generate_qr` | Traceability (QR Code) | No (Read-Only) | 3000ms |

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

### 3.4. Pineapple Disease Classification Tool (Edge Impulse Docker Integration)
- **Tool Name:** `classify_pineapple_disease` (Primary) | `vision.detect_disease` (Legacy Alias)
- **Inference Runtime:** Official Edge Impulse Linux Runner Docker Container (`public.ecr.aws/g7a8t7v6/inference-container:09f584a9f714a40732ad79656ac006d1fc68dbc2`)
- **Network Scope:** Internal Docker network `smartfarm` only (`http://pineapple-disease-inference:1337`). Never exposed to public internet.
- **Inputs:**
  - `image_data` (Optional[str]): Base64-encoded image string or Data URI (`data:image/jpeg;base64,...`).
  - `image_url` (Optional[str]): HTTP/HTTPS image URL or local filesystem path.
  - `image_id` (Optional[str]): UUID or identifier referencing stored image in storage staging.
  - `farm_id` (Optional[str]): UUID of the target pineapple farm.
  - `zone_id` (Optional[str]): Plot / block identifier (e.g., `Lô A1`).
  - `crop_type` (Optional[str]): Crop identifier (Default: `Ananas comosus cv. MD2`).
- **Normalized 4-Class Output Contract:**
  ```json
  {
    "status": "success",
    "crop": "Ananas comosus cv. MD2",
    "farm_id": "uuid-or-none",
    "zone_id": "zone-or-none",
    "filename": "leaf.jpg",
    "predicted_class": "Mealybug Wilt",
    "predicted_class_vietnamese": "Bệnh héo đỏ đầu lá dứa do rệp sáp (Pineapple Mealybug Wilt - PMWaV)",
    "confidence": 0.8812,
    "scores": {
      "Fusarium": 0.0512,
      "Healthy": 0.0245,
      "Leaf Blight": 0.0431,
      "Mealybug Wilt": 0.8812
    },
    "is_uncertain": false,
    "uncertainty_reason": null,
    "warnings": [],
    "timing": {
      "dsp": 2,
      "classification": 16,
      "anomaly": 0,
      "network_latency_ms": 8.42,
      "total_latency_ms": 26.42
    },
    "model_info": {
      "resize_mode": "squash",
      "input_dimensions": { "width": 160, "height": 160, "channels": 3 },
      "engine": "Edge Impulse Docker Runtime (Linux x86_64)"
    },
    "disclaimer": "Phân tích được thực hiện tự động bởi mô hình Edge Impulse Docker Inference. Kết quả mang tính hỗ trợ chẩn đoán sơ bộ, không thay thế kiểm tra xác nhận mẫu thực vật tại thực địa."
  }
  ```
- **Uncertainty Guardrails:**
  - `is_uncertain = true` if `confidence < 0.60` (absolute low confidence).
  - `is_uncertain = true` if `(top_confidence - second_confidence) < 0.15` (narrow prediction margin).
  - When uncertain, warning and field verification guidelines are automatically appended.
- **Strict Score Preservation:** The Agent/LLM is strictly prohibited from modifying classifier probability values. Raw numbers from Edge Impulse are preserved verbatim into user-facing tables.
- **RAG Pairing:** Every classification triggers an automatic semantic lookup in `knowledge.search` to enrich the response with VietGAP-compliant treatment protocols, cultural practices, and verified citations.
