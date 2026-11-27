# 03. Nền Tảng AI Agent, 13 Skills, Bộ Nhớ 3 Tầng & Hybrid MCP (AI Platform Architecture)

## 1. Động Cơ Trung Tâm `FarmAgent` (`backend/app/agents/farm_agent.py`)

`FarmAgent` được xây dựng trên **Microsoft Semantic Kernel** (`semantic-kernel>=1.17.1`), vận hành song song hai động cơ suy luận với khả năng chuyển đổi nóng (Hot-switch) trên giao diện:
1. **Local SLM (`OllamaChatCompletion` — `qwen2.5:1.5b` / `qwen2.5:3b`)**: Tối ưu hóa cho máy chủ biên/cục bộ (CPU/GPU), kết hợp **Fast-Path Deterministic Intent Router**, **Dynamic BM25 Tool Shortlist** và bộ nén bằng chứng `_format_tool_evidence_for_qwen()` giúp phản hồi chính xác số liệu cảm biến mà không bị quá tải token.
2. **Cloud Frontier LLM (`AzureChatCompletion` — `gpt-5`)**: Vận hành quy trình Agentic RAG 4 pha với Native Function Calling đa bước.

---

## 2. Kiến Trúc Định Tuyến Ý Định, 13 Agent Skills & Dynamic BM25 Shortlist

```mermaid
flowchart LR
    Q["Câu hỏi / Giọng nói Người dùng"] --> GRD["GuardrailsEngine<br/>Chặn Prompt Injection & Kiểm tra RBAC"]
    GRD --> SR["SkillRouter + IntentRouter<br/>Phân loại Intent, Lane & 13 Skills"]
    SR --> MEM["3-Stage Memory<br/>TokenBudget + Episodic Few-Shot + BGE-M3 Facts"]
    MEM --> BM25["ToolShortlistBuilder (Dynamic BM25)<br/>Rút gọn 103 Tools -> Top-K Tools"]
    BM25 -->|Fast-Path / Tool Call| EXEC["ToolRegistry.execute()<br/>Kèm ToolExecutionContext & Interlock"]
    EXEC --> COMP["_format_tool_evidence_for_qwen()<br/>Nén dữ liệu & Tổng hợp Câu trả lời"]
```

### 2.1. Danh mục 13 Agent Skills Chuẩn `SKILL.md` (`backend/app/skills/`)
- **Nhóm Nông học & Bệnh hại Dứa MD2**: `pineapple-md2-expert`, `irrigation-advisor`, `farm-scientific-advisor`, `pineapple-disease-diagnosis`, `disease-advisor`.
- **Nhóm Thu thập Dữ liệu, Cảm biến & RAG**: `farm-data-acquisition`, `sensor-validation`, `weather-analysis`, `rag-evidence`, `farm-research`.
- **Nhóm Điều khiển An toàn, VietGAP & Báo cáo**: `farm-controlled-actions`, `iot-control-safety`, `farm-report-automation`.

### 2.2. Kết hợp Fast-Path Deterministic & Model-Guided BM25 Tool Selection
- Khi `IntentRouter` nhận diện truy vấn có độ tin cậy cao (`confidence="high"`, ví dụ `LATEST_TELEMETRY`, `CURRENT_WEATHER`, `IRRIGATION_ANALYSIS`, `DEVICE_CONTROL`, `KNOWLEDGE_SEARCH`), hàm `_resolve_deterministic_tool_decision()` ánh xạ tức thì sang công cụ chuẩn trong **< 2ms** (kèm metadata `dynamic_bm25_shortlist`), loại bỏ hoàn toàn hiện tượng timeout khi chạy LLM trên CPU.
- Với các câu hỏi mở, `_qwen_model_guided_tool_selection()` sử dụng danh sách rút gọn Top-4 công cụ từ `ToolShortlistBuilder` để mô hình tự chọn tool dưới dạng JSON có kiểm soát.

---

## 3. Kiến Trúc Bộ Nhớ AI 3 Tầng (3-Stage Agent Memory — `backend/app/memory/`)

1. **Stage 1 — Hard Token-Budget Working Memory (`token_budget.py`)**:
   - Thay thế cách đếm từ thô sơ bằng bộ mã hóa BPE chuyên dụng `tiktoken` (`cl100k_base` / `o200k_base`).
   - Cưỡng chế công thức phân bổ ngân sách cứng:
     $$\text{Available Budget} = \text{Context Window Max} - (\text{System Prompt} + \text{Skills} + \text{Tools} + \text{Memory Facts} + \text{Safety Buffer})$$
   - Tự động cắt tỉa các đoạn tài liệu RAG điểm thấp và lịch sử chat cũ để bảo vệ cửa sổ ngữ cảnh.
2. **Stage 2 — Episodic Reflection Engine (`reflection_engine.py`)**:
   - Sau mỗi lượt gọi công cụ, hệ thống tự đánh giá và lưu bộ 4 kinh nghiệm `<Goal, Plan, Error/Outcome, Lesson Learned>` vào bảng `agent_reflections`.
   - Khi gặp câu hỏi có ngữ cảnh tương tự, `SkillRouter` tự động truy xuất Top-2 bài học quá khứ nạp vào prompt dưới dạng **Few-Shot Experience Replay**.
3. **Stage 3 — Hybrid Vector Semantic Fact Memory (`vector_store.py` & `api/v1/memory.py`)**:
   - Trích xuất tự động các sự thật dài hạn về trang trại (giống cây, diện tích, độ pH lô đất, thói quen canh tác) lưu song song vào PostgreSQL (`agent_memories`) và Qdrant (`farm_memories` với vector `BAAI/bge-m3`).
   - Hỗ trợ giao diện bảng **Xem / Thêm mới / Chỉnh sửa / Xóa** từng dòng Semantic Memory trực tiếp trong modal *Cài đặt Trợ lý* trên trang Chat.

---

## 4. Kiến Trúc Hybrid MCP (31 Internal Tools & 72 External Tools — `backend/app/mcp/`)

### 4.1. Ma trận 9 Nhóm Công cụ MCP Nội bộ (31 Internal Tools)
1. **IoT & Telemetry (`database_tool.py`)**: `database.query_sensors`, `database.get_devices`, `device.get_detail`, `pump.get_history`, `database.get_alarms`.
2. **Phân tích Cảm biến (`sensor_tool.py`)**: `sensor.statistical_analysis`, `sensor.detect_anomalies`, `sensor.spatial_correlation`.
3. **Thời tiết & Dự báo (`weather_tool.py`, `forecast_tool.py`)**: `weather.get_current`, `weather.get_forecast`, `forecast.predict_environment`.
4. **Cân bằng Nước FAO-56 (`irrigation_tool.py`)**: `irrigation.calculate_balance`, `irrigation.estimate_schedule`.
5. **Chẩn đoán Bệnh hại (`vision_tool.py`)**: `vision.diagnose_plant_disease`, `disease.recommend_treatment`, `disease.search_similar_cases`.
6. **RAG Tri thức Nông học (`rag_tool.py`, `document_tool.py`, `table_tool.py`, `toc_tool.py`)**: `knowledge.search`, `document.get`, `table.query`, `toc.query`.
7. **VietGAP & Truy xuất QR (`vietgap_tool.py`, `qr_tool.py`)**: `vietgap.log_activity`, `vietgap.query_records`, `vietgap.export_report`, `report.generate`, `qr.generate`.
8. **Quản trị Hệ thống (`user_tool.py`)**: `user.list`, `user.create` (HITL L2), `user.deactivate` (HITL L2).
9. **Điều khiển Chấp hành (`database_tool.py`)**: `device.control` (Bắt buộc Interlock & HITL L2), `schedule.set`, `emergency.stop`.

### 4.2. Phối hợp Đa Công cụ Phức hợp (Multi-Tool Chaining) & 72 External Tools
- Hỗ trợ chuỗi suy luận phối hợp **2 đến 4 MCP Tools** trong một lượt yêu cầu (ví dụ: `database.query_sensors` $\rightarrow$ `weather.get_forecast` $\rightarrow$ `irrigation.calculate_balance` $\rightarrow$ `device.control`).
- Tích hợp **9 Google Drive MCP Tools** (`https://drivemcp.googleapis.com/mcp/v1`) và **63 Notion MCP Tools** (`https://mcp.notion.com/mcp`) qua chuẩn **OAuth 2.0 + PKCE**.
