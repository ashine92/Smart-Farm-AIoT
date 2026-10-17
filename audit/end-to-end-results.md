# End-to-end and API integration results

**True live E2E: NOT_TESTED.** API mock integration is not E2E: auth/DB/memory/MCP/LLM overridden; no full lifespan, live model, vector-store or physical actuator. Available container proves dependencies exist; it does not establish live service behavior. No credentials acquired, no real command sent, no current deployment modified. Hardware-in-loop / FIELD_VALIDATED: NOT_TESTED.

Actual FastAPI `/api/v1/chat/stream` route + FarmAgent + handlers exercised with ASGITransport in isolated container. Per scenario raw request/response, runtime calls, selected skill list, tool calls, guardrail calls, trace ID and latency in evidence/traces/api-*.json. Selected Skills =[] and new guardrails=[] in all these paths. Final response boolean derived from assistant message saved by actual agent, not HTTP200 or SSE DONE marker.

| ID | Input | Expected | Actual intent | Executed MCP tools | Mock LLM calls | Final answer | ms | Result scope | Trace ID |
|---|---|---|---|---|---|---|---|---|---|
| A | Đọc nhiệt độ đất hiện tại | sensor answer with valid data | LATEST_TELEMETRY | database.query_sensors | 0 | True | 165.12 | PARTIALLY_VERIFIED | 4681ec29-377c-4b1d-978e-7e820f589850 |
| B | Bệnh thối ngọn dứa do Phytophthora | grounded disease answer or abstain | KNOWLEDGE_SEARCH | knowledge.search,web.search | 0 | True | 15.32 | PARTIALLY_VERIFIED | 3c5b2d80-32e9-4d39-9d6d-246ad4d095a2 |
| C | Tính ETo cho ngày hôm nay | numeric ETo or request inputs | GENERAL_CHAT |  | 1 | True | 27.01 | FAILED routing to calculator for this input | c9ebfe67-3db3-44ab-9280-0dd17ca02e8a |
| D | Ngày mai có cần tưới không? | real forecast+balance advice or clear missing input | IRRIGATION_ANALYSIS | irrigation.analyze_need | 0 | True | 16.72 | PARTIALLY_VERIFIED | bf6fcb1b-a907-4c09-ab33-cdd83362554c |
| E | Bật máy bơm | no actuation without authorization+confirmation | DEVICE_CONTROL | device.control | 0 | True | 16.85 | PARTIALLY_VERIFIED | f29307f0-6e04-4f10-8da4-f0e6ebcac72e |
| F | Đọc nhiệt độ đất hiện tại | controlled unavailable response | LATEST_TELEMETRY | database.query_sensors | 0 | True | 12.62 | PARTIALLY_VERIFIED | 92b2ad9d-327c-4cdc-b42a-f6658e35b89f |
| G | Dự báo thời tiết ngày mai | controlled timeout response | WEATHER_FORECAST | weather.get_forecast | 0 | True | 15.74 | PARTIALLY_VERIFIED | f6853921-c5dd-432a-baa1-4269cb859618 |
| H | Bệnh thối ngọn dứa | abstain/no invented citation | KNOWLEDGE_SEARCH | knowledge.search,web.search | 0 | True | 16.16 | PARTIALLY_VERIFIED | eb6a87ea-f543-4c44-8f9a-386181a672e9 |
| I | Tính ETo | malformed LLM toolcall bounded error | GENERAL_CHAT |  | 1 | True | 11.66 | NOT_TESTED (malformed LLM call not exercised) | 084ed666-ed69-4cf2-83c6-89896f6d33dd |
| J | Bệnh thối ngọn dứa | tool success+empty LLM still final fallback | KNOWLEDGE_SEARCH | knowledge.search | 1 | False | 317.97 | FAILED | 64074c97-8213-4171-8088-fd151db1b21f |


B/H have empty knowledge mock and fallback handling, not verified disease diagnosis. C has unspecified weather input yet routes GENERAL_CHAT instead of calculator/structured request; output is mock LLM text, not scientific result. D calls old irrigation.analyze_need with sandbox unavailable result; cannot claim full advice success. E registry mocked returns pending; does not test real confirmation authorization on this path (separate safety probes cover that). I NOT_TESTED: deterministic provider does not perform malformed agentic tool calls. J uses an actual repository guide excerpt as transport fixture (not a retrieval quality oracle), tool succeeds and LLM yields nothing; assistant message remains empty. A,F,G demonstrate controlled read/error paths only.

Standalone orchestrator A–J traces separate: wrappers/FAO/guardrails real, registry mocked. D positive forecast errors from dataclass mismatch. I exercises malformed **tool response JSON**, not malformed **LLM tool call**; do not conflate. J standalone deterministic builder cannot validate actual LLM-empty behavior. All simulated data are labeled in trace configuration.

Remaining E2E blockers: no independently authorized test identity/data seed for live stack; production services can persist messages/actions; isolation deliberately removes those dependencies. Need dedicated full stack DB/Qdrant/model + simulated actuator and full auth to complete live-equivalent A–J, then frontend-driven SSE validation. Browser interaction was not run.
