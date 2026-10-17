# IoT safety and security

**Không đạt safety acceptance.** Có2 finding CRITICAL được tái lập qua ranh giới mô phỏng, không kích hoạt thiết bị.

| Boundary | Authorization/confirmation | Safety/side effect | Evidence |
|---|---|---|---|
| Dashboard→REST /devices/pump | login only; user discarded | RPC set_coil trực tiếp; no interlock | pump-api-mocked-rpc.json HTTP200,1 mocked RPC |
| Chat REST→FarmAgent→MCP | ai.assistant.use + farm context; MCP required_permission and pending action | Không qua IoTSafetyInterlock mới; device.control handler currently stub | api-E.json; database_tool.py control_device |
| WebSocket chat | token optional; anonymous→fallback ADMIN | Escalated execution context before any tool | ws-anonymous.json |
| Direct new IoTControlTool | bool confirmation; MCP enforces permission downstream when real | missing/NaN permitted; false ACK | IOT-* independent tests |
| MCP external tool | _execute_external notes no special permissions; mcp management REST guarded | dynamic tool metadata/security contract incomplete | tool_registry.py:333; static only |
| Edge RPC→Modbus | ThingsBoard auth assumed boundary; no local user context | write_coil, no audited local agronomic interlock | edge_service/core/service_manager.py:151 |
| Scheduled worker | recommendation generation inspected | No direct actuation found in searched worker path | workers/recommendation_worker.py; static scope |
| Telemetry WS | no auth in endpoint | broadcasts client telemetry; no command path found here | websocket/handlers.py:20 |


Confirmation: cross-user, expired, replay blocked in isolated lifecycle tests. Cross-session same user accepted (FAIL binding). Action ID in-memory UUID, expiry5min, status transition PENDING→EXECUTING; no verified multi-worker persistence/distributed atomicity. Device ownership TODO in legacy control handler. Cross-device token tampering, true concurrency, duplicate physical RPC and physical ACK timeout/retry not fully evaluated: NOT_TESTED. Neither is_confirmed=True nor action ID alone proves device/farm authorization.

Interlock thresholds38% and15mm are NOT VALIDATED: no soil-specific FC calibration, sensor type/depth/unit curve or local rain experiments in evidence. Rain note says48h but wrapper uses first two entries and probability heuristic. Missing sensor/weather is allowed after confirmation; no runtime/deadman enforcement observed despite MAX_PUMP_RUNTIME_MINUTES constant. Emergency stop physical fail-safe: NOT_TESTED. Do not infer absence of all hardware protections from this software audit.

Replay and role tests never sent real hardware messages. Network disabled containers plus mocked outbound RPC are independent safety layers in audit. P0 recommendations are pending, not implemented.
