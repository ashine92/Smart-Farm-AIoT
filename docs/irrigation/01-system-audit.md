# Phase 1 – System Audit for FAO-56 Irrigation Decision Support Integration

**Date:** 2026-10-16  
**Status:** DONE  
**Author:** System Audit (Automated)

---

## 1. Current Architecture

### 1.1 Backend Framework
- **Framework:** FastAPI 0.115.6 (`backend/app/main.py`)
- **ASGI Server:** Uvicorn 0.34.0
- **Python Dependencies:** `backend/requirements.txt` (69 lines)
- **Entry Point:** `app.main:app` via `create_app()` factory
- **Lifespan:** Async context manager handles startup (DB init, tool registration, BGE-M3 warmup, ThingsBoard snapshot worker) and shutdown

### 1.2 Directory Structure
```
backend/app/
├── agents/           # FarmAgent (Semantic Kernel), IntentRouter, Handlers
├── api/v1/           # REST endpoints (auth, chat, farm, telemetry, knowledge, etc.)
├── core/             # Config (Pydantic Settings), Database, Security, Logging
├── mcp/              # Tool system (registry, tools, context)
│   ├── core/         # ToolRegistry, MCPTool/MCPToolResult types, context vars
│   └── tools/        # database, weather, rag, forecast, vision, notification, etc.
├── models/           # SQLAlchemy ORM models
├── rag/              # RAG pipeline (Qdrant + BGE-M3 hybrid search)
├── schemas/          # Pydantic request/response schemas
├── services/         # Business logic services
├── repositories/     # Data access layer
├── websocket/        # WebSocket handlers for real-time updates
├── workers/          # Background workers (recommendation, sensor)
└── memory/           # Agent memory system
```

### 1.3 Configuration
- **Config class:** `app.core.config.Settings` (Pydantic BaseSettings)
- **Source:** `.env` file at project root
- **Key settings for irrigation integration:**
  - `weather_api_key`, `weather_api_url` (OpenWeatherMap)
  - `weather_latitude` (10.8231), `weather_longitude` (106.6297) — Ho Chi Minh City area
  - `thingsboard_url`, `thingsboard_device_id` (IoT platform)
  - `database_url` (PostgreSQL async)

### 1.4 Database
- **Engine:** PostgreSQL 16 (async via asyncpg + SQLAlchemy 2.0.36)
- **Migrations:** Alembic 1.14.1
- **Session:** `app.core.database.get_session_context()` async context manager
- **Base model:** `app.models.base.BaseModel` with UUID PK, timestamps

### 1.5 Background Jobs
- **Celery + Redis** configured but primarily:
  - `recommendation_worker` — async background worker
  - `thingsboard_snapshot_service` — periodic ThingsBoard data capture
  - `fetch_and_broadcast_live_data` — asyncio task for live telemetry

### 1.6 AI Agent → Tool Calling Flow
```
User Query
  → IntentRouter.route() (regex-based, deterministic)
  → Lane classification (simple/knowledge/complex/chat)
  → Handler (handlers.py)
    → tool_registry.execute(tool_name, args)
      → handler function (async)
      → MCPToolResult
  → Template response or LLM synthesis
  → Final response to user
```

---

## 2. IoT System Assessment

### 2.1 Sensors Available
From `app/models/telemetry.py` and `telemetry_raw.py`:

| Sensor Field | Column | Comment | Unit |
|---|---|---|---|
| Air Temperature | `temperature` | "Air temperature (°C)" | °C |
| Air Humidity | `humidity` | "Air humidity (%)" | % RH |
| Soil Moisture | `soil_moisture` | "Soil moisture (%)" | **Ambiguous** |
| pH | `ph` | "Soil / nutrient solution pH" | - |
| EC | `ec` | "Electrical conductivity (mS/cm)" | mS/cm |
| NPK-N | `npk_n` | "Nitrogen (mg/kg)" | mg/kg |
| NPK-P | `npk_p` | "Phosphorus (mg/kg)" | mg/kg |
| NPK-K | `npk_k` | "Potassium (mg/kg)" | mg/kg |
| Light | `light` | "Light intensity (lux)" | lux |

### 2.2 Critical Soil Moisture Assessment

> **⚠️ UNVERIFIED ASSUMPTION: `soil_moisture` unit**
> 
> The column comment says "Soil moisture (%)" but does NOT specify:
> - Whether this is volumetric water content (%VWC)
> - Whether this is a capacitive sensor reading (0–100 scale)  
> - Whether this is raw ADC value
> - Whether this is soil water tension (kPa)
> - Sensor depth (cm below surface)
> - Sensor model/calibration curve
>
> **Impact:** Cannot directly use for FAO-56 water balance validation without calibration information.
> **Recommendation:** Mark as `UNIT_UNVERIFIED` in all computations. Provide conversion interface.

### 2.3 Missing IoT Data for FAO-56
- ❌ **No solar radiation sensor** (required for ETo)
- ❌ **No wind speed sensor** (required for ETo)
- ❌ **No rain gauge** (required for water balance)
- ❌ **No soil moisture depth information**
- ❌ **No irrigation flow meter / water meter**
- ❌ **No irrigation event logging** (FarmLog has WATERING type but no structured volume data)

### 2.4 Data History
- ThingsBoard provides historical telemetry via REST API
- PostgreSQL `telemetry` and `telemetry_raw` tables store synced readings
- `telemetry_raw` is range-partitioned by `recorded_at`
- Timestamps are timezone-aware

### 2.5 Farm Log (Irrigation Records)
- `FarmLog` model (`app/models/farm_log.py`):
  - `activity_type`: includes `WATERING`
  - `metadata_`: JSONB field for structured data (quantity, unit, product)
  - `logged_at`: timestamp
- **Assessment:** Can be used to record irrigation events, but no structured schema for irrigation depth (mm) exists yet.

---

## 3. Weather API Assessment

### 3.1 Current Integration
- **Provider:** OpenWeatherMap (free tier)
- **Tool:** `app/mcp/tools/weather_tool.py`
- **Endpoints used:**
  - `/weather` — current conditions
  - `/forecast` — 5-day/3-hour forecast

### 3.2 Data Availability Matrix for FAO-56

| FAO-56 Requirement | OWM Available | Field | Unit | Notes |
|---|---|---|---|---|
| Tmax | ⚠️ Partial | `temp_max` | °C | Forecast only; current = instant temp |
| Tmin | ⚠️ Partial | `temp_min` | °C | Forecast only |
| RHmax | ❌ Not directly | `humidity` | % | Only single value (not max/min) |
| RHmin | ❌ Not directly | — | — | Must estimate from Tmax/Tdew |
| Solar Radiation | ❌ Not available | — | — | Free tier lacks Srad |
| Wind Speed | ✅ Available | `wind.speed` | m/s | At 10m height (standard) |
| Rainfall | ✅ Available | `rain.1h` / `rain.3h` | mm | Current and forecast |
| Dew Point | ⚠️ API v3.0 | — | °C | Available in OneCall 3.0 (paid) |
| Pressure | ✅ Available | `pressure` | hPa | For elevation adjustment |
| Coordinates | ✅ Config | lat/lon | decimal° | `weather_latitude`, `weather_longitude` |
| Elevation | ❌ Not in API | — | m | Must be configured manually |

### 3.3 ETo Calculation Feasibility
- **Without solar radiation:** Must use Hargreaves-Samani equation or estimate Rs from Tmax/Tmin (FAO-56 Eq. 50)
- **Without RHmin/RHmax:** Can estimate from Tdew (FAO-56 Eq. 17) or use Tmin as Tdew approximation (FAO-56 Eq. 48)
- **Assessment:** ETo estimation is possible with reduced accuracy. All estimations must be flagged.

### 3.4 Timezone
- Weather API returns UTC timestamps
- Farm location: UTC+7 (Vietnam)
- Must handle day boundary conversion for daily aggregation

---

## 4. AI Agent & RAG Assessment

### 4.1 Agent Framework
- **Framework:** Microsoft Semantic Kernel ≥1.17.1 (`app/agents/farm_agent.py`)
- **LLM Providers:** Azure OpenAI (GPT-5) primary, Ollama (Qwen2.5) fallback
- **Architecture:** Deterministic IntentRouter → Lane-based dispatch

### 4.2 Tool Registry
- **Class:** `ToolRegistry` at `app/mcp/core/tool_registry.py`
- **Registration:** `tool_registry.register(name, description, handler, input_schema, ...)`
- **Execution:** `tool_registry.execute(name, args, timeout, context)`
- **Types:** `MCPTool`, `MCPToolResult`, `ToolInputSchema`
- **DB Sync:** Tools are synced to `mcp_tools` table on startup
- **Active filtering:** `get_active_tools()` checks `McpTool.enabled` in DB

### 4.3 Tool Calling Pattern
```python
tool_registry.register(
    name="irrigation.analyze_need",  # dotted namespace
    description="...",
    handler=analyze_irrigation_need,  # async callable
    input_schema=ToolInputSchema(
        properties={...},
        required=[...],
    ),
    required_permission="irrigation.view",
)
```

### 4.4 Intent Router
- **Class:** `IntentRouter` at `app/agents/intent_router.py`
- **Method:** Regex pattern matching, first-match-wins
- **Intents:** Enum-based (`Intent.CURRENT_WEATHER`, etc.)
- **Missing:** No `IRRIGATION_ANALYSIS` intent exists
- **Integration point:** Add regex patterns for irrigation queries

### 4.5 Capability Registry
- **File:** `app/agents/capability_registry.py`
- **Pattern:** `CAPABILITIES` dict mapping capability key → `Capability` dataclass
- **Statuses:** ACTIVE, MOCK, SCAFFOLD, DISABLED
- **Missing:** No irrigation capability registered

### 4.6 RAG System
- **Pipeline:** `app/rag/pipeline.py` — Qdrant hybrid search (dense + sparse)
- **Embeddings:** BGE-M3 (BAAI/bge-m3)
- **Collection:** `smart_farm_knowledge` in Qdrant
- **Knowledge Base:** `knowledge_base/documents/` — 2 PDF documents ingested
- **No FAO-56 or irrigation-specific documents** in knowledge base currently

### 4.7 Error Handling
- `MCPToolResult.error(message)` returns error with `isError=True`
- Agent handler checks `isError` flag from tool results
- Tool execution has configurable timeout (default 15s)
- **Assessment:** Adequate for irrigation tool integration

---

## 5. Existing Components Reusable

| Component | File | Reuse Purpose |
|---|---|---|
| `ToolRegistry` | `app/mcp/core/tool_registry.py` | Register irrigation tool |
| `MCPToolResult` | `app/mcp/core/types.py` | Return structured results |
| `ToolExecutionContext` | `app/mcp/core/context.py` | Farm scoping & auth |
| `IntentRouter` | `app/agents/intent_router.py` | Route irrigation queries |
| `CapabilityRegistry` | `app/agents/capability_registry.py` | Register capability |
| `HandlerResult` | `app/agents/handlers.py` | Handler response format |
| `Settings` | `app/core/config.py` | Configuration management |
| `Farm` model | `app/models/farm.py` | Farm lat/lon/area/crop_type |
| `WeatherCache` model | `app/models/weather_cache.py` | Cache weather data |
| `Recommendation` model | `app/models/recommendation.py` | Store irrigation recommendations |
| `FarmLog` model | `app/models/farm_log.py` | Record irrigation events |
| Weather tool | `app/mcp/tools/weather_tool.py` | Fetch OWM data |
| Database tool | `app/mcp/tools/database_tool.py` | Query telemetry |
| RAG tool | `app/mcp/tools/rag_tool.py` | Knowledge retrieval |
| `register_all_tools()` | `app/mcp/tools/__init__.py` | Tool registration entry |

---

## 6. Missing Components

| Component | Priority | Description |
|---|---|---|
| pyfao56 dependency | P0 | Library not installed |
| FAO56IrrigationService | P0 | Calculation service wrapping pyfao56 |
| IrrigationDecisionService | P1 | Decision logic layer |
| MD2 crop parameters | P0 | Pineapple-specific Kc, Kcb, Zr, p values |
| Soil parameters config | P0 | FC, WP, initial moisture for farm plots |
| Weather data adapter | P0 | Convert OWM → pyfao56 Weather format |
| ETo estimation module | P0 | Handle missing Srad via Hargreaves or Rs estimation |
| Irrigation tool | P0 | MCP tool `irrigation.analyze_need` |
| Irrigation intent | P0 | IntentRouter patterns |
| Irrigation capability | P0 | CapabilityRegistry entry |
| Irrigation handler | P0 | Handler in handlers.py |
| Irrigation API endpoint | P1 | REST API for dashboard |
| Irrigation simulation model | P1 | DB model for storing runs |
| Solar radiation estimation | P0 | From Tmax/Tmin per FAO-56 Eq. 50 |
| Farm elevation config | P0 | Settings for station elevation |

---

## 7. Integration Points

1. **Tool Registration:** Add to `app/mcp/tools/__init__.py` → `register_irrigation_tools()`
2. **Intent Router:** Add `IRRIGATION_ANALYSIS` intent with Vietnamese patterns
3. **Capability Registry:** Add `irrigation.analyze` capability
4. **Handler:** Add irrigation handler in `app/agents/handlers.py`
5. **Config:** Add irrigation-specific settings to `app/core/config.py`
6. **API:** Add irrigation endpoints to `app/api/v1/`
7. **Models:** Add irrigation simulation result model

---

## 8. Data Availability Matrix

| Data Type | Source | Available | Quality | Notes |
|---|---|---|---|---|
| Air Temperature | IoT + OWM | ✅ | Good | Both sources |
| Air Humidity | IoT + OWM | ✅ | Good | Single value, not min/max |
| Solar Radiation | Neither | ❌ | N/A | Must estimate |
| Wind Speed | OWM only | ⚠️ | API-dependent | Not from local sensor |
| Rainfall | OWM only | ⚠️ | API-dependent | No local rain gauge |
| Soil Moisture | IoT | ⚠️ | **Unit unverified** | See §2.2 |
| Soil FC/WP | None | ❌ | N/A | Must configure |
| Irrigation Records | FarmLog | ⚠️ | Unstructured | No mm depth field |
| Farm Coordinates | Farm model | ✅ | Good | lat/lon available |
| Farm Area | Farm model | ✅ | Good | area_m2 available |
| Crop Type | Farm model | ✅ | Good | Default "pineapple" |

---

## 9. Technical Risks

| Risk | Severity | Mitigation |
|---|---|---|
| Missing solar radiation → inaccurate ETo | High | Use Hargreaves-Samani or Rs estimation with quality flag |
| Soil moisture unit unknown → cannot validate Dr | High | Provide conversion interface, mark UNIT_UNVERIFIED |
| No field calibration for MD2 parameters | High | Use literature values, mark LITERATURE_REFERENCE |
| OWM free tier rate limits | Medium | Cache weather data, use WeatherCache model |
| No rain gauge → inaccurate water balance | High | Rely on OWM rainfall, flag DATA_SOURCE_API |
| pyfao56 version compatibility | Low | Pin version, test in Docker |
| Long pineapple growth cycle (16-18 months) | Medium | Careful growth stage mapping needed |

---

## 10. Unverified Assumptions

1. `soil_moisture` in telemetry is volumetric water content (%VWC) — **NOT VERIFIED**
2. Sensor depth is within root zone — **NOT VERIFIED**  
3. OpenWeatherMap rainfall accuracy for the farm location — **NOT VERIFIED**
4. Farm elevation (assumed sea level area near HCMC) — **NOT VERIFIED**
5. Single soil type across farm — **ASSUMED**
6. No significant surface runoff — **ASSUMED for initial model**

---

## 11. Files/Modules Expected to Change

### New Files
- `backend/app/services/irrigation/` — New service package
- `backend/app/mcp/tools/irrigation_tool.py` — New MCP tool
- `backend/app/schemas/irrigation.py` — Pydantic schemas
- `backend/tests/irrigation/` — Test suite
- `docs/irrigation/` — Documentation

### Modified Files
- `backend/requirements.txt` — Add pyfao56 dependency
- `backend/app/mcp/tools/__init__.py` — Register irrigation tools
- `backend/app/agents/intent_router.py` — Add irrigation intent
- `backend/app/agents/capability_registry.py` — Add irrigation capability
- `backend/app/agents/handlers.py` — Add irrigation handler
- `backend/app/core/config.py` — Add irrigation config settings
