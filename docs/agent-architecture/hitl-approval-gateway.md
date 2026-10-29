# Backend Human-in-the-Loop (HITL) Gateway Specification

---

## 1. Nguyên Tắc Thiết Kế Cốt Lõi (Architecture Principles)

Cơ chế Human-in-the-Loop (HITL) được bảo vệ tại **biên thực thi backend (Backend Execution Boundary)**, không dựa dẫm vào khả năng tự kiểm soát của LLM hay lời nhắc trong System Prompt:
1. **Zero-Trust LLM:** LLM chỉ có quyền sinh đề xuất hành động (`action_id`), không có quyền tự động kích hoạt phần cứng.
2. **Atomic Single-Use Consumption:** Mỗi token phê duyệt (`action_id`) chỉ có giá trị sử dụng đúng một lần, chống tấn công Replay Attack.
3. **Canonical Parameter Hash:** Mọi tham số lệnh (device_id, action, duration) đều được băm SHA-256 (`param_hash`). Nếu người dùng hoặc kẻ tấn công cố sửa đổi tham số sau khi đã tạo phê duyệt (ví dụ: đổi từ 15 phút thành 120 phút), token lập tức bị hủy bỏ.
4. **Phân Định Trạng Thái:**
   - `PROPOSED` $\rightarrow$ `PENDING` $\rightarrow$ `CONSUMED/APPROVED` $\rightarrow$ `COMMAND_SENT` $\rightarrow$ `DEVICE_CONFIRMED`.

---

## 2. Phân Cấp Rủi Ro Công Cụ (Tool Risk Levels)

| Cấp Rủi Ro | Loại Thao Tác | Cơ Chế Phê Duyệt | Danh Sách Công Cụ |
| :--- | :--- | :--- | :--- |
| **L0 (Automatic)** | Tra cứu dữ liệu, tính toán toán học, RAG, phân tích ảnh | Tự động thực thi theo quyền hạn RBAC | `kb.search`, `table.query`, `database.query_sensors`, `weather.get_current`, `weather.get_forecast`, `irrigation.analyze_need`, `classify_pineapple_disease`, `web.search` |
| **L1 (Conditional)** | Tạo tệp báo cáo, lưu trữ tạm thời, gửi cảnh báo theo luật | Tự động nếu nằm trong khuôn khổ luật đã duyệt; cần duyệt nếu vượt phạm vi | `report.write` (`filesystem.write_report`), `notification.send` (theo cấu hình rules) |
| **L2 (Mandatory Human Approval)** | Điều khiển phần cứng vật lý, bật/tắt trạm bơm tưới | **Bắt buộc con người phê duyệt 2 bước qua Dashboard** | `device.control`, `iot.pump_start`, `iot.pump_stop` |
| **L3 (Enhanced Approval)** | Thao tác xóa vĩnh viễn dữ liệu, xóa thiết bị, xóa dự án | Cần quyền Quản trị viên cấp cao (Admin) và xác thực nâng cao | `device.delete`, `farm.delete`, `kb.folder_delete` |

---

## 3. Kết Quả Kiểm Thử Bảo Mật (Security Validation Results)

Đã hoàn thành bộ 4 kiểm thử tự động tại `backend/tests/test_hitl_gateway_security.py`:
- `test_normal_pending_action_and_consumption`: Quy trình phê duyệt chuẩn $\rightarrow$ **PASS**.
- `test_replay_attack_prevention`: Ngăn chặn tấn công thực thi lặp (Replay attack) $\rightarrow$ **PASS**.
- `test_cross_tenant_isolation`: Người dùng Farm A không thể duyệt lệnh của Farm B $\rightarrow$ **PASS**.
- `test_tampered_device_or_action_rejected`: Sửa đổi tham số thiết bị hoặc hành động bị từ chối $\rightarrow$ **PASS**.
