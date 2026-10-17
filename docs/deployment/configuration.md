# Deployment & Configuration Guide

This guide describes how to configure, run, monitor, and maintain the Smart Farm AI Agent system in development and production environments.

---

## 1. Environment Configuration

All settings are managed via Pydantic `BaseSettings` in `backend/app/core/config.py` and can be overridden via `.env` file or environment variables.

### Key Environment Variables

```ini
# Application
PROJECT_NAME="Smart Farm AIoT System"
DEBUG=false
ENVIRONMENT="production"

# LLM Providers (Selectable)
LLM_PROVIDER="azure" # "azure", "openai", "qwen"
OPENAI_API_KEY="sk-..."
AZURE_OPENAI_ENDPOINT="https://..."
AZURE_OPENAI_API_KEY="..."
AZURE_OPENAI_DEPLOYMENT="gpt-4o"

# Local Edge Model (Qwen2.5 1.5B)
QWEN_MODEL_PATH="/models/Qwen2.5-1.5B-Instruct-GGUF"
QWEN_DEVICE="cpu" # or "cuda"

# IoT Broker & Platform
THINGSBOARD_URL="http://thingsboard:8080"
THINGSBOARD_TOKEN="demo_token"
MQTT_BROKER_HOST="localhost"
MQTT_BROKER_PORT=1883

# Vector Database (Qdrant)
QDRANT_HOST="localhost"
QDRANT_PORT=6333
QDRANT_COLLECTION="farm_knowledge_md2"

# Agronomic Parameters (FAO-56 MD2 Pineapple)
DEFAULT_FARM_LATITUDE=10.25
DEFAULT_FARM_ELEVATION_M=50.0
SOIL_SATURATION_THRESHOLD_PCT=38.0
RAIN_LOCKOUT_THRESHOLD_MM=15.0
ACTION_CONFIRMATION_TIMEOUT_MINUTES=5
```

---

## 2. Running Locally

### 2.1. Prerequisites
- Python 3.12+ installed
- PostgreSQL & Qdrant running locally or via Docker

### 2.2. Install Dependencies
```bash
cd backend
python -m pip install -r requirements.txt
```

### 2.3. Run Development Server
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Interactive API documentation will be available at `http://localhost:8000/docs`.

---

## 3. Automated Test Execution

The system provides 82 comprehensive automated test cases across 7 test suites:

```bash
cd backend

# Run all test suites
python -m pytest tests/unit tests/integration tests/evaluation tests/test_irrigation.py tests/test_tool_execution.py -v

# Run Phase 7 Integration Test Cases (10 cases)
python -m pytest tests/integration/test_orchestration_cases.py -v

# Run Comparative Evaluation (Baseline vs Skills Agent)
python -m pytest tests/evaluation/test_comparative_eval.py -v -s
```

---

## 4. Observability & Execution Telemetry

Every request executed through `FarmAgentOrchestrator` generates structured JSON execution traces:
- **`trace_id`**: Universal UUIDv4 correlating the turn across IoT, RAG, and FAO-56 services.
- **`step_count` & `max_steps`**: Prevents infinite tool loops.
- **`tool_traces`**: Captures tool inputs, durations in milliseconds, outputs, and status.

### Reading Execution Traces in Logs:
```
INFO:app.agents.skill_router:[SkillRouter] Query: 'Ngày mai có cần tưới cho vườn dứa...' → Skill: irrigation-advisor (conf=high, aux=['sensor-validation', 'weather-analysis'], 1.25ms)
INFO:app.agents.orchestrator:[Trace: 848ad852] Tool 'sensor_tool.get_latest_telemetry' took 4.2ms -> status: success
INFO:app.agents.orchestrator:[Trace: 848ad852] Tool 'weather_tool.get_current_weather' took 8.1ms -> status: success
INFO:app.agents.orchestrator:[Trace: 848ad852] Tool 'fao56_tool.calculate_crop_water_balance' took 1.9ms -> status: success
```

---

## 5. Rollback & Migration Plan

If rollback to the legacy agent loop is ever required:
1. The legacy Semantic Kernel endpoints remain completely intact under `app/services/farmagent.py` and `app/agents/legacy/`.
2. Setting `USE_SKILLS_ORCHESTRATOR=false` in environment variables redirects incoming `/chat` endpoints back to the legacy agent loop.
3. No database schema migration is required; the tool contracts preserve full backward compatibility with `MCPToolResult`.
