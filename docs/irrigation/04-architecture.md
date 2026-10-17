# Phase 4 – System Architecture & Integration Design

**Date:** 2026-10-16  
**Status:** COMPLETED  
**System:** Smart Farm AIoT – MD2 Pineapple FAO-56 Irrigation Decision Support  

---

## 1. Overview & Architectural Principles

The FAO-56 Irrigation Decision Support module integrates mathematical root-zone water balance equations into an AIoT farm management platform.

### Core Principles
1. **Scientific Integrity:** Pure mathematical and physical modeling based on ASCE Standardized Penman-Monteith and FAO-56. No LLM hallucination of formulas or irrigation quantities.
2. **Layer Separation:** 
   - **Scientific Calculation Layer** (`FAO56IrrigationService`): Deterministic water balance computation.
   - **Agronomic Decision Layer** (`IrrigationDecisionService`): Rules, thresholds, rain postponement, volume/duration calculation.
   - **Tool / Integration Layer** (`irrigation.analyze_need` MCP tool): Binds Farm DB, Weather API, and IoT telemetry.
   - **AI Agent Layer** (`FarmAgent`, `IntentRouter`, `handlers.py`): Natural language interaction, explanation, and guardrails.
   - **IoT Control Layer**: Advisory only; **NO automatic pump actuation**.
3. **Auditability & Provenance:** Every input and output variable is tagged with physical units, data source type (`MEASURED`, `API`, `COMPUTED`, `ESTIMATED`, `SIMULATED`), and calibration status.

---

## 2. High-Level Architecture Diagram

```
+-----------------------------------------------------------------------------------+
|                                  USER / FARMER                                    |
+-----------------------------------------------------------------------------------+
       | (REST API / Dashboard)                         | (Natural Language Query)
       v                                                v
+-------------------------------+              +-----------------------------------+
|      FastAPI Endpoints        |              |       FarmAgent / IntentRouter     |
|   /api/v1/irrigation/*        |              |  (Qwen 1.5B / Azure GPT-5 SK)     |
+-------------------------------+              +-----------------------------------+
               |                                                 |
               |                                                 v
               |                                  +-----------------------------+
               |                                  |   app/agents/handlers.py    |
               |                                  | handle_irrigation_analysis  |
               |                                  +-----------------------------+
               |                                                 |
               v                                                 v
+-----------------------------------------------------------------------------------+
|                            MCP TOOL REGISTRY                                      |
|                     Tool: "irrigation.analyze_need"                               |
+-----------------------------------------------------------------------------------+
         |                                |                               |
         v                                v                               v
+------------------+             +------------------+            +------------------+
| Farm DB / Config |             |   Weather API    |            |   IoT Telemetry  |
| (Lat, Lon, Area) |             | (OWM / Forecast) |            | (Soil Moisture)  |
+------------------+             +------------------+            +------------------+
         \                                |                               /
          \_______________________________|______________________________/
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                           FAO56IrrigationService                                  |
|                         (pyfao56 Engine Adapter)                                  |
|   - Inputs: WeatherInputDataset, CropParameters, SoilParameters, SystemParameters |
|   - Scientific Helpers: Hargreaves Srad (Eq. 50), Saturation Vapor Pressure (Eq. 11)|
|   - Output: FAO56CalculationOutput (ET0, ETc, ETa, TAW, RAW, Dr, Ks, DP)          |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                          IrrigationDecisionService                                |
|   - Multi-factor evaluation: Dr vs RAW, Stress Ks, Forecast Rain Postponement     |
|   - Sensor Conflict Detection: In-situ %VWC vs Model VWC                          |
|   - Sizing: Net Depth, Gross Depth, Volume (m³), Duration (min)                   |
|   - Status: NO_IRRIGATION_NEEDED, IRRIGATION_RECOMMENDED, POSSIBLE_WATER_STRESS   |
+-----------------------------------------------------------------------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                           Structured JSON Response                                |
|                   + Human-Readable Vietnamese Synthesis                           |
|       (Contains Provenance, Uncertainty Warnings, and Safety Disclaimers)         |
+-----------------------------------------------------------------------------------+
```

---

## 3. Component Breakdown

| Module / Class | File Location | Responsibility |
|---|---|---|
| `CropParameters`, `SoilParameters` | `app/services/irrigation/crop_parameters.py` | Storage, typing, validation, and provenance tracking of pineapple & soil properties. |
| `FAO56IrrigationService` | `app/services/irrigation/fao56_service.py` | Standalone scientific service executing pyfao56 calculations and gap-filling. |
| `IrrigationDecisionService` | `app/services/irrigation/decision_service.py` | Agronomic decision engine evaluating water balance, rain forecast, and durations. |
| `irrigation_tool` | `app/mcp/tools/irrigation_tool.py` | MCP Tool interfacing backend services, weather APIs, and database. |
| `IntentRouter` | `app/agents/intent_router.py` | Deterministic regex routing of natural language irrigation queries. |
| `handle_irrigation_analysis` | `app/agents/handlers.py` | Synthesizes scientific tables and agronomic guidance without LLM hallucination. |
| `irrigation` router | `app/api/v1/irrigation.py` | REST API endpoints for frontend dashboard and automation integrations. |

---

## 4. End-to-End Data Flow Sequence

1. **User asks:** `"Hôm nay vườn dứa MD2 khu A có cần tưới không?"`
2. **IntentRouter:** Matches `Intent.IRRIGATION_ANALYSIS`, extracts `plot_id="MD2_ZONE_A"`, routes to `Lane.SIMPLE`.
3. **Handler Execution:** `handle_irrigation_analysis` is called with farm context.
4. **Tool Execution:** `tool_registry.execute("irrigation.analyze_need", {...})`:
   - Retrieves farm latitude/longitude and area from `Farm` table (or fallback settings).
   - Fetches recent weather and 48-hour rainfall forecast from OpenWeatherMap (or simulated baseline).
   - Retrieves latest soil moisture reading from `Telemetry` table.
   - Instantiates `CropParameters` (MD2 default) and `SoilParameters` (Loam default).
   - Calls `FAO56IrrigationService.calculate()` which runs `pyfao56.Model.run()`.
   - Calls `IrrigationDecisionService.evaluate()`.
   - Returns JSON payload with provenance.
5. **Response Synthesis:** Handler formats a structured markdown table with:
   - Decision badge (e.g. `🟢 CHƯA CẦN TƯỚI` or `🟡 KHUYẾN NGHỊ TƯỚI`).
   - Root-zone water balance metrics ($Dr, RAW, TAW, Ks, ET_0, ET_c$).
   - Net/Gross irrigation depth and pump running time (if flow rate configured).
   - Rainfall forecast adjustment.
   - Provenance disclaimer: `UNCALIBRATED / LITERATURE_REFERENCE`.
   - Safety guardrail: Manual confirmation required; pump control not automated.

---

## 5. Security and Operational Guardrails

1. **No Direct Pump Actuation:** The service only returns recommendations (`IRRIGATION_RECOMMENDED`), not MQTT control signals. The farmer or manager must review and actuate.
2. **Deterministic Fallbacks:** If OpenWeatherMap is unreachable, the system uses estimated daily solar radiation and flags the output as `PARTIAL_ESTIMATED` or `SIMULATED`.
3. **Database Fault Tolerance:** If PostgreSQL is temporarily unavailable, MCP tool execution falls back to internal memory handlers directly.
