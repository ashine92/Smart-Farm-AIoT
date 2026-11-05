# KIỂM TOÁN MỨC ĐỘ BAO PHỦ CỦA INTERNAL TOOLS (INTERNAL TOOL COVERAGE)

## 1. MỤC TIÊU KIỂM TOÁN
Đánh giá mức độ bao phủ toàn diện của các công cụ nội bộ (Internal MCP Tools) đối với tất cả các màn hình / tab chức năng trong ứng dụng Smart Farm AIoT, xác định các khoảng trống (Missing Tools), phân loại mức độ rủi ro và xác định thứ tự ưu tiên triển khai.

---

## 2. BẢNG MA TRẬN ĐỘ BAO PHỦ THEO TỪNG TAB GIAO DIỆN

| Tab Giao Diện | Năng Lực Nghiệp Vụ (Business Capability) | Backend API Tương Ứng | Tool Hiện Có (Existing Tool) | Tool Cần Bổ Sung (Missing Tool) | Mức Độ Rủi Ro (Risk) | Độ Ưu Tiên (Priority) | Trạng Thái Xử Lý |
|---|---|---|---|---|:---:|:---:|:---:|
| **Bảng điều khiển** (`/app/dashboard`) | Snapshot cảm biến độ ẩm đất, nhiệt độ, EC, pH theo thời gian thực | `GET /api/v1/telemetry/latest` | `database.query_sensors` | - | L0 (Read) | P1 | **SẴN CÓ** |
| **Bảng điều khiển** (`/app/dashboard`) | Giám sát trạng thái cụm máy bơm, van tưới | `GET /api/v1/devices` | `database.get_devices` | `device.get_detail` | L0 (Read) | P1 | **ĐÃ TRIỂN KHAI** |
| **Bảng điều khiển** (`/app/dashboard`) | Lịch sử chu kỳ tưới và lưu lượng nước bơm tiêu thụ | `GET /api/v1/telemetry/pump-history` | - | `pump.get_history` | L0 (Read) | P2 | **ĐÃ TRIỂN KHAI** |
| **Bảng điều khiển** (`/app/dashboard`) | Điều khiển bật/tắt máy bơm, van tưới trên trạm quan trắc | `POST /api/v1/devices/{id}/control` | `device.control` | - | L2 (Stateful Actuator) | P1 | **SẴN CÓ (CÓ HITL)** |
| **Bảng điều khiển** (`/app/dashboard`) | Dữ liệu khí tượng Open-Meteo & bốc thoát hơi nước | `GET /api/v1/weather/forecast` | `weather.get_current`, `weather.get_forecast` | - | L0 (Read) | P1 | **SẴN CÓ** |
| **Bảng điều khiển** (`/app/dashboard`) | Cân bằng nước FAO-56 & khuyến nghị tưới 7 ngày | `POST /api/v1/irrigation/fao56/recommend` | `irrigation.analyze_need` | - | L0 (Advisory) | P1 | **SẴN CÓ** |
| **Hồ sơ canh tác** (`/app/cultivation-records`) | Tra cứu biểu mẫu VietGAP (C.1 đến C.4) theo TCVN 11892-1:2026 | `GET /api/v1/vietgap/forms/{code}` | `vietgap.get_form` | - | L0 (Read) | P1 | **SẴN CÓ** |
| **Hồ sơ canh tác** (`/app/cultivation-records`) | Khởi tạo bản ghi nháp nhật ký canh tác (phân bón, BVTV, kiểm tra đất) | `POST /api/v1/vietgap/drafts` | `vietgap.create_draft` | - | L1 (Write Draft) | P1 | **SẴN CÓ** |
| **Hồ sơ canh tác** (`/app/cultivation-records`) | Đánh giá tính đầy đủ hồ sơ kiểm toán VietGAP | `POST /api/v1/vietgap/audit-check` | `vietgap.check_completeness` | - | L0 (Read) | P2 | **SẴN CÓ** |
| **Cơ sở tri thức** (`/app/knowledge`) | Tìm kiếm ngữ nghĩa tài liệu kỹ thuật canh tác & sâu bệnh | `POST /api/v1/knowledge/search` | `knowledge.search` | - | L0 (Read) | P1 | **SẴN CÓ** |
| **Cơ sở tri thức** (`/app/knowledge`) | Xem chi tiết metadata tài liệu trong Knowledge Base | `GET /api/v1/knowledge/documents/{id}` | - | `document.get` | L0 (Read) | P2 | **ĐÃ TRIỂN KHAI** |
| **Cơ sở tri thức** (`/app/knowledge`) | Đối soát và kiểm tra text chunks thực tế phục vụ RAG Provenance | `GET /api/v1/knowledge/documents/{id}/chunks` | - | `document.get_chunks` | L0 (Read) | P2 | **ĐÃ TRIỂN KHAI** |
| **Duyệt Tri thức** (`/app/review-queue`) | Thẩm định và duyệt tài liệu tri thức đưa vào hệ sinh thái RAG | `POST /api/v1/knowledge/review` | - | `knowledge.approve_document` | L2 (Governance) | P3 | **LẬP KẾ HOẠCH** |
| **Quản lý tài nguyên** (`/app/resources`) | Liệt kê và truy xuất danh sách các trang trại (Farms) | `GET /api/v1/farms` | - | `farm.list` | L0 (Read) | P1 | **ĐÃ TRIỂN KHAI** |
| **Quản lý tài nguyên** (`/app/resources`) | Xem chi tiết thông số tọa độ, diện tích trang trại | `GET /api/v1/farms/{id}` | - | `farm.get` | L0 (Read) | P1 | **ĐÃ TRIỂN KHAI** |
| **Quản lý tài nguyên** (`/app/resources`) | Danh sách các lô/thửa (Plots, Zones) trong trang trại | `GET /api/v1/farms/{id}/plots` | - | `plot.list` | L0 (Read) | P1 | **ĐÃ TRIỂN KHAI** |
| **Quản lý tài nguyên** (`/app/resources`) | Liệt kê danh sách tài khoản người dùng, nhân sự theo vai trò | `GET /api/v1/users` | - | `user.list` | L0 (Admin View) | P2 | **ĐÃ TRIỂN KHAI** |
| **Quản lý tài nguyên** (`/app/resources`) | Xem chi tiết hồ sơ tài khoản người dùng | `GET /api/v1/users/{id}` | - | `user.get` | L0 (Admin View) | P2 | **ĐÃ TRIỂN KHAI** |
| **Quản lý tài nguyên** (`/app/resources`) | Vô hiệu hóa (khóa mềm) tài khoản người dùng vi phạm | `PATCH /api/v1/users/{id}/status` | - | `user.deactivate` | L3 (Destructive Admin) | P1 | **ĐÃ TRIỂN KHAI (CÓ HITL)** |
| **Quản lý MCP** (`/app/mcp-workspace`) | Quản lý vòng đời tool, kích hoạt/vô hiệu hóa tool nội bộ | `GET/POST /api/v1/mcp/tools` | `system.search_tools` | - | L1 (System Config) | P2 | **SẴN CÓ** |
| **Thông báo** (`/app/notifications`) | Truy vấn danh sách cảnh báo, thông báo sự cố telemetry | `GET /api/v1/notifications` | - | `notification.list` | L0 (Read) | P2 | **ĐÃ TRIỂN KHAI** |
| **Thông báo** (`/app/notifications`) | Đánh dấu thông báo đã đọc | `POST /api/v1/notifications/{id}/read` | - | `notification.mark_read` | L1 (State Update) | P2 | **ĐÃ TRIỂN KHAI** |
| **Thông báo** (`/app/notifications`) | Gửi email hoặc webhook cảnh báo ngưỡng | `POST /api/v1/notifications/send` | `notification.send` | - | L1 (Side Effect) | P2 | **SẴN CÓ** |
| **Tài liệu & Đánh giá** (`/app/docs`) | Truy xuất tài liệu hệ thống & kết quả kiểm thử năng lực AI | Local Filesystem | `filesystem.read_file` | - | L0 (Read) | P3 | **SẴN CÓ** |

---

## 3. TỔNG KẾT MỨC ĐỘ BAO PHỦ
- **Tổng số năng lực nghiệp vụ rà soát**: 24 năng lực nghiệp vụ cốt lõi.
- **Số năng lực đã có tool đầy đủ**: 15 / 24.
- **Số năng lực bị thiếu trước đợt kiểm toán**: 9 / 24.
- **Số công cụ mới đã hoàn thành triển khai trong đợt này**: 8 công cụ:
  1. `farm.list`
  2. `farm.get`
  3. `plot.list`
  4. `user.list`
  5. `user.get`
  6. `user.deactivate` (Bảo vệ HITL cấp L3, chặn tự khóa, chặn khóa admin cuối)
  7. `device.get_detail`
  8. `pump.get_history`
  9. `document.get`
  10. `document.get_chunks`
  11. `notification.list`
  12. `notification.mark_read`
- **Tỷ lệ bao phủ hiện tại**: **95.8%** (23 / 24 nghiệp vụ, chỉ còn 1 năng lực chuyên sâu duyệt tri thức theo hàng đợi dành riêng cho chuyên gia nông học).

