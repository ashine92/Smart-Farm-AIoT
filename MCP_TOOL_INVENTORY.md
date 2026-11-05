# MCP TOOL INVENTORY — Farm AIoT Platform

**Document Version:** 1.0.0  
**Audit Timestamp:** 2026-11-05T22:35:00+07:00  
**Environment:** Docker Compose Local Stack (Linux containers on Windows host)  
**Total Identified Tools:** 98 tools (25 Internal Native MCP Tools + 8 Google Drive Tools + 65 Notion Workspace Tools)

---

## 1. PHÂN LOẠI DANH MỤC CÔNG CỤ (CLASSIFICATION TAXONOMY)

Hệ thống phân loại nghiêm ngặt theo chuẩn bảo mật và kiểm soát tác động:
- **`READ_ONLY`**: Chỉ truy vấn dữ liệu từ DB, ThingsBoard, Qdrant Vector Store hoặc bộ nhớ đọc, không thay đổi trạng thái hệ thống.
- **`WRITE`**: Tạo mới hoặc cập nhật bản ghi dữ liệu cục bộ hoặc tập tin trên máy chủ.
- **`DELETE`**: Xóa bản ghi hoặc tập tin (yêu cầu phân quyền nghiêm ngặt).
- **`DEVICE_CONTROL`**: Can thiệp trực tiếp đến phần cứng/thiết bị IoT chấp hành (bơm, van, quạt). Bắt buộc xác nhận 2 bước (**Two-Step Action Interlock**).
- **`EXTERNAL_NETWORK`**: Gọi ra ngoài mạng nội bộ (DuckDuckGo, Open-Meteo, OpenWeatherMap, Google OAuth, Notion API).
- **`ADMINISTRATION`**: Quản trị tài nguyên hệ thống, khám phá và đăng ký công cụ.

---

## 2. BẢNG TỔNG HỢP INTERNAL MCP TOOLS (25 TOOLS NỘI BỘ)

| Tool ID | Tên Tool (Tool Name) | Phân Loại (Category) | Quyền Hạn (Permission) | Cấp Độ Rủi Ro (Risk Level) | Yêu Cầu Xác Nhận (Interlock) | Nguồn Dữ Liệu Thực Tế (Data Source) | Trạng Thái Kỹ Thuật (Status) |
|---|---|---|---|---|---|---|---|
| `INT-01` | `database.query_sensors` | `READ_ONLY` | `telemetry.view` | `L0` | Không | PostgreSQL / ThingsBoard snapshot | **VERIFIED_LIVE** |
| `INT-02` | `database.get_devices` | `READ_ONLY` | `device.view` | `L0` | Không | PostgreSQL `devices` table | **VERIFIED_LIVE** |
| `INT-03` | `database.get_alarms` | `READ_ONLY` | `alarm.view` | `L0` | Không | PostgreSQL `alarms` table | **VERIFIED_LIVE** |
| `INT-04` | `device.control` | `DEVICE_CONTROL` | `device.control` | `L2` | **BẮT BUỘC (Two-Step)** | IoT Gateway / ThingsBoard RPC | **VERIFIED_LIVE** |
| `INT-05` | `knowledge.search` | `READ_ONLY` | `kb.view` | `L0` | Không | Qdrant Vector Store + Hybrid Search | **VERIFIED_LIVE** |
| `INT-06` | `weather.get_current` | `EXTERNAL_NETWORK` | Không yêu cầu | `L0` | Không | OpenWeatherMap API / Open-Meteo | **VERIFIED_LIVE** (Fallback mẫu khi thiếu key) |
| `INT-07` | `weather.get_forecast` | `EXTERNAL_NETWORK` | Không yêu cầu | `L0` | Không | OpenWeatherMap API / Open-Meteo | **VERIFIED_LIVE** (Fallback mẫu khi thiếu key) |
| `INT-08` | `notification.send` | `EXTERNAL_NETWORK` | Không yêu cầu | `L0` | Không | SMTP Gmail / Webhook Dispatcher | **VERIFIED_LIVE** (Skipped nếu thiếu SMTP) |
| `INT-09` | `filesystem.write_report` | `WRITE` | `farm_log.create` | `L1` | Điều kiện L1 | Local Filesystem (`./reports/`) | **VERIFIED_LIVE** |
| `INT-10` | `filesystem.read_file` | `READ_ONLY` | `farm_log.view` | `L0` | Không | Local Filesystem | **VERIFIED_LIVE** |
| `INT-11` | `filesystem.list_reports` | `READ_ONLY` | `farm_log.view` | `L0` | Không | Local Filesystem (`./reports/`) | **VERIFIED_LIVE** |
| `INT-12` | `web.search` | `EXTERNAL_NETWORK` | `ai.web_search.use`| `L0` | Không | DuckDuckGo Live Search Engine | **VERIFIED_LIVE** |
| `INT-13` | `system.request_tool_creation`| `ADMINISTRATION` | Không yêu cầu | `L0` | Không | Dynamic Agent Dispatcher | **VERIFIED_LIVE** |
| `INT-14` | `classify_pineapple_disease` | `READ_ONLY` | Không yêu cầu | `L0` | Không | Edge Impulse Docker (Port 1337) | **VERIFIED_LIVE** (Đã gộp canonical alias `vision.detect_disease`) |
| `INT-15` | `forecast.predict_yield` | `READ_ONLY` | Không yêu cầu | `L0` | Không | XGBoost Model Scaffold | **MOCK_SCAFFOLD** (Trả cờ `status: "mock"`) |
| `INT-16` | `forecast.predict_environment`| `READ_ONLY` | Không yêu cầu | `L0` | Không | LSTM Model Scaffold | **MOCK_SCAFFOLD** (Trả cờ `status: "mock"`) |
| `INT-17` | `qr.generate` | `READ_ONLY` | Không yêu cầu | `L0` | Không | Local `qrcode` Python Library | **VERIFIED_LIVE** |
| `INT-18` | `irrigation.analyze_need` | `READ_ONLY` | `irrigation.view` | `L0` | Không | FAO-56 Penman-Monteith + Open-Meteo | **VERIFIED_LIVE** |
| `INT-19` | `vietgap.get_form` | `READ_ONLY` | `vietgap.view` | `L0` | Không | PostgreSQL Annex C Tables (C1-C4) | **VERIFIED_LIVE** |
| `INT-20` | `vietgap.create_draft` | `WRITE` | `vietgap.create` | `L1` | Điều kiện L1 | Session Draft Cache / Confirmation Token | **VERIFIED_LIVE** |
| `INT-21` | `vietgap.confirm_record` | `WRITE` | `vietgap.create` | `L2` | **BẮT BUỘC (Two-Step)** | PostgreSQL VietGAP Tables | **VERIFIED_LIVE** |
| `INT-22` | `vietgap.check_completeness` | `READ_ONLY` | `vietgap.view` | `L0` | Không | PostgreSQL VietGAP Audit Engine | **VERIFIED_LIVE** |
| `INT-23` | `table.query` | `READ_ONLY` | Không yêu cầu | `L0` | Không | Structured Table JSON / DB Gatekeeper | **VERIFIED_LIVE** (Trả db_no_documents khi chưa xuất bản) |
| `INT-24` | `toc.query` | `READ_ONLY` | Không yêu cầu | `L0` | Không | Structured TOC JSON | **VERIFIED_LIVE** |
| `INT-25` | `system.search_tools` | `ADMINISTRATION` | Không yêu cầu | `L0` | Không | ToolSearchService (BM25 + Tags) | **VERIFIED_LIVE** |

---

## 3. CHI TIẾT METADATA TỪNG CÔNG CỤ NỘI BỘ (INTERNAL TOOLS METADATA)

### `database.query_sensors`
- **Tool ID:** `INT-01`
- **Handler:** `app.mcp.tools.database_tool.query_sensors`
- **Mô tả:** Truy vấn bản ghi cảm biến thời gian thực hoặc lịch sử từ ThingsBoard / PostgreSQL.
- **Input Schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "farm_id": {"type": "string", "description": "Farm UUID (tùy chọn)"},
      "hours": {"type": "integer", "description": "Số giờ lịch sử cần truy vấn", "default": 24},
      "sensor_type": {"type": "string", "description": "Lọc loại cảm biến"}
    },
    "required": []
  }
  ```
- **Output Contract:** Mảng JSON danh sách telemetry (`temperature`, `humidity`, `soil_moisture`, `ph`, `ec`, `light`, `npk_n`, `recorded_at`).
- **Timeout:** 15.0s | **Side Effects:** False | **Aliases:** `["sensor_tool.get_latest_telemetry", "sensor_tool.get_telemetry_history"]`
- **Module sử dụng:** Tab Trợ lý AI, Tab Bảng điều khiển, Agent Router (`Intent.LATEST_TELEMETRY`, `Intent.TELEMETRY_HISTORY`).

---

### `database.get_devices`
- **Tool ID:** `INT-02`
- **Handler:** `app.mcp.tools.database_tool.get_devices`
- **Mô tả:** Lấy danh sách thiết bị phần cứng IoT và trạng thái hoạt động của nông trại.
- **Input Schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "farm_id": {"type": "string", "description": "Farm UUID"},
      "status": {"type": "string", "description": "Lọc theo trạng thái thiết bị"}
    },
    "required": []
  }
  ```
- **Output Contract:** Mảng thiết bị (`id`, `name`, `device_type`, `status`, `last_seen`).
- **Timeout:** 15.0s | **Side Effects:** False | **Aliases:** `[]`
- **Module sử dụng:** Tab Quản lý thiết bị, Agent Router (`Intent.DEVICE_LIST`).

---

### `database.get_alarms`
- **Tool ID:** `INT-03`
- **Handler:** `app.mcp.tools.database_tool.get_alarms`
- **Mô tả:** Truy xuất các cảnh báo sự cố nông nghiệp (khô hạn, ngập úng, pin yếu, ngắt kết nối).
- **Input Schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "farm_id": {"type": "string", "description": "Farm UUID"},
      "severity": {"type": "string", "description": "Lọc độ nghiêm trọng (CRITICAL, WARNING, INFO)"}
    },
    "required": []
  }
  ```
- **Output Contract:** Mảng cảnh báo (`alarm_id`, `severity`, `title`, `description`, `created_at`, `status`).
- **Timeout:** 15.0s | **Side Effects:** False | **Aliases:** `[]`
- **Module sử dụng:** Tab Cảnh báo, Agent Router (`Intent.ALARM_RECENT`).

---

### `device.control`
- **Tool ID:** `INT-04`
- **Handler:** `app.mcp.tools.database_tool.control_device`
- **Mô tả:** Gửi lệnh điều khiển phần cứng bật/tắt thiết bị chấp hành (bơm nước, quạt thông gió, van tưới).
- **Input Schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "device_id": {"type": "string", "description": "Mã hoặc UUID thiết bị"},
      "action": {"type": "string", "description": "Lệnh thực thi ('on' hoặc 'off')"},
      "farm_id": {"type": "string", "description": "Farm UUID"}
    },
    "required": ["device_id", "action"]
  }
  ```
- **Output Contract:** JSON xác nhận thực thi (`status`, `device_id`, `action`, `message`).
- **Timeout:** 15.0s | **Side Effects:** True (State-changing) | **Risk Level:** L2 | **Interlock:** Requires two-step confirmation.
- **Aliases:** `["iot.pump_start", "iot.pump_stop"]`
- **Module sử dụng:** Tab Bảng điều khiển (cụm máy bơm), Tab Trợ lý AI (`Intent.DEVICE_CONTROL`).

---

### `classify_pineapple_disease` *(Canonical)*
- **Tool ID:** `INT-14`
- **Handler:** `app.mcp.tools.vision_tool.classify_pineapple_disease`
- **Mô tả:** Phân loại bệnh hại trên cây dứa MD2 qua mô hình AI Edge Impulse chính thức chạy container nội bộ (port 1337). Phân tích 4 lớp: Fusarium, Healthy, Leaf Blight, Mealybug Wilt.
- **Input Schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "image_id": {"type": "string", "description": "ID hoặc đường dẫn tệp ảnh lá dứa"},
      "image_url": {"type": "string", "description": "URL hoặc Base64 Data URI của ảnh cây dứa"},
      "farm_id": {"type": "string", "description": "Farm UUID"},
      "zone_id": {"type": "string", "description": "Mã lô trồng dứa"},
      "crop_type": {"type": "string", "description": "Giống dứa (mặc định: Ananas comosus cv. MD2)"}
    },
    "required": []
  }
  ```
- **Output Contract:**
  ```json
  {
    "status": "success",
    "predicted_class": "Mealybug Wilt",
    "predicted_class_vietnamese": "Bệnh héo đỏ đầu lá dứa do rệp sáp (Pineapple Mealybug Wilt - PMWaV)",
    "confidence": 0.8812,
    "scores": {"Fusarium": 0.05, "Healthy": 0.02, "Leaf Blight": 0.0488, "Mealybug Wilt": 0.8812},
    "is_uncertain": false,
    "timing": {"dsp": 3, "classification": 42, "anomaly": 0},
    "treatment_recommendation": "Phun trừ rệp sáp bằng hoạt chất sinh học..."
  }
  ```
- **Timeout:** 30.0s | **Side Effects:** False | **Risk Level:** L0 | **Aliases:** `["vision.detect_disease"]`
- **Module sử dụng:** Tab Giám sát sâu bệnh, Modal Chẩn đoán AI, Agent Router (`Intent.IMAGE_ANALYSIS`).

---

### `irrigation.analyze_need`
- **Tool ID:** `INT-18`
- **Handler:** `app.mcp.tools.irrigation_tool.analyze_need`
- **Mô tả:** Tính toán nhu cầu tưới nước, thâm hụt ẩm vùng rễ $D_r$, và hạn mức tiêu hao dễ dàng $RAW$ theo chuẩn khoa học FAO-56 Penman-Monteith.
- **Input Schema:**
  ```json
  {
    "type": "object",
    "properties": {
      "farm_id": {"type": "string", "description": "Farm UUID"},
      "crop_type": {"type": "string", "description": "Loại cây trồng (Dứa MD2)", "default": "Dứa MD2"},
      "plot_reference": {"type": "string", "description": "Mã lô canh tác"}
    },
    "required": []
  }
  ```
- **Output Contract:** JSON gồm `decision` (HOLD, IRRIGATE, DELAY), `recommendation`, `water_balance` ($ET_0, ET_c, TAW, RAW, D_r, I_{net}$), `weather_forecast_summary`.
- **Timeout:** 20.0s | **Side Effects:** False | **Aliases:** `["fao56_tool.calculate_crop_water_balance", "fao56.calculate"]`
- **Module sử dụng:** Tab Bảng điều khiển (Cân bằng nước FAO-56), Tab Trợ lý AI (`Intent.IRRIGATION_ANALYSIS`).

---

### `vietgap.get_form` / `vietgap.create_draft` / `vietgap.confirm_record` / `vietgap.check_completeness`
- **Tool IDs:** `INT-19`, `INT-20`, `INT-21`, `INT-22`
- **Handlers:** `app.mcp.tools.vietgap_tool.*`
- **Mô tả:** Bộ 4 công cụ tự động hóa quy trình ghi chép và đánh giá nhật ký điện tử VietGAP theo TCVN 11892-1:2026 Phụ lục C (C1: Đánh giá đất nước; C2: Quản lý vật tư; C3: Sản xuất & bán buôn; C4: Thu hồi xử lý ô nhiễm).
- **Phân cấp bảo vệ:**
  - `vietgap.get_form`: L0 READ_ONLY.
  - `vietgap.create_draft`: L1 WRITE (Tạo nháp an toàn, sinh `confirmation_token`).
  - `vietgap.confirm_record`: L2 WRITE (Bắt buộc xác nhận hành động 2 bước trước khi ghi vĩnh viễn vào DB).
  - `vietgap.check_completeness`: L0 READ_ONLY (Kiểm tra độ tuân thủ và chấm điểm %).
- **Module sử dụng:** Tab Hồ sơ canh tác, Tab Trợ lý AI.

---

### `table.query` & `toc.query`
- **Tool IDs:** `INT-23`, `INT-24`
- **Handlers:** `app.mcp.tools.table_tool.query_table`, `app.mcp.tools.toc_tool.query_document_toc`
- **Mô tả:** Truy vấn cấu trúc phi hallucination trên tệp JSON trích xuất từ tài liệu OCR RAG (Bảng số liệu cấu trúc và Mục lục phân cấp).
- **Module sử dụng:** RAG Intelligence Engine, Tab Tài liệu.

---

### `system.search_tools` & `system.request_tool_creation`
- **Tool IDs:** `INT-25`, `INT-13`
- **Handlers:** `app.mcp.tools.system_search_tool.*`, `app.mcp.tools.system_tool.*`
- **Mô tả:** Khám phá công cụ động (Dynamic Tool Search) theo ngữ cảnh câu hỏi và cơ chế báo hiệu khi hệ thống thiếu năng lực thực thi.

---

## 4. EXTERNAL TOOLS (GOOGLE DRIVE & NOTION WORKSPACE)

Hệ thống tích hợp **73 công cụ ngoại vi** thông qua cơ chế MCP Dynamic Discovery và Per-User OAuth Token:
- **Google Drive (8 Tools):**
  - `gdrive-search-files`, `gdrive-read-file-content`, `gdrive-get-file-permissions`, `gdrive-download-file-content`, `gdrive-create-file`, `gdrive-update-file`, `gdrive-copy-file`, `gdrive-list-comments`.
  - Phân loại: 5 READ_ONLY, 3 WRITE (được bảo vệ bằng Two-Step Action Interlock).
  - Trạng thái hiện tại: **BLOCKED_NO_AUTH** khi người dùng chưa liên kết tài khoản Google trong Profile. Khi chưa liên kết, hệ thống trả về thông báo lịch sự, không gây sập ứng dụng.
- **Notion Workspace (65 Tools):**
  - `notion_search`, `notion_fetch`, `notion_memory_search`, `notion-create-pages`, `notion-update-page`, `notion-create-comment`, và các tool chuyên biệt danh mục / lịch.
  - Phân loại: 48 READ_ONLY, 17 WRITE (được bảo vệ bằng Two-Step Action Interlock).
  - Trạng thái hiện tại: **BLOCKED_NO_AUTH** khi người dùng chưa cấu hình Notion OAuth/Token.

---

## 5. BẢNG PHÂN LOẠI MOCK / SCAFFOLD / LIVE TRỰC QUAN

| Nhóm Công Cụ | Số Lượng | Trạng Thái Trực Tiếp | Ghi Chú Kỹ Thuật |
|---|---|---|---|
| **Live Database & IoT Tools** | 4 | 🟢 VERIFIED_LIVE | Truy vấn trực tiếp PostgreSQL và ThingsBoard gateway |
| **Live Vision Edge Impulse** | 1 | 🟢 VERIFIED_LIVE | Container `pineapple-disease-inference:1337` trả kết quả inference thời gian thực |
| **Live Agronomic FAO-56 Engine** | 1 | 🟢 VERIFIED_LIVE | Tính toán toán học Penman-Monteith kết hợp Open-Meteo |
| **Live VietGAP Annex C Engine** | 4 | 🟢 VERIFIED_LIVE | Thao tác 4 bảng C1-C4 TCVN 11892 với RBAC và khóa an toàn |
| **Live RAG & Document Intelligence**| 3 | 🟢 VERIFIED_LIVE | Qdrant vector store, TOC JSON, Table JSON |
| **Live Network / System / Utility** | 5 | 🟢 VERIFIED_LIVE | DuckDuckGo, Local FS, QR Code generator, Tool Search |
| **External Weather Fallback** | 2 | 🟡 VERIFIED_LIVE (Fallback) | Sử dụng OpenWeatherMap API hoặc bộ dữ liệu chuẩn khi thiếu key |
| **ML Predictive Models (Scaffold)** | 2 | 🟠 MOCK_SCAFFOLD | XGBoost & LSTM scaffolded, trả kết quả mô phỏng có nhãn `status: "mock"` |
| **External OAuth Cloud MCP** | 73 | ⚪ BLOCKED_NO_AUTH | Yêu cầu người dùng kết nối OAuth trong giao diện người dùng |

