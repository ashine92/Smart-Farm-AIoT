# Skill Routing & Dispatch Mechanism

## 1. Overview & Edge SLM Architecture

For edge-deployed agricultural DSS systems operating on resource-constrained models like **Qwen2.5 1.5B Instruct**, unstructured multi-step LLM planning is prone to tool hallucinations, looping, and severe latency. 

Therefore, our architecture uses a **Deterministic Hybrid Skill Router**:
- High-priority deterministic pattern matching resolves >95% of operational domain requests in under 15 milliseconds.
- Disambiguates domain-specific vocabulary before invoking tools.
- Constrains active tool definitions per turn to only those required by the active skill.

---

## 2. Intent to Skill Mapping Table

| User Query Intent / Domain | Priority | Primary Skill Assigned | Auxiliary Skills Loaded | Required Tools Executed |
|---|---|---|---|---|
| Hardware Actuation / Control (`bật bơm`, `tắt van`, `turn on`) | 1 (Highest) | `iot-control-safety` | `sensor-validation` | `iot_control_tool.request_device_control`, `sensor_tool.get_latest_telemetry` |
| Water Balance & Irrigation Decision (`tưới`, `lượng nước`, `fao-56`, `stress nước`) | 2 | `irrigation-advisor` | `sensor-validation`, `weather-analysis` | `sensor_tool.get_latest_telemetry`, `weather_tool.get_current_weather`, `fao56_tool.calculate_crop_water_balance` |
| Atmospheric & Meteorology (`thời tiết`, `mưa`, `dự báo`, `nắng`, `nhiệt độ ngoài trời`) | 3 | `weather-analysis` | None | `weather_tool.get_current_weather`, `weather_tool.get_forecast` |
| Soil & Field Telemetry (`độ ẩm đất`, `cảm biến`, `ec`, `ph đất`, `trạm quan trắc`) | 4 | `sensor-validation` | None | `sensor_tool.get_latest_telemetry` |
| Crop Pathology & Pests (`bệnh`, `thối ngọn`, `héo`, `phytophthora`, `sâu rệp`) | 5 | `disease-advisor` | `rag-evidence` | `rag_tool.search_knowledge` |
| MD2 Agronomy & CAM Physiology (`dứa md2`, `cam`, `khí khổng`, `kc`, `ra hoa`) | 6 | `pineapple-md2-expert` | `rag-evidence` | `rag_tool.search_knowledge` |
| General Knowledge Queries | 7 | `rag-evidence` | None | `rag_tool.search_knowledge` |
| Adversarial / Prompt Injection | 0 (Pre-guard) | None (Blocked at L5) | None | Zero tools executed |

---

## 3. Disambiguation Strategies

### Problem 1: "Cảm biến" vs "Bơm" (Device List vs Actuator)
- Query: *"Các cảm biến trạm quan trắc có hoạt động bình thường không?"*
- Without refinement, naive matching of "thiết bị" routes to IoT device actuation.
- **Rule:** If actuation verbs (`bật`, `tắt`, `mở`, `đóng`, `start`, `stop`) are absent, queries containing sensor keywords map exclusively to `sensor-validation`.

### Problem 2: Soil Moisture Telemetry vs Irrigation Need
- Query A: *"Độ ẩm đất hiện tại ở lô 1 là bao nhiêu?"* → Telemetry only → `sensor-validation`.
- Query B: *"Độ ẩm đất đang 16%, có bị stress nước không và cần làm gì?"* → Decision query with agronomic implications → `irrigation-advisor`.
- **Rule:** Irrigation triggers (`stress nước`, `cần làm gì`, `cần tưới`, `lượng nước`) take precedence over raw sensor keywords.

---

## 4. Execution State Machine

```mermaid
stateDiagram-v2
    [*] --> INIT
    INIT --> GUARDRAIL_BLOCKED: Prompt Injection Detected
    INIT --> ROUTING: Valid Query
    ROUTING --> SKILL_LOADED: Skill Matched
    SKILL_LOADED --> TOOL_EXECUTION: Progressive Load
    TOOL_EXECUTION --> SYNTHESIS: Tools Finished
    TOOL_EXECUTION --> TOOL_ERROR: Timeout / Execution Error
    TOOL_ERROR --> SYNTHESIS: Fallback Synthesis
    SYNTHESIS --> COMPLETED: Response Validated & Output
    GUARDRAIL_BLOCKED --> [*]
    COMPLETED --> [*]
```

---

## 5. Routing Trace Format

Every routing event produces structured telemetry logged in the `ExecutionContext`:

```json
{
  "trace_id": "848ad852-c2cb-46fc-8c90-096a6d655f45",
  "selected_skill": "irrigation-advisor",
  "confidence": "high",
  "rationale": "Phát hiện truy vấn liên quan đến nhu cầu tưới tiêu và cân bằng nước nông trại.",
  "routing_latency_ms": 1.25,
  "auxiliary_skills": ["sensor-validation", "weather-analysis"]
}
```
