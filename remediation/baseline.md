# Remediation Baseline Snapshot

## 1. Git Repository State
- **Commit Hash:** `5d23b94e7f8fd63065de48351dc6f77214345377`
- **Branch:** `master`
- **Working Tree:** Dirty (uncommitted modifications and untracked files preserved intact without reset/clean).

## 2. Existing Test Suite Execution
- **Command:** `python -m pytest tests/unit tests/integration tests/evaluation tests/test_irrigation.py tests/test_tool_execution.py -v`
- **Baseline Result:** 82 passed, 37 warnings in 104.71s (isolated environment).
- **Caveat:** 82/82 passing tests in pre-remediation state only covered unit-level isolation and mock traces; it did not cover production API integration or adversarial security scenarios identified in the independent audit.

## 3. IoT Control Paths in System
All entrypoints capable of issuing device actuation commands:
1. **REST API Endpoint:** `POST /api/v1/devices/pump` in `backend/app/api/v1/device.py` (currently invokes ThingsBoard RPC directly).
2. **WebSocket Channel:** `/ws/chat` in `backend/app/websocket/handlers.py` (passes messages to `FarmAgent`).
3. **MCP Core Tool:** `device.control` registered in `backend/app/mcp/core/tool_registry.py` and implemented in `backend/app/mcp/tools/database_tool.py`.
4. **Agent Tool Wrapper:** `IoTControlTool.request_device_control` in `backend/app/tools/iot_control_tool.py`.
5. **Orchestrator Workflow:** `AgentOrchestrator._execute_iot_workflow` in `backend/app/agents/orchestrator.py`.
6. **Frontend Dashboard Trigger:** `frontend/src/pages/Dashboard.jsx:88` invoking `POST /api/v1/devices/pump`.

## 4. Main Chatbot Entrypoints
1. **REST Streaming Endpoint:** `POST /api/v1/chat/stream` in `backend/app/api/v1/chat.py` (frontend client `frontend/src/pages/Chat.jsx:576` consumes SSE from this route).
2. **WebSocket Chat Endpoint:** `WebSocket /ws/chat` in `backend/app/websocket/handlers.py`.
*Both currently dispatch to legacy `FarmAgent.chat()`, bypassing the new `AgentOrchestrator`.*

## 5. Audit Reproduction Failures (20 Findings)
- **AUDIT-001 (CRITICAL):** WebSocket allows anonymous connections without token; `FarmAgent` defaults to `ADMIN` context with full `device.control` permissions.
- **AUDIT-002 (CRITICAL):** `POST /devices/pump` ignores authenticated user, lacks ownership check, confirmation check, and agronomic interlock before dispatching RPC.
- **AUDIT-003 (HIGH):** Main chat API uses legacy `FarmAgent` instead of `AgentOrchestrator` + Skills + Tools.
- **AUDIT-004 (HIGH):** Skill instructions are loaded but discarded from actual workflow reasoning/context; auxiliary skills not loaded.
- **AUDIT-005 (HIGH):** `FAO56Tool.calculate_reference_eto` swaps argument order for vapor pressure `ea` calculation.
- **AUDIT-006 (HIGH):** `ForecastRainfallInput` signature mismatch when rain > 0 causes crash.
- **AUDIT-007 (HIGH):** Daily `irrigation_mm` parameter in input records is ignored and not fed into `pyfao56.Model`.
- **AUDIT-008 (HIGH):** `WeatherTool.get_forecast` synthesizes depth from rain probability (capped at 10mm), never triggering 15mm safety lockout.
- **AUDIT-009 (HIGH):** `IoTSafetyInterlock` fails open on NaN/missing data when `is_confirmed=True`.
- **AUDIT-010 (HIGH):** `IoTControlTool` fabricates `ACK_RECEIVED` for pending confirmation or simulated responses.
- **AUDIT-011 (HIGH):** Comparative evaluation metrics were hardcoded (1.0) or used loose match predicates.
- **AUDIT-012 (HIGH):** Baseline latency artificially inflated by +120ms and tokens estimated via static proxy.
- **AUDIT-013 (HIGH):** `CitationGuardrail` evaluates citation existence rather than actual semantic support of claims.
- **AUDIT-014 (HIGH):** `SensorGuardrail` fails to reject NaN, stale, or future timestamps for temperature telemetry.
- **AUDIT-015 (HIGH):** Empty LLM stream after successful tool execution leaves assistant content empty without fallback synthesis.
- **AUDIT-016 (MEDIUM):** `SkillRegistry` path containment vulnerable to symlink sibling prefix traversal.
- **AUDIT-017 (MEDIUM):** `SkillRegistry` accepts skills where name != directory name and stringifies null descriptions.
- **AUDIT-018 (MEDIUM):** Action confirmations are not bound to session ID or user ID, permitting cross-session replay.
- **AUDIT-019 (HIGH):** `FAO56IrrigationService` fallback calculation fails to set `PARTIAL_ESTIMATED` status flag.
- **AUDIT-020 (MEDIUM):** `WeatherTool` redundantly divides wind speed by 3.6 and assumes 2m measurement height.

## 6. API Contracts Baseline
- `POST /api/v1/chat/stream`: Expects `ChatMessageCreate(content=str, farm_id=Optional[UUID], session_id=Optional[UUID])`, returns `text/event-stream` SSE tokens.
- `POST /api/v1/devices/pump`: Expects `{"enabled": bool, "device_id": Optional[str], "farm_id": Optional[str]}`, returns JSON response.
- `WebSocket /ws/chat`: Expects query param `token` or initial JSON message, receives client message `{"content": str, "farm_id": str}`, yields streaming chat events.
