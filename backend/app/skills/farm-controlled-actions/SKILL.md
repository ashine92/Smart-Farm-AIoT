---
name: farm-controlled-actions
description: >
  Điều phối các hành vi có tác động vật lý (bật/tắt máy bơm tưới, van điện từ), thay đổi cấu hình thiết bị IoT hoặc các thao tác quản trị nhạy cảm. Bắt buộc thực thi cơ chế Human-in-the-Loop tại backend.
version: "1.0.0"
tools_required:
  - "device.control"
  - "device.get_detail"
  - "pump.get_history"
  - "database.get_devices"
  - "database.query_sensors"
tags:
  - "controlled-actions"
  - "actuation"
  - "hitl"
  - "iot-safety"
metadata:
  domain: "iot-actuation"
  canonical_id: "S06"
---

# Kỹ Năng Điều Khiển Tác Động Có Kiểm Soát (S06: Farm Controlled Actions)

## 1. Nguyên Tắc An Toàn Tối Cao (Safety & HITL Enforcement)
Bản thân Skill này không phải là lớp bảo vệ duy nhất. Toàn bộ các thao tác thay đổi trạng thái phần cứng đều được bảo vệ bởi **Backend Approval Gateway** và **Khóa Liên Động An Toàn (Safety Interlocks)**:

1. **Khóa Độ Ẩm Cao:** Nếu độ ẩm đất hiện tại $\ge 38\%$, hệ thống tự động khóa lệnh bật bơm để bảo vệ rễ cây dứa MD2 khỏi úng thối.
2. **Khóa Thời Tiết:** Nếu dự báo mưa $\ge 15\text{ mm}$ trong 48 giờ tới, hệ thống tự động khóa lệnh bật bơm.
3. **Phê Duyệt Bắt Buộc (L2 Risk):** Mọi lệnh bật/tắt thiết bị đều sinh mã phê duyệt (`action_id` với thời hạn 5 phút). Chỉ khi người dùng có thẩm quyền xác nhận, lệnh RPC mới được truyền xuống phần cứng.
4. **Phân Định Trạng Thái:**
   - `COMMAND_SENT`: Lệnh RPC đã được gửi thành công qua mạng.
   - `DEVICE_CONFIRMED`: Trạng thái thiết bị đã được cảm biến/telemetry xác nhận đang hoạt động thực tế.
