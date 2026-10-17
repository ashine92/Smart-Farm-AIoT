# Phase 7 – AI Agent & Tool Calling Integration

**Date:** 2026-10-16  
**Status:** COMPLETED  
**Agent Architecture:** Semantic Kernel + Deterministic IntentRouter + MCP Tool Pipeline  

---

## 1. Overview

The AI Agent integration guarantees zero-hallucination decision support. The LLM is never permitted to guess crop coefficients, invent formulas, or estimate water depths. All quantitative outputs originate strictly from `irrigation.analyze_need`.

---

## 2. Intent Routing (Qwen 1.5B & Local Path)

In `app/agents/intent_router.py`:
- **Enum:** `Intent.IRRIGATION_ANALYSIS`
- **Lane:** `Lane.SIMPLE`
- **Pattern Matcher:**
  ```python
  (re.compile(
      r'(?:có\s*cần\s*tưới|cần\s*tưới\s*(?:không|nước|cho\s*dứa)|tư\s*vấn\s*tưới|khuyến\s*nghị\s*tưới'
      r'|nhu\s*cầu\s*tưới|lập\s*lịch\s*tưới|lượng\s*nước\s*tưới|tưới\s*bao\s*nhiêu'
      r'|khi\s*nào\s*(?:thì\s*)?tưới|cây\s*(?:dứa\s*)?có\s*(?:bị\s*)?thiếu\s*nước|vườn\s*(?:dứa\s*)?.*có\s*cần\s*tưới'
      r'|thiếu\s*nước|cân\s*bằng\s*nước|fao\s*-?\s*56|pyfao56|irrigation|water\s*balance)',
      re.IGNORECASE
  ), Intent.IRRIGATION_ANALYSIS, _extract_irrigation_entity)
  ```
- **Entity Extraction (`_extract_irrigation_entity`):**
  Extracts zone name (e.g., "khu A", "khu 1", "lô 2") into `plot_id` (`MD2_ZONE_A`, `MD2_ZONE_1`, etc.).

---

## 3. Capability Registry Registration

In `app/agents/capability_registry.py`:
```python
"irrigation.analyze": Capability(
    name="irrigation.analyze",
    description="Phân tích nhu cầu tưới tiêu cho dứa MD2 theo mô hình cân bằng nước FAO-56",
    status=CapabilityStatus.ACTIVE,
    tools=["irrigation.analyze_need"],
    optional_inputs=["farm_id", "plot_id", "date", "irrigated_area_m2", "flow_rate_m3_h"],
    output_format="table",
)
```

---

## 4. Handler Synthesis (`handle_irrigation_analysis`)

In `app/agents/handlers.py`:
- Calls `tool_registry.execute("irrigation.analyze_need", tool_args)`.
- If error: returns structured error explaining the root cause (e.g. invalid date or missing data).
- On success: constructs an agronomic Vietnamese response:
  1. **Status badge:** `🟢 CHƯA CẦN TƯỚI` / `🟡 KHUYẾN NGHỊ TƯỚI` / `🔴 CẢNH BÁO THIẾU NƯỚC` / `🔵 ĐẤT THỪA NƯỚC`.
  2. **Detailed table:** $Dr$, $RAW$, $TAW$, $K_s$, $ET_0$, $ET_c$, $Rain$.
  3. **Dosage & Duration:** Net depth (mm), Gross depth (mm), Volume ($m^3$), Duration (minutes).
  4. **Weather Forecast & Rain Postponement notice.**
  5. **Sensor Telemetry note.**
  6. **Scientific Disclaimers & Provenance:**
     - Srad estimation notice.
     - MD2 `LITERATURE_REFERENCE` status (not yet calibrated on-farm).
     - Soil moisture `UNIT_UNVERIFIED`.
     - **SAFETY RULE:** "Hệ thống là công cụ hỗ trợ ra quyết định (Decision Support Tool). Tuyệt đối **không tự động kích hoạt máy bơm**. Người vận hành nông trại cần kiểm tra trực tiếp trước khi vận hành tưới."

---

## 5. RAG Integration for Domain Explanations

When a user asks conceptual or general agronomic questions (e.g., *"Hệ số Kc của dứa là bao nhiêu và tại sao lại thấp như vậy?"*):
- Intent router routes to `Intent.KNOWLEDGE_SEARCH` (`Lane.KNOWLEDGE`).
- RAG pipeline searches the knowledge base collection in Qdrant.
- Retrieves `knowledge_base/fao56_md2_pineapple_irrigation_guide.md`.
- Explains pineapple Crassulacean Acid Metabolism (CAM), nocturnal stomatal opening, and low $K_c$ ($0.30 - 0.50$) with cited sources.
