# Kế Hoạch Tái Cấu Trúc Hệ Thống (Refactor Plan)
**Chuyển Đổi Sang Kiến Trúc Agent Skills + Standardized Tools + Safety Guardrails**

**Dự án:** Smart Farm AI Agent Hỗ Trợ Canh Tác Dứa MD2  
**Vị trí tài liệu:** `docs/architecture/refactor-plan.md`  
**Ngày lập:** 16/10/2026  
**Trạng thái:** PHÊ DUYỆT & SẴN SÀNG TRIỂN KHAI

---

## 1. Mục Tiêu & Nguyên Tắc Tái Cấu Trúc (Core Principles)

1. **Phân tách trách nhiệm triệt để (Separation of Concerns):**
   - **Agent Orchestrator:** Điều phối vòng đời, duy trì trạng thái hội thoại và bảo đảm luôn kết thúc có câu trả lời kiểm soát.
   - **Skills:** Định nghĩa quy trình nghiệp vụ độc lập, tuần tự theo đặc tả [agentskills.io](https://agentskills.io/specification).
   - **Tools:** Thực thi kỹ thuật xác định (deterministic execution), có typed input/output schema, timeout, structured logging.
   - **Domain Services:** Xử lý tính toán khoa học chuyên sâu (FAO-56 Penman-Monteith, mô hình cân bằng nước).
   - **Safety & Guardrails:** Kiểm soát an toàn cảm biến và liên động phần cứng IoT độc lập với LLM.
   - **Knowledge Base (RAG):** Cung cấp bằng chứng khoa học có kiểm chứng trích dẫn, tuyệt đối không bịa đặt nguồn.
2. **Tương thích mô hình biên (Edge-ready for Qwen2.5 1.5B Instruct):**
   - Ưu tiên routing xác định (Deterministic routing) và quy trình tuần tự.
   - Hạn chế sinh Tool Call tự do nhiều bước dễ gây lặp vô hạn hoặc dừng đột ngột mà không có câu trả lời cuối cùng.
   - Giảm tải context bằng nguyên lý **Progressive Disclosure** (chỉ tải metadata ban đầu, nạp nội dung chi tiết của Skill khi kích hoạt).
3. **Bảo toàn tính tương thích ngược (100% Backward Compatibility):**
   - Không phá vỡ REST API hay WebSocket endpoint hiện có của Frontend (`/api/v1/chat/*`).
   - Giữ nguyên các module đã được kiểm thử tốt (`app/services/irrigation/`, `app/rag/`).

---

## 2. Cấu Trúc Thư Mục Mục Tiêu (Target Project Structure)

Điều chỉnh theo cấu trúc thực tế của repository hiện tại:

```
backend/
├── app/
│   ├── agents/
│   │   ├── farm_agent.py             # Agent chính tích hợp Skill Orchestrator
│   │   ├── orchestrator.py           # Bộ điều phối Workflow State Machine mới
│   │   ├── intent_router.py          # Deterministic Intent & Skill Router
│   │   ├── skill_registry.py         # Quản lý phát hiện & đăng ký Skills
│   │   ├── skill_loader.py           # Nạp Progressive Disclosure cho Skills
│   │   ├── execution_state.py        # Quản lý Execution Context, Trace ID & Steps
│   │   ├── response_builder.py       # Tổng hợp câu trả lời cuối cùng & Fallback
│   │   ├── prompts.py                # System Prompts tối ưu cho Qwen & GPT-5
│   │   └── handlers.py               # (Duy trì tương thích ngược trong quá trình di trú)
│   │
│   ├── skills/                       # Thư mục Skills chuẩn hóa (agentskills.io)
│   │   ├── irrigation-advisor/
│   │   │   ├── SKILL.md              # Đặc tả quy trình tư vấn tưới tiêu dứa MD2
│   │   │   └── references/           # Bảng tra cứu tham số Kc, soil water capacity
│   │   ├── sensor-validation/
│   │   │   └── SKILL.md              # Quy trình kiểm định chất lượng số đo IoT
│   │   ├── weather-analysis/
│   │   │   └── SKILL.md              # Phân loại đo đạc, dự báo & tính bốc thoát hơi
│   │   ├── rag-evidence/
│   │   │   └── SKILL.md              # Quy trình trích xuất & xác thực bằng chứng RAG
│   │   ├── pineapple-md2-expert/
│   │   │   └── SKILL.md              # Chuyên gia sinh lý CAM & kỹ thuật canh tác dứa
│   │   ├── disease-advisor/
│   │   │   └── SKILL.md              # Hướng dẫn chẩn đoán sâu bệnh dứa MD2
│   │   └── iot-control-safety/
│   │       └── SKILL.md              # Quy trình kiểm soát an toàn & xác nhận lệnh IoT
│   │
│   ├── tools/                        # Standardized Tools Layer
│   │   ├── base.py                   # Standardized Tool Contract (ToolResult, ToolStatus)
│   │   ├── fao56_tool.py             # Wrapper chuẩn hóa cho tính toán FAO-56
│   │   ├── sensor_tool.py            # Wrapper chuẩn hóa truy vấn cảm biến kèm metadata
│   │   ├── weather_tool.py           # Wrapper thời tiết phân định measured vs forecast
│   │   ├── rag_tool.py               # Wrapper tìm kiếm RAG kèm citation verification
│   │   └── iot_control_tool.py       # Wrapper điều khiển IoT qua Safety Interlocks
│   │
│   ├── guardrails/                   # Safety & Validation Layer
│   │   ├── sensor_guardrail.py       # Kiểm tra giới hạn vật lý, độ tươi, outlier
│   │   ├── iot_safety_interlock.py   # Ràng buộc thời tiết, độ ẩm đất, runtime limit
│   │   └── citation_guardrail.py     # Đối chiếu trích dẫn tài liệu RAG thực tế
│   │
│   ├── services/
│   │   └── irrigation/               # Giữ nguyên toàn bộ logic toán học & nông học
│   │       ├── fao56_service.py
│   │       ├── crop_parameters.py
│   │       └── decision_service.py
│   │
│   └── mcp/                          # Tương thích với MCP Protocol hiện có
│       └── core/tool_registry.py     # Vá lỗi error handling và tích hợp standardized tools
│
└── tests/
    ├── unit/                         # Unit tests cho Registry, Loader, Tools, Guardrails
    ├── integration/                  # 10 kịch bản tích hợp kiểm thử toàn diện
    └── evaluation/                   # Đánh giá so sánh Baseline vs Skills
```

---

## 3. Lộ Trình Triển Khai (Phase-by-Phase Roadmap)

### Bước 1: Chuẩn Hóa Tool Contracts & Safety Guardrails
- Tạo `app/tools/base.py` định nghĩa hợp đồng trả về thống nhất:
  ```json
  {
    "status": "success | partial_success | invalid_input | missing_data | unavailable | timeout | unauthorized | execution_error",
    "data": { ... },
    "error": null,
    "metadata": {
      "source": "sensor_api | openweathermap | fao56_model | qdrant_rag",
      "timestamp": "ISO-8601",
      "quality": "validated | unverified | estimated"
    }
  }
  ```
- Xây dựng các Guardrails: `SensorGuardrail`, `IoTSafetyInterlock`, `CitationGuardrail`.
- Triển khai các công cụ chuẩn hóa: `fao56_tool.py`, `sensor_tool.py`, `weather_tool.py`, `rag_tool.py`, `iot_control_tool.py`.
- Khắc phục lỗi bắt ngoại lệ trong `app/mcp/core/tool_registry.py` để đảm bảo test chạy độc lập không phụ thuộc DB container.

### Bước 2: Xây Dựng Hệ Thống Skills Chuẩn Hóa
- Xây dựng `app/agents/skill_registry.py`:
  - Khám phá thư mục skills trong `app/skills/`.
  - Phân tích YAML Frontmatter của từng `SKILL.md`.
  - Kiểm tra tính hợp lệ của `name`, `description`, `version`, `tools_required`.
  - Ngăn chặn triệt để path traversal.
- Xây dựng `app/agents/skill_loader.py`:
  - Cơ chế **Progressive Disclosure**: Chỉ load metadata vào Router. Khi Skill được kích hoạt mới nạp toàn văn `SKILL.md` hoặc các references liên quan.
- Xây dựng 7 thư mục Skills theo đặc tả `agentskills.io`:
  1. `irrigation-advisor`
  2. `sensor-validation`
  3. `weather-analysis`
  4. `rag-evidence`
  5. `pineapple-md2-expert`
  6. `disease-advisor`
  7. `iot-control-safety`

### Bước 3: Hoàn Thiện Agent Orchestration Layer
- Xây dựng `app/agents/execution_state.py`: Lưu trữ trạng thái thực thi của Agent, danh sách trace các công cụ đã gọi, ngân sách bước (max steps = 5), timeout, và session trace ID.
- Xây dựng `app/agents/response_builder.py`: Tổng hợp phản hồi cuối cùng dựa trên kết quả Tools + Evidence, có cơ chế Fallback tạo câu trả lời khi LLM gặp sự cố hoặc timeout.
- Xây dựng `app/agents/orchestrator.py`: Kết nối User Query → Skill Selection → Progressive Loading → Tool Execution → Safety Validation → Response Synthesis.
- Tích hợp liền mạch vào `FarmAgent` trong `app/agents/farm_agent.py`.

### Bước 4: Kiểm Thử & Đánh Giá Thực Nghiệm (Testing & Evaluation)
- Viết Unit Tests kiểm tra từng thành phần độc lập (Registry, Loader, Tools, Guardrails).
- Viết Integration Tests thực hiện đúng 10 Test Cases theo yêu cầu.
- Thiết lập thử nghiệm so sánh (Comparative Evaluation) giữa Baseline Agent (cũ) và Agent tích hợp Skills (mới) trên 10 tiêu chí kỹ thuật:
  1. Intent accuracy
  2. Skill selection accuracy
  3. Tool selection accuracy
  4. Task completion rate
  5. Citation validity
  6. Numerical correctness
  7. Unsafe action rate
  8. Final response rate
  9. Latency
  10. Token usage

---

## 4. Quản Trị Rủi Ro & Chiến Lược Migration

| Rủi Ro | Mức Độ | Biện Pháp Kiểm Soát & Khắc Phục |
|---|---|---|
| Phá vỡ API cũ của Frontend | Cao | Giữ nguyên API contract của `/api/v1/chat/*`, trả về đúng cấu trúc `ChatResponse` và streaming tokens quen thuộc. |
| Qwen2.5 1.5B bị quá tải prompt context | Cao | Sử dụng Progressive Disclosure; không bao giờ nạp cùng lúc 7 skills; chỉ nạp nội dung của duy nhất Skill đang kích hoạt; giữ prompt ngắn gọn (<1000 tokens). |
| Lặp vô hạn khi gọi Tool | Trung bình | Đặt cứng `max_steps = 5` trong `ExecutionState`; mỗi công cụ chỉ được gọi tối đa 1 lần/bước xử lý; phát hiện chu trình gọi lặp lại. |
| Mất kết nối DB trong test độc lập | Trung bình | Vá lỗi `tool_registry.py` để xử lý gracefully khi DB ngoại vi không sẵn sàng; bổ sung mock dữ liệu trong test suite. |
| Thao tác IoT ngoài ý muốn | Rất cao | Áp dụng `IoTSafetyInterlock` độc lập với LLM; mọi lệnh `device.control` đều qua xác nhận 2 bước (`pending_confirmation`) và kiểm tra điều kiện an toàn sinh học/vật lý. |
