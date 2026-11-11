# 06. Cơ Sở Dữ Liệu, Bảo Mật RBAC, Frontend & Đánh Giá

## 1. Cơ sở Dữ liệu PostgreSQL & Migrations (`backend/app/models/`, `backend/alembic/versions/`)

Sử dụng PostgreSQL 16 với SQLAlchemy 2.0 Async (`asyncpg`) và 14 tệp migration Alembic quản lý các nhóm bảng chính (khai báo tập trung trong `backend/app/models/__init__.py`):

| Nhóm Dữ liệu | ORM Models |
|---|---|
| Người dùng & Trang trại | `User`, `Farm`, `UserFarmAssignment` |
| Thiết bị & Quan trắc | `Device`, `Telemetry`, `Alarm`, `WeatherCache`, `DiseaseDetection` |
| Khuyến cáo & Nhật ký | `Recommendation`, `FarmLog`, `FarmBatch`, `BatchTimelineEvent` |
| VietGAP Phụ lục C | `VietGAPC1Assessment`, `VietGAPC2InputMaterial`, `VietGAPC3ProductionSales`, `VietGAPC4Contamination` |
| Tri thức & Hội thoại | `KnowledgeProject`, `KnowledgeDocument`, `KnowledgeChunk`, `ChatSession`, `ChatMessage`, `AgentMemory`, `SessionSummary` |
| MCP & Tích hợp ngoài | `McpServer`, `McpTool`, `ToolExecution`, `UserNotionConnection`, `UserGoogleConnection` |
| Thông báo, Báo cáo & Giá | `Notification`, `NotificationDelivery`, `UserNotificationSettings`, `NotificationRule`, `ReportSchedule`, `ReportScheduleExecution`, `MarketPriceObservation`, `PriceRecommendation`, `PriceApprovalAudit` |

## 2. Bảo mật & Phân quyền RBAC (`backend/app/core/permissions.py`, `security.py`, `dependencies.py`)

- **Xác thực JWT**: Access token (`HS256`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30`) & Refresh token (`JWT_REFRESH_TOKEN_EXPIRE_DAYS=7`), mật khẩu băm bằng `bcrypt`. `get_current_user` luôn đọc role & trạng thái `is_active` trực tiếp từ PostgreSQL.
- **5 Vai trò RBAC (`UserRole`)**:
  - `ADMIN`: Quản trị toàn hệ thống, người dùng, MCP, thiết bị, nông trại, VietGAP (không có `kb.approve`).
  - `FARM_MANAGER`: Quản lý các trang trại được phân công (`UserFarmAssignment`), thiết bị, điều khiển bơm, nhân công, VietGAP, báo cáo.
  - `FARMER`: Xem nông trại/thiết bị được gán, điều khiển bơm (`device.control`), ghi nhật ký canh tác & VietGAP, dùng Trợ lý AI.
  - `AGRICULTURAL_EXPERT`: Vai trò duy nhất có quyền xem so sánh nội dung & phê duyệt tài liệu tri thức (`kb.review_content`, `kb.approve`).
  - `VIEWER`: Quyền chỉ xem (read-only) dữ liệu nông trại, thiết bị, telemetry, cảnh báo, VietGAP; bị chặn điều khiển thiết bị.
- **Cô lập Phạm vi Trang trại**: `require_farm_access` và `_enforce_farm_scope` chặn truy cập chéo trang trại (IDOR).

## 3. Tầng REST API (`backend/app/api/v1/router.py`)

Tất cả endpoint gắn dưới tiền tố `/api/v1` gồm 27 routers:
- `auth`, `users`, `farm`, `device`, `telemetry` (`/telemetry` & `/hardware`), `alarm`
- `chat`, `llm`, `memory`, `observability`, `evaluation`
- `irrigation`, `analytics`, `recommendation`, `disease`, `pricing`
- `knowledge`, `vietgap`, `farm_log`, `batch`, `reports`
- `mcp`, `google_drive_mcp`, `gmail_notifications`, `notifications`, `speech`

## 4. Kiến trúc Frontend (`frontend/src/`)

- **Stack**: React 18.3, Vite 8.1, Tailwind CSS 3.4, Zustand (`store/useStore.js`), React Router DOM v6 (`App.jsx`), Axios (`lib/api.js` với hàng đợi tự động refresh JWT khi gặp `401`), Recharts, Leaflet, Three.js (`Irrigation3DSimulator.jsx`), KaTeX.
- **Cấu trúc điều hướng (`Layout.jsx` & `App.jsx`)**:
  - Công khai: `/` (`Landing`), `/login` (`Login`), `/traceability` (`PublicTraceability`).
  - Khu vực `/app/*` (bọc bởi `PrivateRoute`):
    - `/app/chat` (`Chat.jsx`): Giao diện chat SSE, chọn prompt/giọng nói, thu gọn sidebar (`Ctrl+B`).
    - `/app/dashboard` (`Dashboard.jsx` + `FarmMonitoringDashboard.jsx` + `DeviceManagement.jsx`): Giám sát vi khí hậu, cấu hình thẻ đo động, biểu đồ bước máy bơm, điều khiển bơm thủ công, cân bằng nước FAO-56, chỉnh sửa tọa độ farm trên bản đồ Leaflet (`FarmLocationModal.jsx`).
    - `/app/cultivation-records` (`CultivationRecords.jsx` — hợp nhất `VietGAPRecords` & `Reports`).
    - `/app/knowledge` (`KnowledgeBase.jsx`), `/app/knowledge/:id` (`ProjectDetail.jsx`), `/app/review-queue` (`ReviewQueue.jsx`).
    - `/app/resources` (`Administration.jsx` — hợp nhất `UserManagement`, `Staff`, `FarmManagement`).
    - `/app/mcp-workspace` (`McpWorkspace.jsx`) & `/app/mcp-connect/:serverId` (`McpConnect.jsx`).
    - `/app/notifications` (`Notifications.jsx` — hợp nhất thông báo in-app & `EmailAlerts`).
    - `/app/docs` (`Documentation.jsx` — tích hợp `EvaluationDashboard`, `AIObservability`, `ToolGuide`).

## 5. Hệ thống Kiểm thử & Đánh giá (`backend/tests/` & `evaluation/`)

- **`backend/tests/`**: Gồm kiểm thử unit, API, tích hợp điều khiển bơm (`integration/test_pump_control_integration.py`), bảo mật P0/MCP/HITL (`remediation/test_p0_security.py`, `security/test_mcp_security.py`, `test_hitl_gateway_security.py`), RAG & Document Intelligence (`rag/`, `rag_eval/`, `document_intelligence/`), và đánh giá STT (`speech_eval/`).
- **`evaluation/`**: Framework đánh giá khoa học v2.0 gồm:
  - `evaluation/cli.py`: Kiểm tra schema & chống rò rỉ dữ liệu (`validate-datasets`), chạy benchmark FAO-56/Retrieval/Safety/Controlled Experiments, và Offline Replay không gọi LLM (`recompute-metrics`, `compare-runs`).
  - `evaluation/datasets/gold/` & `evaluation/datasets/chat_benchmark/`: Bộ dữ liệu chuẩn hóa JSONL kèm JSON Schema.
  - `evaluation/tests/run_agent_audit.py`: Bộ kiểm toán runtime T01–T16.
  - `evaluation/results/`: Lưu trữ manifest, traces, metrics và báo cáo đối chứng theo từng lần chạy.

