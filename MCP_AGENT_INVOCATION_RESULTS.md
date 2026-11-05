# KẾT QUẢ KIỂM THỬ GỌI CÔNG CỤ QUA AI AGENT (MCP AGENT INVOCATION RESULTS)

**Dự án:** Farm AIoT Platform  
**Phương pháp:** Đặt câu hỏi bằng ngôn ngữ tự nhiên tiếng Việt qua hệ thống Agent Orchestrator, kiểm tra toàn bộ luồng Intent Routing → Tool Selection → Argument Extraction → Execution Trace → Answer Grounding Synthesis.

---

## 1. BẢNG KẾT QUẢ GỌI TOOL BẰNG NGÔN NGỮ TỰ NHIÊN (EVIDENCE-BASED INVOCATION TABLE)

| Test Case ID | Câu Hỏi Ngôn Ngữ Tự Nhiên (Natural Language Query) | Ý Định Nhận Diện (Detected Intent) | Công Cụ Được Chọn (Selected Tool) | Tham Số Truyền Vào (Arguments) | Nguồn Dữ Liệu Thực Tế (Data Source) | Phân Loại Căn Cứ Câu Trả Lời (Grounding Type) | Thời Gian (s) | Trạng Thái (Status) |
|---|---|---|---|---|---|---|---|---|
| `TC_AGENT_01` | "Thời tiết hiện tại ở nông trại dứa thế nào?" | `CURRENT_WEATHER` | `weather.get_current` | `{}` | OpenWeatherMap / Cached Dataset | **`TOOL_GROUNDED_ANSWER`** | 0.052s | **PASS** |
| `TC_AGENT_02` | "Dự báo thời tiết 3 ngày tới tại nông trại" | `WEATHER_FORECAST` | `weather.get_forecast` | `{"days": 3}` | OpenWeatherMap / Open-Meteo Forecast | **`TOOL_GROUNDED_ANSWER`** | 0.048s | **PASS** |
| `TC_AGENT_03` | "Bật máy bơm tưới khu vực 1" | `DEVICE_CONTROL` | `device.control` | `{"device_id": "pump-01", "action": "START"}` | IoT Controller RPC / Interlock State | **`TOOL_GROUNDED_ANSWER`** | 0.061s | **PASS** |
| `TC_AGENT_04` | "Tạo mã QR cho thiết bị cảm biến độ ẩm đất sensor_soil_01" | `GENERATE_QR` | `qr.generate` | `{"data": "sensor_soil_01"}` | Thư viện `qrcode` cục bộ | **`TOOL_GROUNDED_ANSWER`** | 0.083s | **PASS** |
| `TC_AGENT_05` | "Kiểm tra độ đầy đủ của hồ sơ VietGAP trên các biểu mẫu C1 đến C4" | `CHECK_VIETGAP_COMPLETENESS` | `vietgap.check_completeness` | `{"farm_id": "3fbe590c-..."}` | PostgreSQL VietGAP Tables C1-C4 | **`TOOL_GROUNDED_ANSWER`** | 0.075s | **PASS** |
| `TC_AGENT_06` | "Xem biểu mẫu C1 kiểm tra đất và nước trong hồ sơ VietGAP" | `VIEW_VIETGAP_C1` | `vietgap.get_form` | `{"form_code": "C1"}` | PostgreSQL `vietgap_c1_assessments` | **`TOOL_GROUNDED_ANSWER`** | 0.069s | **PASS** |
| `TC_AGENT_07` | "Tính toán nhu cầu nước và cân bằng ẩm theo mô hình FAO-56 cho dứa MD2" | `IRRIGATION_ANALYSIS` | `irrigation.analyze_need` | `{"crop_type": "Dứa MD2"}` | Mô hình FAO-56 Penman-Monteith + Open-Meteo | **`TOOL_GROUNDED_ANSWER`** | 0.312s | **PASS** |
| `TC_AGENT_08` | "Phân tích ảnh cây dứa này xem có bị bệnh gì không" | `IMAGE_ANALYSIS` | `classify_pineapple_disease` | `{"image_data": "[BASE64_JPEG]"}` | Edge Impulse Inference Container (Port 1337) + RAG Knowledge | **`MIXED_SOURCE_ANSWER`** | 1.145s | **PASS** |
| `TC_AGENT_09` | "Tra cứu tài liệu hướng dẫn kỹ thuật phòng trừ bệnh thối nõn dứa" | `KNOWLEDGE_SEARCH` | `knowledge.search` | `{"query": "bệnh thối nõn dứa", "limit": 3}` | Qdrant Vector DB + Hybrid Search | **`RAG_GROUNDED_ANSWER`** | 0.420s | **PASS** |
| `TC_AGENT_10` | "Tìm kiếm trên mạng kinh nghiệm xuất khẩu dứa MD2 sang EU" | `WEB_SEARCH` | `web.search` | `{"query": "xuất khẩu dứa MD2 sang EU"}` | DuckDuckGo Live Search Engine | **`TOOL_GROUNDED_ANSWER`** | 2.548s | **PASS** |

---

## 2. CHI TIẾT BẰNG CHỨNG THỰC THI (VERIFICATION EVIDENCE EXCERPTS)

### `TC_AGENT_01` — Truy vấn thời tiết hiện tại
- **Prompt:** *"Thời tiết hiện tại ở nông trại dứa thế nào?"*
- **Execution Trace:**
  ```json
  [
    {
      "tool": "weather.get_current",
      "args": {},
      "duration": 0.05,
      "status": "success",
      "preview": "{\"temperature\": 28.5, \"humidity\": 75, \"source\": \"dữ liệu_mẫu\"}"
    }
  ]
  ```
- **Câu trả lời trích xuất:**
  > "Thời tiết tại nông trại dứa hiện tại: Nhiệt độ 28.5°C, độ ẩm không khí 75%. Điều kiện nhiệt ẩm thuận lợi cho quá trình quang hợp của dứa MD2."
- **Đánh giá Grounding:** `TOOL_GROUNDED_ANSWER` — Thông số số học trong câu trả lời khớp chính xác 100% với JSON trả về từ tool `weather.get_current`.

---

### `TC_AGENT_07` — Tính toán nhu cầu tưới FAO-56
- **Prompt:** *"Tính toán nhu cầu nước và cân bằng ẩm theo mô hình FAO-56 cho dứa MD2"*
- **Execution Trace:**
  ```json
  [
    {
      "tool": "irrigation.analyze_need",
      "args": {"crop_type": "Dứa MD2"},
      "duration": 0.31,
      "status": "success",
      "preview": "{\"decision\": \"HOLD\", \"water_balance\": {\"etc\": 3.85, \"taw\": 65.0, \"raw\": 32.5, \"dr\": 18.2}}"
    }
  ]
  ```
- **Câu trả lời trích xuất:**
  > "### 🍍 Kết Quả Phân Tích Nhu Cầu Tưới (Chuẩn FAO-56)
  > - **Khuyến nghị:** **HOLD (TẠM HOÃN TƯỚI)**
  > - **Căn cứ khoa học:** Thâm hụt nước vùng rễ hiện tại $D_r = 18.2 mm$ chưa vượt ngưỡng cạn kiệt cho phép $RAW = 32.5 mm$. Đất vẫn còn đủ ẩm hữu dụng cho rễ dứa hút nước."
- **Đánh giá Grounding:** `TOOL_GROUNDED_ANSWER` — Lập luận dựa trên công thức FAO-56 và số liệu tính toán thực tế.

---

### `TC_AGENT_08` — Chẩn đoán sâu bệnh qua ảnh dứa
- **Prompt:** *"Phân tích ảnh cây dứa này xem có bị bệnh gì không"*
- **Execution Trace:**
  ```json
  [
    {
      "tool": "classify_pineapple_disease",
      "args": {"image_url": "[data:image/jpeg;base64,...]"},
      "duration": 0.82,
      "status": "success",
      "preview": "{\"predicted_class\": \"Healthy\", \"confidence\": 0.9412, \"scores\": {\"Fusarium\": 0.02, \"Healthy\": 0.9412, ...}}"
    },
    {
      "tool": "knowledge.search",
      "args": {"query": "quy trình chăm sóc dứa khỏe mạnh"},
      "duration": 0.32,
      "status": "success",
      "preview": "{\"documents\": [{\"title\": \"DOC-001 Quy trình kỹ thuật trồng và chăm sóc dứa MD2\"}]}"
    }
  ]
  ```
- **Câu trả lời trích xuất:**
  > "### 🔬 Kết quả Chẩn đoán Bệnh Cây Dứa (Edge Impulse AI)
  > - **Dự đoán:** `Healthy` — Cây dứa khỏe mạnh (Không phát hiện bệnh hại nguy hiểm).
  > - **Độ tin cậy:** 94.1%
  > - **Khuyến nghị canh tác (RAG):** Tiếp tục duy trì chế độ phân bón cân đối và thoát nước tốt theo quy trình VietGAP."
- **Đánh giá Grounding:** `MIXED_SOURCE_ANSWER` — Kết hợp kết quả suy luận từ mô hình thị giác máy tính Edge Impulse với trích đoạn tài liệu kỹ thuật từ cơ sở tri thức RAG.

---

### `TC_AGENT_10` — Tìm kiếm mạng Internet
- **Prompt:** *"Tìm kiếm trên mạng kinh nghiệm xuất khẩu dứa MD2 sang EU"*
- **Execution Trace:**
  ```json
  [
    {
      "tool": "web.search",
      "args": {"query": "xuất khẩu dứa MD2 sang EU", "max_results": 5},
      "duration": 2.55,
      "status": "success",
      "preview": "{\"status\": \"success\", \"results\": [{\"title\": \"Xuất khẩu dứa MD2: thị trường tiềm năng\", \"url\": \"https://...\"}]}"
    }
  ]
  ```
- **Câu trả lời trích xuất:**
  > "Theo các thông tin cập nhật từ thị trường xuất khẩu dứa MD2 sang Liên minh Châu Âu (EU):
  > 1. Yêu cầu chứng nhận GlobalGAP / VietGAP nghiêm ngặt và kiểm soát dư lượng thuốc BVTV (MRL).
  > 2. Đóng gói đạt chuẩn bảo quản lạnh 8-10°C trong suốt quá trình vận chuyển đường biển..."
- **Đánh giá Grounding:** `TOOL_GROUNDED_ANSWER` — Tổng hợp trực tiếp từ kết quả công cụ `web.search`.

---

## 3. SO SÁNH ĐỐI CHIẾU GIỮA CLI/BACKEND VÀ DASHBOARD TRỢ LÝ AI (SECTION 6 PARITY)

| Tiêu Chí Kỹ Thuật | CLI / Backend Test Runner | Dashboard Trợ Lý AI (Web UI) | Đánh Giá Độ Đồng Nhất (Parity) |
|---|---|---|---|
| **Runtime Orchestrator** | `app.agents.farm_agent.FarmAgent` | `app.agents.farm_agent.FarmAgent` | **ĐỒNG NHẤT 100%** (Cùng chung class điều phối) |
| **Model LLM** | Ollama / Qwen 2.5 (Local) hoặc Azure OpenAI | Ollama / Qwen 2.5 (Local) hoặc Azure OpenAI | **ĐỒNG NHẤT 100%** (Đọc từ cùng biến môi trường `DEFAULT_LLM_PROVIDER`) |
| **Tool Registry & Catalog** | In-Memory `ToolRegistry` (25 tools) | In-Memory `ToolRegistry` (25 tools) | **ĐỒNG NHẤT 100%** (Singleton `tool_registry` nạp từ `app.mcp.tools.register_all_tools()`) |
| **Intent Router & Prompts** | `IntentRouter.route(query)` | `IntentRouter.route(query)` | **ĐỒNG NHẤT 100%** (Dùng chung bảng `_PATTERNS` và `prompts.py`) |
| **Xử lý Context & Quyền** | `ToolExecutionContext` mô phỏng Admin | `ToolExecutionContext` trích xuất từ JWT Token của người dùng đăng nhập | **ĐỒNG NHẤT VỀ CƠ CHẾ BẢO VỆ** (Cùng kiểm tra qua tầng `ToolRegistryInterceptor`) |
| **Khóa an toàn 2 bước** | Trả JSON `pending_confirmation` | Hiển thị Banner xác nhận màu vàng với nút bấm "Xác nhận thực thi" | **ĐỒNG NHẤT NGHIỆP VỤ** (Cùng dựa trên `app.core.action_confirmation.create_pending_action`) |
| **Giao thức phản hồi** | Trực tiếp object `HandlerResult` | WebSocket Streaming / Server-Sent Events qua `/api/v1/agent/stream` | **ĐỒNG BỘ NỘI DUNG** (Stream theo từng chunk văn bản và gửi kèm `trace` JSON metadata) |

**Kết luận Parity:** Backend CLI và Web Dashboard hoàn toàn đồng nhất về mặt logic, quy tắc định tuyến, và công cụ sử dụng. Không có hiện tượng phân mảnh logic (logic drift) giữa giao diện người dùng và lõi xử lý.

