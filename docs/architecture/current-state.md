# Báo Cáo Phân Tích Hiện Trạng Kiến Trúc (Current State Audit)
**Hệ thống AI Agent Thông Minh Hỗ Trợ Canh Tác Dứa MD2 (Farm AI Agent MD2)**

**Ngày thẩm định:** 16/10/2026  
**Vị trí:** `docs/architecture/current-state.md`  
**Tác giả:** Senior AI Agent Architect & Systems Engineer  
**Trạng thái:** HOÀN THÀNH (AUDITED)

---

## 1. Tổng Quan Kiến Trúc Thực Tế (As-Is Architecture)

### 1.1 Công nghệ cốt lõi
- **Ngôn ngữ & Runtime:** Python 3.12.3 trên nền tảng Windows/Linux.
- **Backend Framework:** FastAPI 0.115.6, Uvicorn 0.34.0 (Asynchronous ASGI server).
- **Cơ sở dữ liệu:** PostgreSQL 16 (kết nối bất đồng bộ qua `asyncpg` + `SQLAlchemy 2.0.36`), migrations qua `Alembic 1.14.1`.
- **Hệ thống Vector & Tìm kiếm:** Qdrant Vector Database, mô hình nhúng lai BGE-M3 (dense 1024-dim + sparse lexical + RRF Reciprocal Rank Fusion).
- **Nền tảng IoT:** ThingsBoard CE / ThingsBoard Live Telemetry Snapshot Service.
- **Hệ điều hành & AI Engine:** Microsoft Semantic Kernel 1.17+, Ollama (chạy cục bộ mô hình Qwen2.5 1.5B Instruct) kết hợp Azure OpenAI (GPT-5).

### 1.2 Sơ đồ Kiến trúc Hiện tại
```mermaid
graph TD
    User([Người dùng / Nông dân]) -->|HTTP / WebSocket / Chat API| API[FastAPI Backend - app/main.py]
    
    subgraph Agent Core [app/agents/]
        API --> FarmAgent[FarmAgent - Semantic Kernel Core]
        FarmAgent --> Router{IntentRouter - Deterministic regex}
        
        Router -->|Simple Lane| Handlers[handlers.py - Template Dispatch]
        Router -->|Knowledge Lane| RAG_Handler[handlers.py - Knowledge Search]
        Router -->|Chat Lane| SlimLLM[Qwen2.5 1.5B - Slim NLG]
        Router -->|Azure GPT-5 Path| AgenticRAG[4-Phase Agentic RAG Planner]
    end

    subgraph Tool Layer [app/mcp/]
        Handlers --> Registry[ToolRegistry - app/mcp/core/tool_registry.py]
        RAG_Handler --> Registry
        AgenticRAG --> Registry
        
        Registry --> W_Tool[weather_tool.py]
        Registry --> DB_Tool[database_tool.py]
        Registry --> RAG_Tool[rag_tool.py]
        Registry --> Irrig_Tool[irrigation_tool.py]
        Registry --> Other_Tools[vision, qr, notification, etc.]
    end

    subgraph External & Storage Services
        Irrig_Tool --> FAO56[app/services/irrigation/ - FAO-56 Engine]
        DB_Tool --> Postgres[(PostgreSQL 16)]
        DB_Tool --> ThingsBoard[ThingsBoard IoT API]
        W_Tool --> OWM[OpenWeatherMap API]
        RAG_Tool --> Qdrant[(Qdrant Vector DB)]
    end
```

---

## 2. Kiểm Tra Thành Phần Chi Tiết (Deep Component Audit)

### 2.1 Agent Orchestration & Tool Calling
- **Kiến trúc phân luồng (Lane Dispatch):**
  - Hệ thống hiện tại có 2 luồng thực thi chính:
    1. **Luồng Qwen2.5 1.5B (Ollama):** Sử dụng `IntentRouter` (dựa trên regex + entity matching) để phân loại thành 4 làn:
       - `simple`: Gọi Tool → trả về Markdown template trực tiếp (không qua LLM, giảm độ trễ <2s và loại trừ hallucination).
       - `knowledge`: Gọi RAG Tool → lấy chunks → đưa vào Qwen sinh văn bản tóm tắt (NLG).
       - `complex`: Vòng lặp ReAct giới hạn (tối đa 2 bước).
       - `chat`: Qwen trả lời hội thoại thông thường.
    2. **Luồng GPT-5 (Azure OpenAI):** Bỏ qua IntentRouter, chạy quy trình 4-Phase Agentic RAG (Planning → Retrieval → Validation → Synthesis) và parse tool calls qua regex / markdown code blocks.
- **Vấn đề đã phát hiện về Tool Calling trên Qwen2.5 1.5B:**
  - Mô hình nhỏ 1.5B khi tự sinh Tool Calling thường sinh sai cú pháp JSON hoặc sau khi tool thực thi xong không tiếp tục sinh câu trả lời tổng hợp (dừng đột ngột hoặc rơi vào vòng lặp ReAct). Giải pháp dùng deterministic router là đúng đắn nhưng hiện tại đang thiếu một cấu trúc **Skills** chuẩn hóa để đóng gói logic nghiệp vụ theo từng chuyên đề.

### 2.2 Danh mục Tools Hiện Có
Hiện tại `ToolRegistry` quản lý 14 tools chính:

| Tên Tool | File Định Nghĩa | Chức Năng | Trạng Thái Input/Output | Side Effect / Quyền Hạn |
|---|---|---|---|---|
| `weather.get_current` | `app/mcp/tools/weather_tool.py` | Lấy thời tiết tức thời từ OWM | Text/JSON không chuẩn hóa | Read-only |
| `weather.get_forecast` | `app/mcp/tools/weather_tool.py` | Dự báo thời tiết 5 ngày | Text/JSON không chuẩn hóa | Read-only |
| `database.query_sensors` | `app/mcp/tools/database_tool.py` | Truy vấn snapshot cảm biến IoT | List records thô | Read-only (`telemetry.view`) |
| `database.get_devices` | `app/mcp/tools/database_tool.py` | Danh sách thiết bị nông trại | List records | Read-only (`device.view`) |
| `database.get_alarms` | `app/mcp/tools/database_tool.py` | Danh sách cảnh báo đang mở | List records | Read-only (`alarm.view`) |
| `device.control` | `app/mcp/tools/database_tool.py` | Điều khiển bật/tắt thiết bị IoT | Trả về message xác nhận | **Side-effect** (`device.control`, requires confirmation) |
| `irrigation.analyze_need` | `app/mcp/tools/irrigation_tool.py` | Tính toán cân bằng nước FAO-56 & khuyến nghị tưới | Trả về dictionary khuyến nghị chi tiết | Read-only |
| `knowledge.search` | `app/mcp/tools/rag_tool.py` | Tìm kiếm ngữ nghĩa tài liệu dứa MD2 | JSON documents list | Read-only |
| `vision.detect_disease` | `app/mcp/tools/vision_tool.py` | Nhận diện bệnh cây qua ảnh | JSON chẩn đoán | Read-only |
| `forecast.predict_environment`| `app/mcp/tools/forecast_tool.py` | Dự báo vi khí hậu nhà màng | JSON predictions | Read-only |
| `notification.send` | `app/mcp/tools/notification_tool.py` | Gửi email / webhook cảnh báo | JSON status | **Side-effect** (`alarm.manage`, requires confirmation) |
| `qr.generate` | `app/mcp/tools/qr_tool.py` | Tạo mã QR cho lô/thiết bị | JSON base64 | Read-only |
| `filesystem.write_report` | `app/mcp/tools/filesystem_tool.py` | Xuất báo cáo Markdown | File text | Side-effect |
| `web.search` | `app/mcp/tools/web_search.py` | Tìm kiếm dự phòng trên Internet | JSON search results | Read-only |

### 2.3 Mô-đun Tính toán Nông Học FAO-56 Hiện Có
Nằm tại `app/services/irrigation/`:
1. `fao56_service.py`: Triển khai đầy đủ phương trình FAO-56 Penman-Monteith, Hargreaves solar radiation estimation ($R_s$), áp suất hơi bão hòa ($e_s$), áp suất hơi thực tế ($e_a$), và mô hình cân bằng nước vùng rễ 2 bước ($D_r$, $RAW$, $TAW$, $K_s$, $ET_c$).
2. `crop_parameters.py`: Bộ tham số nông học dứa MD2 (sinh lý quang hợp CAM, hệ số $K_c$ từ 0.30 - 0.50, hệ số cạn kiệt $p=0.50$, độ sâu rễ 0.3 - 0.6m) có trích dẫn nguồn chuẩn từ FAO-56 Paper.
3. `decision_service.py`: Cây quyết định nông học xác định trạng thái tưới (`NO_IRRIGATION_NEEDED`, `IRRIGATION_RECOMMENDED`, `POSSIBLE_WATER_STRESS`, `POSSIBLE_EXCESS_WATER`, v.v.), có logic tạm hoãn tưới khi dự báo có mưa hiệu quả.
- **Đánh giá:** Mô-đun này được thiết kế và kiểm thử tốt (18/18 tests pass). Cần tiếp tục tái sử dụng hoàn toàn làm hạt nhân cho `FAO-56 Tool` và `irrigation-advisor Skill`.

---

## 3. Các Lỗ Hổng & Điểm Yếu Phát Hiện (Issues & Vulnerabilities)

### 3.1 Thiếu Tầng Skills Chuẩn Hóa (No Standardized Agent Skills)
- Hệ thống hiện tại gộp chung quy trình nghiệp vụ vào các hàm handler dài trong `app/agents/handlers.py` (gần 900 dòng code).
- Không có cấu trúc `SKILL.md` theo chuẩn mở [agentskills.io](https://agentskills.io/specification).
- Khó mở rộng: Thêm một quy trình tư vấn mới (như phân bón, kiểm định cảm biến, bảo vệ thực vật) đòi hỏi sửa đổi trực tiếp vào code lõi của router và handler, dễ gây hồi quy.

### 3.2 Tool Output Contract Chưa Chuẩn Hóa
- Hiện tại, công cụ trả về `MCPToolResult` với text thô hoặc JSON bọc trong chuỗi text.
- Thiếu phân định trạng thái rõ ràng (`success`, `partial_success`, `invalid_input`, `missing_data`, `unavailable`, `timeout`, `unauthorized`, `execution_error`).
- Khi database bị ngắt kết nối trong môi trường kiểm thử cô lập (như không có container PostgreSQL), `tool_registry.execute` bị crash ở hàm `_validate_and_sanitize` do thiếu try/catch bọc lỗi `ValueError`, và cơ chế fuzzy matching gợi ý tên công cụ bị bỏ qua.

### 3.3 Dữ Liệu Cảm Biến Thiếu Kiểm Định & Đơn Vị Mơ Hồ
- Cột `soil_moisture` trong cơ sở dữ liệu và telemetry ThingsBoard không xác định rõ là %VWC (thể tích nước), giá trị điện dung (0-100), hay độ căng ẩm đất (kPa).
- Chưa có mô-đun kiểm định cảm biến chuyên biệt (`sensor-validation`) để kiểm tra: tính hợp lý vật lý (ví dụ: độ ẩm đất < 0% hoặc > 100%, nhiệt độ > 60°C), độ tươi của dữ liệu (sensor freshness), và phát hiện dữ liệu bất thường/mất tín hiệu trước khi đưa vào mô hình FAO-56.

### 3.4 RAG Pipeline Thiếu Xác Thực Trích Dẫn (Citation Verification)
- Khi RAG trả về tài liệu, handler hiện tại chỉ trích xuất danh sách tên file bằng regex đơn giản.
- Không kiểm tra xem nội dung câu trả lời của LLM có thực sự được hỗ trợ bởi tài liệu trích xuất hay không.
- Có rủi ro LLM tự bịa số trang hoặc trích dẫn không có thật (hallucinated citation) khi trả lời về sâu bệnh hoặc sinh lý dứa MD2.

### 3.5 Điều Khiển Thiết Bị IoT Thiếu Tầng Guardrails Độc Lập
- `device.control` hiện chỉ kiểm tra quyền `device.control` và trả về trạng thái `pending_confirmation`.
- Chưa có quy tắc an toàn vật lý (Hardware & Agronomic Interlocks):
  - Ví dụ: Không được bật máy bơm nếu độ ẩm đất đang quá cao (>40% VWC - nguy cơ úng).
  - Không được bật máy bơm nếu dự báo trời sắp mưa lớn (>20mm).
  - Không có giới hạn thời gian chạy tối đa (run-time interlock) để tránh tràn bồn hoặc cháy máy bơm.
  - Phụ thuộc vào việc prompt hoặc logic bên ngoài gọi, chưa có Safety Guardrail chặn độc lập.

---

## 4. Bảng Đánh Giá Module Hiện Tại

| Phân hệ / File | Chức Năng | Đánh Giá Kỹ Thuật | Phương Án Refactor |
|---|---|---|---|
| `app/services/irrigation/*` | Tính toán FAO-56 & Nông học | Rất tốt, toán học chuẩn, test đầy đủ | **GIỮ NGUYÊN** & Tái sử dụng làm Domain Service |
| `app/rag/*` | RAG Pipeline BGE-M3 + Qdrant | Tốt, hỗ trợ hybrid search | **GIỮ NGUYÊN** & Bổ sung Citation Verification |
| `app/mcp/core/tool_registry.py`| Quản lý và thực thi Tools | Khá tốt, có timeout, permissions | **SỬA ĐỔI:** Chuẩn hóa Tool Contract, sửa lỗi error handling |
| `app/mcp/tools/*` | Triển khai các công cụ cụ thể | Chức năng tốt nhưng output chưa thống nhất | **SỬA ĐỔI:** Chuẩn hóa typed input/output schema |
| `app/agents/handlers.py` | Dispatcher xử lý theo intent | Hard-code logic nghiệp vụ, file quá lớn | **THAY THẾ DẦN:** Chuyển dịch sang Agent Skills |
| `app/agents/farm_agent.py` | Vòng lặp Agent trung tâm | Hoạt động được nhưng coupling với handlers | **SỬA ĐỔI:** Tích hợp Skill Orchestrator |
| `app/skills/*` (Chưa có) | Hệ thống Skills chuẩn hóa | Chưa tồn tại | **BỔ SUNG MỚI:** Xây dựng theo đặc tả `agentskills.io` |
| `app/guardrails/*` (Chưa có) | Kiểm soát an toàn IoT & Cảm biến | Rải rác, chưa có tầng độc lập | **BỔ SUNG MỚI:** Tạo Safety & Validation Guardrail |
