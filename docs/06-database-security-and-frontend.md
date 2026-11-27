# 06. Cơ sở Dữ liệu PostgreSQL 16, Bảo mật 5-Role RBAC, Frontend React 18 & Kiểm thử

Tài liệu này mô tả chi tiết lược đồ cơ sở dữ liệu **PostgreSQL 16** (28 bảng ORM & bảng đồng bộ thời gian thực `public.telemetry`), kiến trúc bảo mật **Phân quyền 5 Vai trò (5-Role RBAC)** kèm chống lỗi IDOR, danh mục **27 API Routers**, cấu trúc **15 trang giao diện React 18 + Vite 8** (bao gồm **Bảng Nhật ký Ghi Log Dữ liệu Vi khí hậu B7**), và bộ khung đánh giá thực nghiệm **Evaluation Framework v2.0**.

---

## 1. Kiến trúc Cơ sở Dữ liệu PostgreSQL 16 (`backend/app/models/`)

Hệ thống sử dụng **SQLAlchemy 2.0 Async (`asyncpg`)** kết hợp **Alembic** (14 phiên bản migration tuần tự) để quản lý **28 ORM Models** chia thành 6 phân hệ dữ liệu:

```
┌────────────────────────────────────────────────────────────────────────────┐
│                   POSTGRESQL 16 DATABASE SCHEMA (28 TABLES)                │
├────────────────────────┬─────────────────────────┬─────────────────────────┤
│ 1. Identity & Security │ 2. IoT & Microclimate   │ 3. Knowledge & RAG      │
│  • users (5-Role RBAC) │  • devices              │  • documents            │
│  • audit_logs          │  • public.telemetry     │  • document_chunks      │
│  • system_settings     │  • sensor_readings      │  • document_tables      │
│  • oauth_tokens        │  • irrigation_events    │  • document_figures     │
│                        │  • alert_rules          │  • review_history       │
│                        │  • notifications        │  • parser_quota_logs    │
├────────────────────────┼─────────────────────────┼─────────────────────────┤
│ 4. AI Agent & Memory   │ 5. Agronomy & VietGAP   │ 6. External MCP & Ops   │
│  • chat_sessions       │  • crop_profiles (MD2)  │  • mcp_connections      │
│  • chat_messages       │  • fao56_daily_logs     │  • mcp_tool_audit_logs  │
│  • user_memories       │  • weather_cache        │  • scheduled_jobs       │
│  • memory_settings     │  • disease_diagnoses    │  • system_metrics       │
│  • agent_reflections   │  • vietgap_records      │                         │
│                        │  • harvest_batches      │                         │
└────────────────────────┴─────────────────────────┴─────────────────────────┘
```

### 1.1. Bảng Đồng bộ Thời gian thực `public.telemetry` & `sensor_readings`
Để đạt độ trễ đọc dữ liệu cảm biến $< 15\text{ ms}$ cho cả Dashboard lẫn AI Agent, dịch vụ `iot_service.py` duy trì bảng `public.telemetry` đồng bộ hai chiều với ThingsBoard Cloud:

| Tên Cột | Kiểu dữ liệu | Đơn vị | Mô tả chi tiết |
| :--- | :--- | :---: | :--- |
| `id` | `BIGSERIAL PRIMARY KEY` | - | Khóa chính tự tăng |
| `recorded_at` | `TIMESTAMPTZ NOT NULL` | UTC / GMT+7 | Thời điểm ghi nhận mẫu đo (đánh chỉ mục `DESC`) |
| `temperature` | `DOUBLE PRECISION` | $^\circ\text{C}$ | Nhiệt độ không khí từ cảm biến I2C SHT30 |
| `humidity` | `DOUBLE PRECISION` | $\%$ | Độ ẩm không khí tương đối từ cảm biến I2C SHT30 |
| `soil_moisture` | `DOUBLE PRECISION` | $\%$ | Độ ẩm đất thể tích ($\theta_v$) từ cảm biến RS485 9-in-1 |
| `soil_temp` | `DOUBLE PRECISION` | $^\circ\text{C}$ | Nhiệt độ đất vùng rễ từ cảm biến RS485 9-in-1 |
| `ph` | `DOUBLE PRECISION` | $\text{pH}$ | Độ chua đất vùng rễ (ngưỡng tối ưu dứa MD2: $4.5 - 5.5$) |
| `ec` | `DOUBLE PRECISION` | $\mu\text{S/cm}$ | Độ dẫn điện của đất |
| `nitrogen` | `DOUBLE PRECISION` | $\text{mg/kg}$ | Hàm lượng Đạm dễ tiêu ($N$) |
| `phosphorus` | `DOUBLE PRECISION` | $\text{mg/kg}$ | Hàm lượng Lân dễ tiêu ($P$) |
| `potassium` | `DOUBLE PRECISION` | $\text{mg/kg}$ | Hàm lượng Kali dễ tiêu ($K$) |
| `salinity` | `DOUBLE PRECISION` | $\text{mg/L}$ | Độ mặn trong đất |
| `tds` | `DOUBLE PRECISION` | $\text{mg/L}$ | Tổng chất rắn hòa tan (Total Dissolved Solids) |
| `pump` | `INTEGER` | `0` / `1` | Trạng thái Relay Bơm 1 (`PA1`) |
| `pump2` | `INTEGER` | `0` / `1` | Trạng thái Relay Bơm 2 (`PA2`) |

---

## 2. Kiến trúc Bảo mật & Phân quyền 5 Vai trò (5-Role RBAC)

Hệ thống xác thực người dùng bằng **JWT (`HS256` Access Token & Refresh Token)** kết hợp mã hóa mật khẩu **`bcrypt`** và bộ kiểm soát quyền hạn chi tiết (`backend/app/core/permissions.py`) cho **5 Vai trò (5 Roles)**:

### 2.1. Ma trận Phân quyền Chi tiết (5-Role Permission Matrix)

| Vai trò (Role) | Mã Enum trong DB | Tài khoản Mặc định | Nhóm Quyền hạn (Permissions) | Phạm vi Truy cập Giao diện & MCP Tools |
| :--- | :--- | :--- | :--- | :--- |
| **1. Quản trị viên Hệ thống** | `ADMIN` | `admin` | Toàn bộ 24 quyền hệ thống (`system.manage`, `users.manage`, `iot.control`, `kb.approve`, `mcp.manage`, ...) | Truy cập toàn bộ **15 trang Web App**, quản lý tài khoản tại `/admin`, cấu hình tài nguyên tại `/resources`, kết nối External MCP tại `/mcp` và sử dụng toàn bộ **31 Internal + 72 External MCP Tools**. |
| **2. Quản lý Nông trại** | `MANAGER` | `manager` | `dashboard.view`, `iot.view`, `iot.control`, `kb.view`, `kb.upload`, `vietgap.view`, `vietgap.edit`, `vietgap.export`, `reports.view`, `reports.export`, `chat.use`, `mcp.use` | Điều hành toàn diện nông trại: điều khiển bơm, tải tài liệu lên `/knowledge`, lập báo cáo năng suất `/reports`, quản lý hồ sơ VietGAP `/vietgap` và sử dụng các công cụ MCP vận hành. (Không có quyền duyệt tài liệu học thuật của `EXPERT` hoặc xóa user của `ADMIN`). |
| **3. Chuyên gia Nông học** | `EXPERT` (`AGRICULTURAL_EXPERT`) | `expert` | `dashboard.view`, `iot.view`, `kb.view`, `kb.upload`, **`kb.review_content`**, **`kb.approve`**, `vietgap.view`, `reports.view`, `chat.use` | Chịu trách nhiệm thẩm định khoa học tại hàng đợi **`/review`** (Quy trình kiểm duyệt 2 bước SoD), phê duyệt các đoạn văn bản/bảng biểu trước khi nhúng vào Qdrant, chẩn đoán bệnh cây và hiệu chỉnh hệ số cây trồng FAO-56. |
| **4. Nông dân Vận hành** | `FARMER` (`FARM_VIEWER` / Operator) | `farmer` | `dashboard.view`, `iot.view`, `iot.control`, `vietgap.view`, `vietgap.edit`, `chat.use` | Trực tiếp canh tác ngoài đồng ruộng: theo dõi vi khí hậu, bật/tắt bơm tưới, ghi chép nhật ký phân bón/thuốc BVTV VietGAP hàng ngày và trò chuyện/đàm thoại giọng nói Live Voice với trợ lý AI `/chat`. |
| **5. Khách / Quan sát viên** | `VIEWER` | `viewer` | `dashboard.view`, `iot.view`, `kb.view`, `vietgap.view`, `reports.view` (100% Read-Only) | Chỉ có quyền xem Dashboard, biểu đồ phân tích, bảng log vi khí hậu B7 và tra cứu thông tin truy xuất nguồn gốc. **Bị chặn hoàn toàn (`HTTP 403 Forbidden`)** đối với mọi thao tác điều khiển bơm, sửa dữ liệu hoặc gọi MCP tool ghi/xóa. |

### 2.2. Các Lớp Phòng thủ Bảo mật Chuyên sâu
1. **Chống lỗi IDOR (Insecure Direct Object Reference)**: Mọi truy vấn tới `chat_sessions`, `user_memories`, `memory_settings` và `notifications` đều bắt buộc lọc theo `user_id == current_user.id`. Người dùng không thể đọc hoặc xóa phiên hội thoại hay bộ nhớ ngữ nghĩa của tài khoản khác.
2. **Bảo vệ Đường dẫn & Tải tệp (`Path Traversal & Upload Guard`)**: Kiểm tra chữ ký byte thực tế (magic bytes `%PDF-`, `PNG`, `JPEG`), giới hạn dung lượng tệp tải lên và chuẩn hóa tên tệp bằng UUID trước khi lưu vào ổ đĩa.
3. **Nhật ký Kiểm toán Bất biến (`Audit Logging`)**: Mọi lệnh điều khiển phần cứng (`iot.control_pump`), phê duyệt tri thức (`kb.approve`) và thay đổi phân quyền đều được ghi nhận vào bảng `audit_logs` kèm địa chỉ IP, User-Agent và timestamp.

---

## 3. Giao diện Web App React 18 + Vite 8 & Bảng Log Vi khí hậu B7

Ứng dụng Frontend (`frontend/src/`) được xây dựng bằng **React 18**, **Vite 8**, **TailwindCSS**, **Recharts** và **Lucide Icons**, cung cấp **15 tuyến đường (routes)** chuyên biệt:

### 3.1. Danh mục 15 Trang Giao diện Web App

| STT | Đường dẫn (Route) | Component (`frontend/src/pages/`) | Mô tả Chức năng Chính |
| :-: | :--- | :--- | :--- |
| 1 | `/` | `LandingPage.jsx` | Trang giới thiệu tổng quan hệ thống Smart Farm AIoT & truy cập nhanh truy xuất nguồn gốc |
| 2 | `/login` | `Login.jsx` | Đăng nhập JWT với bộ chọn nhanh 5 tài khoản phân quyền (`ADMIN`, `MANAGER`, `EXPERT`, `FARMER`, `VIEWER`) |
| 3 | `/dashboard` | `Dashboard.jsx` & `FarmMonitoringDashboard.jsx` | Trung tâm giám sát thời gian thực: 11 thẻ cảm biến, điều khiển 2 kênh bơm, dự báo thời tiết Open-Meteo, đồng hồ FAO-56 và **Bảng Nhật ký Ghi Log Vi khí hậu B7** |
| 4 | `/devices` | `DevicesPage.jsx` | Quản lý danh sách node phần cứng STM32, trạng thái kết nối 4G LTE SIM7670C và lịch sử RPC |
| 5 | `/analytics` | `AnalyticsPage.jsx` | Phân tích tương quan đa biến (Độ ẩm đất vs. Lượng mưa, N-P-K vs. EC/pH, Xu hướng $ET_c$ FAO-56) |
| 6 | `/chat` | `Chat.jsx` | Trợ lý AI Đa phương thức: Streaming SSE, chọn model LLM, chọn 11 giọng đọc neural `VieNeu-TTS`, đàm thoại Live Voice, chẩn đoán ảnh bệnh lá dứa và quản lý Bộ nhớ Ngữ nghĩa |
| 7 | `/knowledge` | `KnowledgeBase.jsx` | Kho tri thức nông học: tải lên PDF, theo dõi tiến trình bóc tách đoạn/bảng/ảnh và hạn mức LlamaCloud |
| 8 | `/review` | `ReviewQueue.jsx` | Hàng đợi thẩm định 2 bước dành cho `EXPERT`: so sánh PDF gốc, sửa bảng Markdown và phê duyệt vào Qdrant |
| 9 | `/vietgap` | `VietGAPPage.jsx` | Quản lý nhật ký số VietGAP Phụ lục C1–C4, kiểm tra khóa an toàn PHI và cấp mã QR lô thu hoạch |
| 10 | `/reports` | `ReportsPage.jsx` | Tổng hợp và xuất báo cáo vận hành nông trại (PDF / CSV / Excel) |
| 11 | `/mcp` | `McpWorkspacePage.jsx` | Quản lý kết nối OAuth 2.0 và kiểm thử trực tiếp 31 Internal + 72 External MCP Tools (Notion, Google Drive, Gmail) |
| 12 | `/notifications` | `NotificationsPage.jsx` | Trung tâm cảnh báo vượt ngưỡng vi khí hậu (pH, độ ẩm đất, nhiệt độ) và lịch sử sự kiện hệ thống |
| 13 | `/resources` | `ResourcesPage.jsx` | Giám sát tài nguyên máy chủ (CPU, RAM, GPU, dung lượng Qdrant/PostgreSQL, trạng thái Ollama & CIT Voice Studio) |
| 14 | `/admin` | `AdminUsersPage.jsx` | Quản trị người dùng, gán quyền 5-Role RBAC và tra cứu nhật ký kiểm toán `audit_logs` |
| 15 | `/traceability` | `TraceabilityPage.jsx` | Cổng truy xuất nguồn gốc VietGAP công khai qua mã QR dành cho người tiêu dùng (Public Route) |

### 3.2. Phân hệ B7: Nhật ký Ghi Log Dữ liệu Vi khí hậu & Quan trắc IoT (`FarmMonitoringDashboard.jsx`)
Đáp ứng yêu cầu lưu vết và minh bạch hóa toàn bộ dữ liệu vi khí hậu trong Web App, phân hệ **Section B7** được tích hợp trực tiếp trên trang `/dashboard` với các tính năng:
- **Đồng bộ Đa thông số Thời gian thực**: Hiển thị đầy đủ **13 cột dữ liệu** từ bảng `public.telemetry` bao gồm: *Thời gian ghi nhận (Timestamp)*, *Nhiệt độ không khí ($^\circ\text{C}$)*, *Độ ẩm không khí ($\%$)*, *Độ ẩm đất ($\theta_v, \%$)*, *Nhiệt độ đất ($^\circ\text{C}$)*, *pH đất*, *EC ($\mu\text{S/cm}$)*, *Đạm ($N$)*, *Lân ($P$)*, *Kali ($K$)*, *Độ mặn (Salinity)*, *TDS* và *Trạng thái Bơm 1 / Bơm 2 (`ON`/`OFF` kèm badge màu)*.
- **Tìm kiếm & Bộ lọc Thông minh**:
  - Tìm kiếm tức thì theo chuỗi thời gian hoặc giá trị số đo.
  - Lọc theo trạng thái vận hành: **`Tất cả bản ghi`**, **`Khi Bơm đang BẬT (Pump ON)`**, hoặc **`Cảnh báo Vượt ngưỡng (Threshold Alerts - Độ ẩm đất < 25% hoặc pH ngoài khoảng 4.5–5.5)`**.
  - Tuỳ chọn số dòng hiển thị trên mỗi trang (`10`, `25`, `50`, `100` bản ghi) kèm điều hướng phân trang mượt mà.
- **Xuất Dữ liệu Chuẩn Tiếng Việt (`Export CSV UTF-8 BOM`)**: Nút **"Xuất CSV"** kết xuất toàn bộ tập dữ liệu vi khí hậu đang lọc ra tệp `.csv` có gắn tiền tố byte `\uFEFF` (UTF-8 BOM), đảm bảo mở trực tiếp trên Microsoft Excel không bị lỗi font chữ tiếng Việt để phục vụ lưu trữ hồ sơ VietGAP hoặc phân tích thống kê.

---

## 4. Bộ Khung Đánh giá Thực nghiệm Khoa học (`evaluation/` - v2.0)

Thư mục `evaluation/` cung cấp hệ thống kiểm thử và đánh giá định lượng toàn diện cho khóa luận tốt nghiệp, bao gồm:
1. **`evaluation/datasets/`**: Bộ dữ liệu chuẩn gồm các câu hỏi nông học dứa MD2, kịch bản truy vấn bảng số liệu phức tạp, câu hỏi kiểm tra chống ảo giác (adversarial prompts) và kịch bản điều khiển thiết bị IoT đa bước.
2. **`evaluation/runners/`**:
   - Đánh giá độ chính xác định tuyến công cụ (**Tool Selection Accuracy @ Top-K**) khi kết hợp `Fast-Path Deterministic` + `BM25 SkillRouter` trên các mô hình nhỏ (`Qwen2.5:1.5b`, `Qwen2.5:3b`) so với mô hình đám mây (`Gemini 2.5 Flash`, `GPT-4o-mini`).
   - Đánh giá chất lượng hệ thống RAG theo bộ chỉ số **RAGAS** (*Context Precision*, *Context Recall*, *Faithfulness*, *Answer Relevancy*) và tỷ lệ tuân thủ trích dẫn của `CitationGuardrail`.
   - Đo lường độ trễ đầu-cuối (End-to-End Latency: TTFT, Tool Execution Time, TTS First-Audio-Chunk Latency).

---

## 5. Tác giả (Author)

* **Họ và tên**: **Nguyễn Ánh** (`ashine92`)
* **Email**: [nguyenatm0902@gmail.com](mailto:nguyenatm0902@gmail.com)
* **GitHub**: [https://github.com/ashine92/Smart-Farm-AIoT](https://github.com/ashine92/Smart-Farm-AIoT)
