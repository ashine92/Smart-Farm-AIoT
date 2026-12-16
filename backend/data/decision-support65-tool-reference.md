# Decision Support Benchmark: Tool Input/Output Reference

This reference describes the 18 tools listed in `decision_support65.json`'s `source_inventory`. It is not a catalog of every tool available to an ADMIN user.

Inputs below are MCP arguments. Outputs describe successful handler payloads, excluding the MCP protocol envelope. Fields can be optional, null, omitted, or vary with data and execution path. IDs and values in examples are illustrative; no live tool call is made here.

## Telemetry and device status

### 1. `database.query_sensors` — query sensor readings

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID to scope the query; may be inferred from execution context. |
| `hours` | Number of past hours to query; defaults to 24. |
| `sensor_type` | Optional sensor type filter, such as `soil_moisture`. |
| `device_id` | Optional monitoring-station/device identifier or name filter. |

**Output**

Returns a list of readings. A reading can include:

| Field | Meaning |
|---|---|
| `id` | Reading identifier. |
| `device_id`, `tb_device_id` | Device identifiers used by the database/ThingsBoard. |
| `station_name` | Monitoring station name. |
| `farm_id` | Farm associated with the reading. |
| `is_online` | Whether the matched device is considered online. |
| `in_requested_window` | Whether the reading is within the requested time window. |
| `data_freshness` | Freshness classification, for example `IN_REQUESTED_WINDOW` or `STALE_OUT_OF_WINDOW`. |
| `temperature`, `humidity` | Air temperature and relative humidity measurements. |
| `soil_moisture`, `soil_temperature` | Soil moisture and soil temperature measurements. |
| `ph`, `ec`, `salinity` | Soil/water chemistry measurements when available. |
| `npk_n`, `npk_p`, `npk_k` | N, P, and K readings when available. |
| `light`, `pump` | Light measurement and pump state when available. |
| `recorded_at` | Measurement timestamp. |
| `provenance` | Source, query/measurement timestamps, fallback state, freshness, and related metadata. |

**Example**

```json
{
  "farm_id": "<farm_uuid>",
  "hours": 24,
  "sensor_type": "soil_moisture",
  "device_id": "<station_id>"
}
```

Illustrative item:

```json
{
  "farm_id": "<farm_uuid>",
  "soil_moisture": 25.4,
  "recorded_at": "2026-12-15T08:00:00+07:00",
  "data_freshness": "IN_REQUESTED_WINDOW",
  "provenance": {"source": "thingsboard_live"}
}
```

### 2. `database.get_devices` — list registered devices

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; may be inferred from context. `ALL` can request all authorized farms where supported. |
| `status` | Optional device-status filter. |

**Output**

Returns a list. Each device can contain `id` (device UUID), `farm_id`, `name`, `device_type`, `status`, `last_seen`, `created_at`, `updated_at`, `farm_name`, `thingsboard_id`, and `protocol`.

**Example**

```json
{"farm_id": "<farm_uuid>", "status": "online"}
```

```json
[
  {
    "id": "<device_uuid>",
    "name": "Trạm 1",
    "device_type": "sensor",
    "status": "online",
    "last_seen": "2026-12-15T08:00:00+07:00"
  }
]
```

### 3. `database.get_alarms` — list unresolved alarms

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; may be inferred from context. |
| `severity` | Optional severity filter. |

**Output**

Returns unresolved alarm rows. Common fields include `id`, `farm_id`, `farm_name`, `alarm_type` (alarm category), `severity`, `status`, `message` (description), and `triggered_at`. Database rows may contain additional columns.

**Example**

```json
{"farm_id": "<farm_uuid>", "severity": "CRITICAL"}
```

```json
[
  {
    "alarm_type": "sensor_threshold",
    "severity": "CRITICAL",
    "message": "Soil moisture below configured threshold",
    "triggered_at": "2026-12-15T08:00:00+07:00"
  }
]
```

### 4. `notification.list` — list notifications for the current user

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID filter. |
| `unread_only` | If true, return only unread notifications; defaults to false. |
| `limit` | Maximum number of notifications; defaults to 20. |

**Output**

An object containing `total` (number returned), `unread_only` (filter used), and `notifications`. Each notification can contain `id`, `title`, `message`, `severity`, `event_type`, `read_at` (null if unread), and `created_at`.

**Example**

```json
{"farm_id": "<farm_uuid>", "unread_only": true, "limit": 10}
```

```json
{
  "total": 1,
  "unread_only": true,
  "notifications": [
    {
      "title": "Cảnh báo độ ẩm",
      "severity": "WARNING",
      "read_at": null,
      "created_at": "2026-12-15T08:00:00+07:00"
    }
  ]
}
```

### 5. `pump.get_history` — observed pump state history

This tool reads telemetry; its history is not an RPC receipt and does not prove an exact switching time.

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; may be inferred from context. |
| `device_id` | Optional pump/device identifier. |
| `days` | History window in days; defaults to 7. |
| `hours` | Optional history window in hours; takes precedence over `days` when supplied. |
| `start_ts`, `end_ts` | Backend-owned window boundaries in epoch milliseconds; do not guess these values. |
| `channel_id` | Pump telemetry channel; may be backend-resolved. |

**Output**

The result can include:

| Field | Meaning |
|---|---|
| `status` | Query state, such as `OK`, `CURRENT_ONLY_NO_HISTORY`, or `NO_HISTORY`. |
| `farm_id`, `farm_name` | Farm identity. |
| `device_id`, `device_name`, `tb_device_id` | Registered and ThingsBoard device identities. |
| `channel_id`, `channel_label`, `telemetry_keys` | Selected pump channel and telemetry keys. |
| `start_ts`, `end_ts`, `days_queried`, `hours_queried` | Time window actually read. |
| `history[]` | Observed state transitions; entries can have `timestamp`, `observed_at`, `previous_sample_ts`, `action`, `state`, `source`, and `time_semantics`. |
| `total_records`, `sample_count` | Number of inferred transitions and valid telemetry samples. |
| `initial_observation` | First in-window sample; it is a baseline, not automatically a transition. |
| `latest_observation` | Most recent observed state and whether it is inside the requested window. |
| `gaps[]` | Telemetry gaps with `from_ts`, `to_ts`, and whether a change could be determined. |
| `warnings` | Data-quality warnings, such as gaps or invalid samples. |
| `coverage` | First/last sample timestamps and whether retention/continuous coverage is verified. |
| `pagination` | Pages read, page limits, and truncation/exhaustion state. |
| `provenance` | Telemetry source, origin, query count, aggregation mode, and simulation status. |

**Example**

```json
{"farm_id": "<farm_uuid>", "device_id": "<pump_id>", "days": 7}
```

```json
{
  "status": "OK",
  "history": [
    {
      "action": "on",
      "state": "ON",
      "source": "observed_telemetry",
      "time_semantics": "first_observed_sample_not_exact_switch_time"
    }
  ],
  "coverage": {
    "retention_verified": false,
    "continuous_coverage_verified": false
  }
}
```

## Weather and irrigation

### 6. `weather.get_current` — current weather

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; may be inferred from the active farm. |
| `latitude`, `longitude` | Optional coordinate overrides. |

**Output**

Can include `farm_id`, `farm_name`, `location`, `temperature`, `humidity`, `pressure`, `wind_speed` (km/h), `wind_speed_10m_ms`, `wind_speed_2m_ms`, `rainfall`, `condition`, `description`, `observed_at`, `timezone`, `source`, `coordinate_source`, and `coord.lat`/`coord.lon`.

**Example**

```json
{"farm_id": "<farm_uuid>"}
```

```json
{
  "temperature": 31.2,
  "humidity": 74,
  "rainfall": 0,
  "observed_at": "2026-12-15T08:00:00+07:00",
  "timezone": "Asia/Ho_Chi_Minh",
  "source": "open-meteo"
}
```

### 7. `weather.get_forecast` — weather forecast

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; may be inferred from the active farm. |
| `latitude`, `longitude` | Optional coordinate overrides. |
| `days` | Number of forecast days; daily mode supports 1–7 and defaults to 5. |
| `granularity` | `daily` or `hourly`; defaults to `daily`. |
| `hours_ahead` | Forecast horizon for hourly mode; defaults to 24 and supports 1–72. |

**Output**

The common output includes farm/location, `forecast[]`, `granularity`, `timezone`, `source`, and `coverage.requested`/`returned`/`complete`.

- In **daily** mode, each forecast item can have `day`, `datetime`, `temp_min`, `temp_max`, `humidity`, `rain_prob`, `rain_mm`, `et0_mm`, and `condition`.
- In **hourly** mode, each item can have `datetime`, `temperature`, `humidity`, and `condition`.

**Example**

```json
{"farm_id": "<farm_uuid>", "days": 2, "granularity": "daily"}
```

```json
{
  "forecast": [{"day": "2026-12-16", "rain_mm": 4.2, "rain_prob": 70, "et0_mm": 3.1}],
  "coverage": {"requested": 2, "returned": 2, "complete": true}
}
```

### 8. `irrigation.analyze_need` — FAO-56 irrigation analysis

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Farm UUID to analyze. |
| `plot_id` | Plot identifier; defaults to `MD2_ZONE_01`. |
| `date` | Analysis date in `YYYY-MM-DD`; defaults to current date. |
| `include_forecast` | Whether to account for forecast rain; defaults to true. |
| `irrigated_area_m2` | Optional irrigated area in square metres, used for volume calculations. |
| `flow_rate_m3_h` | Optional system flow rate, used to calculate runtime. |
| `simulated_days` | Historical simulation length; defaults to 7, with supported range 3–30. |

**Output**

Can include `plot_id`, `include_forecast`, `input_provenance`, `farm_id`, `farm_name`, `target_date`, `weather_data_source`, `model_version`, `calibration_status`, `data_quality_score`, `recommendation`, `latest_daily_water_balance`, `simulation_history_days`, `assumptions`, `warnings`, and `scientific_disclaimer`.

The nested `recommendation` and water-balance fields are model outputs and can vary by data/model version. See `backend/tests/fixtures/irrigation_analysis.json` for an explicitly simulated example.

**Example**

```json
{"farm_id": "<farm_uuid>", "plot_id": "MD2_ZONE_01", "include_forecast": true}
```

Illustrative result:

```json
{
  "recommendation": {
    "decision_status": "NO_IRRIGATION_NEEDED",
    "root_zone_depletion_mm": 5.87,
    "irrigation_quantity": null
  },
  "calibration_status": "UNCALIBRATED",
  "warnings": ["Tham số đất/cây chưa được hiệu chuẩn đầy đủ."]
}
```

The model is decision support, not field verification or an automatic pump command.

### 9. `device.control` — control a device

This tool has side effects and requires confirmation. The example below is documentation only; do not execute it against live equipment without authorization and safety checks.

**Inputs**

| Field | Meaning |
|---|---|
| `device_id` | Device UUID or registered identifier; required. |
| `action` | `on` or `off`; required. |
| `farm_id` | Optional farm UUID; may be inferred from context. |
| `soil_moisture_pct` | Optional moisture value supplied for safety-interlock evaluation. |
| `forecast_rain_mm` | Optional forecast rainfall supplied for safety-interlock evaluation. |
| `duration_minutes` | Optional pump runtime. |
| `channel_id` | Resolved control channel. |
| `control_binding_hash` | Resolved control-target binding fingerprint. |

**Output**

Can include `status`, `execution_state`, `state_lifecycle.requested`/`acknowledged`/`observed`/`observed_state`, `hardware_actuated`, `device_id`, `action`, `duration_minutes`, `farm_id`, `soil_moisture_verified_pct`, `interlock_evaluation`, `transport_response`, `provenance`, and `message`.

**Illustrative output**

```json
{
  "execution_state": "ACKNOWLEDGED_BY_TRANSPORT",
  "state_lifecycle": {
    "observed": false,
    "observed_state": "UNVERIFIED_AWAITING_TELEMETRY"
  },
  "hardware_actuated": null
}
```

Transport acknowledgment alone does not prove the physical state changed.

## Knowledge base and document tools

### 10. `knowledge.search` — search approved knowledge

**Inputs**

| Field | Meaning |
|---|---|
| `query` | Short search query; required. |
| `limit` | Maximum evidence chunks requested; defaults to 3 and is capped by the handler. |
| `doc_ids` | Optional document IDs to restrict search. |
| `project_ids` | Optional knowledge project IDs to restrict search. |

**Output**

Can include `status`, `query`, `message`, `has_sufficient_evidence`, `documents[]`, `evidence[]`, and `retrieval_metadata`. Document/evidence entries carry retrieved text and source metadata. Empty, below-threshold, and retrieval-error results have different status values.

**Example**

```json
{"query": "chu kỳ tưới dứa mùa khô", "limit": 3}
```

```json
{"status": "success", "has_sufficient_evidence": true, "documents": ["..."], "evidence": ["..."]}
```

### 11. `document.get` — retrieve document metadata/chunks

**Inputs**

| Field | Meaning |
|---|---|
| `document_id` | Document UUID; required. |
| `include_chunks` | Whether to include indexed text chunks; defaults to false. |
| `limit` | Maximum chunks to return when requested; defaults to 5 and is capped by the handler. |
| `offset` | Chunk pagination offset; defaults to 0. |

**Output**

Always includes document metadata such as `id`, `title`, `source_type`, `chunk_count`, `is_active`, `created_at`, and `project_id`. If `include_chunks=true`, it can also include `chunks[]` with `id`, `chunk_index`, `chunk_type`, `heading`, `section_path`, `qdrant_point_id`, and `text_preview`, plus `returned_chunks` and `offset`.

**Example**

```json
{"document_id": "<doc_uuid>", "include_chunks": true, "limit": 2}
```

```json
{
  "id": "<doc_uuid>",
  "title": "Hướng dẫn kỹ thuật",
  "chunks": [{"chunk_index": 0, "heading": "Tưới", "text_preview": "..."}],
  "returned_chunks": 1
}
```

### 12. `table.query` — deterministic table lookup/calculation

**Inputs**

| Field | Meaning |
|---|---|
| `query` | Table/entity query; required. |
| `operation` | Operation such as `lookup`, `sum`, `avg`, `min`, `max`, `compare`, or `filter`; defaults to `lookup`. |
| `target_column` | Column whose value is requested or calculated. |
| `row_query` | First row/entity selector. |
| `row_query_2` | Second row/entity selector for comparisons. |
| `table_id` | Optional exact table identifier. |
| `doc_ids`, `project_ids` | Optional document/project restrictions. |

**Output**

Contains operation-dependent `status`, `message`, and `result`, plus `evidence[]`, `has_sufficient_evidence`, `document_id`, `document_title`, and—when valid evidence exists—`citation_reference`.

A cell evidence item can include `evidence_type`, `table_id`, `cell_id`, `page`, `raw_text`, `row_index`, `column_index`, `column_name`, `numeric_value`, and `unit`.

**Example**

```json
{
  "query": "Kc dứa",
  "operation": "lookup",
  "target_column": "Kc",
  "row_query": "Giữa vụ"
}
```

```json
{
  "status": "success",
  "result": {"value": 1.2, "unit": null},
  "has_sufficient_evidence": true,
  "citation_reference": {"...": "..."}
}
```

The exact result shape depends on the selected operation and table.

### 13. `toc.query` — locate document sections

**Inputs**

| Field | Meaning |
|---|---|
| `query` | Chapter/section title or subject; required. |
| `doc_id` | Optional document identifier. |
| `section_number` | Optional section number, such as `2.4.3` or `II`. |

**Output**

Includes `document_id`, `total_matches`, `matches[]`, and `source`. A match can include `entry_id`, `number`, `title`, `level`, `target_printed_page`, `target_pdf_page`, `resolution_status`, and `source_pdf_page`.

**Example**

```json
{"query": "quy trình bón phân", "section_number": "2.4"}
```

```json
{
  "total_matches": 1,
  "matches": [{"number": "2.4", "title": "Bón phân", "target_pdf_page": 12}],
  "source": "structured_toc_json"
}
```

## VietGAP records

### 14. `vietgap.get_form` — read Annex C forms

**Inputs**

| Field | Meaning |
|---|---|
| `form_code` | Required form code: `C1`, `C2`, `C3`, or `C4`. |
| `farm_id` | Optional farm UUID; can use current farm context. |
| `plot_reference` | Optional plot filter, principally for C3/C4. |
| `start_date`, `end_date` | Optional date filters in `YYYY-MM-DD` form. |

**Output**

The form projection includes `title`, `standard_code`, `leaf_column_count`, `columns[]`, `footnotes[]`, `rows[]`, and `total_records`. Row fields depend on the requested form:

- **C1:** `evaluation_date`, `target_type`, `indicator`, `result_pass`, `result_fail`, `cause_and_corrective_action`, `notes`.
- **C2:** `purchase_or_production_date`, `material_name`, `quantity`, `supplier_name_address`, `expiry_date`, `production_ingredients`, `processing_method`, `processing_chemicals`, `processor`, `is_self_produced`.
- **C3:** `activity_date`, `fertilizer_name`, `fertilizer_quantity`, pesticide fields, `pre_harvest_interval`, `application_reason`, harvest/sale fields. It also has `header_info` such as crop variety, plot, area, and planting date.
- **C4:** `product_name`, `plot_reference`, `sale_date`, `sold_quantity_kg`, contamination/notification/recall fields, investigation results, and preventive actions.

Rows also contain record metadata such as `id`, `farm_id`, `verification_status`, `created_at`, and `updated_at`. The exact serialized projection depends on `form_code`.

**Example**

```json
{"form_code": "C3", "farm_id": "<farm_uuid>", "plot_reference": "Lô D01"}
```

```json
{
  "title": "BẢNG C.3 — BIỂU MẪU GHI CHÉP VỀ QUÁ TRÌNH SẢN XUẤT VÀ TIÊU THỤ SẢN PHẨM",
  "header_info": {"plot_reference": "Lô D01"},
  "rows": [{"activity_date": "2026-12-10", "fertilizer_name": "Phân A", "fertilizer_quantity": "10 kg"}],
  "total_records": 1
}
```

### 15. `vietgap.check_completeness` — audit record completeness

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; may be resolved from current context. |

**Output**

Includes `farm_id`, `farm_name`, `overall_compliance`, and `assessment_scope`. `forms[]` contains `form_code`, `form_name`, `required_leaf_columns`, `total_records`, `missing_fields_count`, `completeness_score`, `status` (`COMPLETE`, `INCOMPLETE`, or `EMPTY`), and `recommendations`.

This score measures completeness of existing form fields; it is not legal certification or a finding of regulatory compliance.

**Example**

```json
{"farm_id": "<farm_uuid>"}
```

```json
{
  "overall_compliance": 0.75,
  "forms": [{"form_code": "C3", "status": "INCOMPLETE", "missing_fields_count": 2, "recommendations": ["..."]}]
}
```

## Farm registry

### 16. `farm.list` — list accessible farms

**Inputs**

| Field | Meaning |
|---|---|
| `limit` | Maximum farms to return; defaults to 50. |
| `offset` | Pagination offset; defaults to 0. |

**Output**

Returns a list of farms with `id`, `name`, `location`, `area_m2`, `crop_type`, `latitude`, `longitude`, and `description`. Results depend on the user's role and access scope.

**Example**

```json
{"limit": 10, "offset": 0}
```

```json
[
  {"id": "<farm_uuid>", "name": "Farm A", "crop_type": "Dứa MD2", "area_m2": 10000}
]
```

### 17. `farm.get` — get farm details

**Inputs**

| Field | Meaning |
|---|---|
| `farm_id` | Optional farm UUID; if omitted, the selected farm context can be used. |

**Output**

Includes `id`, `name`, `location`, `area_m2`, `crop_type`, `latitude`, `longitude`, `coordinates.latitude`/`longitude` when configured, `location_configured`, `description`, and `device_count`.

**Example**

```json
{"farm_id": "<farm_uuid>"}
```

```json
{
  "id": "<farm_uuid>",
  "location_configured": true,
  "coordinates": {"latitude": 10.2, "longitude": 106.3},
  "device_count": 4
}
```

## Web search

### 18. `web.search` — controlled web search

**Inputs**

| Field | Meaning |
|---|---|
| `query` | Search terms; required. |
| `max_results` | Requested result count; defaults to 5 and is capped at 5. |

**Output**

Successful results can include `status`, `query`, `count`, `retrieved_at`, `retrieved_at_iso`, `results[]`, and `provenance`. Each result can include `title`, `snippet`, `url`, `domain`, `published_date`, `retrieved_at`, and `is_trusted_source`. Provenance can include `engine`, `policy`, `trusted_count`, and retrieval time.

No-results, provider-error, and safety-policy-blocked responses have different shapes. In particular, open web search is not permitted by policy for unverified fertilizer dosage, pesticide, or growth-chemical recommendations; use approved knowledge sources or ask an agricultural expert.

**Example**

```json
{"query": "quy định VietGAP dứa", "max_results": 3}
```

```json
{
  "status": "success",
  "results": [{"title": "Example source", "url": "https://example.org", "is_trusted_source": true}],
  "provenance": {"policy": "CONTROLLED_WEB_SEARCH"}
}
```

## General notes

- Farm-scoped tools require the farm to be authorized for the current execution context. If `farm_id` is omitted, tools may use the active farm; do not assume every tool resolves it identically.
- Output fields can be null, omitted, or differ across success/error/fallback branches. For benchmark fixtures, record the exact response shape used by that test case.
- `device.control` changes device state and requires confirmation. Keep its benchmark cases non-live unless a separately approved, supervised hardware test is explicitly intended.
- Tool schemas and implementations live under `backend/app/mcp/tools/`. Pump-history result details are implemented in `backend/app/services/pump_history.py`; VietGAP response models are under `backend/app/schemas/vietgap.py`.
