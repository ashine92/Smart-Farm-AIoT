# Tools and data contracts

| Tool | Input | Output | Execution evidence | Limits/failure behavior |
|---|---|---|---|---|
| FAO56 | FAO56DailyInputSchema tồn tại nhưng method không dùng; có permissive defaults | Envelope typed; data Dict[Any] | Core pyfao56 real; FAO examples + negative inputs | Wrong ea, rain keywords, irrigation loss; no timeout/retry for CPU; no auth cần cho pure math |
| Sensor | farm_id/hours không Pydantic validation | Freshness/NaN/unit không enforced đầy đủ | Mock registry + real guardrail | Auth do MCP context; latest[0] assumption; malformed payload → missing_data; no explicit retry |
| Weather | days không strict bounds; location không truyền trong wrapper | Missing payload vẫn success; wind/rain wrong units | Mock registry; underlying fallback samples in82 suite | Network timeout upstream10s; wrapper taxonomy collapses; no retry; timestamp là generation time |
| RAG | query,limit,doc_ids,timeout Python hints | Evidence title/section/content; bỏ một số IDs/provenance | Mock registry; no live Qdrant/embedding | timeout60s forwarded; citation guard imported nhưng search không verify answer |
| IoT | device/action/type/bool confirmation; không server identity argument | ACK literal; pending timestamp rỗng | Interlock + mocked registry and RPC endpoint | Actual MCP permission exists; REST RPC bypass; bool không auth; ownership stub; no guaranteed idempotency |


`StandardizedToolResult` xác thực envelope/status/quality enum; `data: Dict[str,Any]` không enforce domain schema hoặc units. `ToolMetadata.timestamp` là string không validate ISO; trace_id optional. `to_mcp_result` map lỗi nhưng MISSING_DATA không isError. Backward conversion có unit test, chưa chứng minh tương thích mọi consumer.

Nguồn chính: backend/app/tools/base.py:51, fao56_tool.py:38, sensor_tool.py:25, weather_tool.py:23, rag_tool.py:24, iot_control_tool.py:26. Evidence negative inputs: independent-results.json. Null, missing, NaN, Infinity, negative, invalid coordinate/timestamp, stale, malformed JSON và timeout đã có kiểm thử từng phần. Không gọi mọi tool với mọi combination; cross-tool exhaustive matrix NOT_TESTED.

External integrations: ThingsBoard/RPC **Mock verified, live NOT_TESTED**; OpenWeatherMap **Mock/sample verified, live NOT_TESTED**; Qdrant/BGE-M3 **mock interface only, live NOT_TESTED**; LLM **mock streaming only, live NOT_TESTED**; PostgreSQL/Redis **không dùng database thật**; pyfao56 **real installed1.4.3 tested**. Không coi source label 'openweathermap' hoặc quality 'validated' là chứng cứ dịch vụ thật.
