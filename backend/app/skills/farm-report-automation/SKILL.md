---
name: farm-report-automation
description: >
  Tự động hóa tổng hợp báo cáo nông trại định kỳ (PDF/CSV/Markdown) và phát cảnh báo (In-App / Email / Webhook) theo các quy tắc đã được cấu hình trước. Phân định rõ giữa tạo báo cáo và gửi báo cáo ra bên ngoài.
version: "1.0.0"
tools_required:
  - "report.generate"
  - "filesystem.write_report"
  - "filesystem.read_file"
  - "filesystem.list_reports"
  - "notification.send"
  - "database.get_alarms"
tags:
  - "reporting"
  - "notifications"
  - "alerts"
  - "automation"
metadata:
  domain: "farm-operations"
  canonical_id: "S05"
---

# Kỹ Năng Tự Động Hóa Báo Cáo & Cảnh Báo (S05: Farm Report Automation)

## 1. Nguyên Tắc Quản Lý Báo Cáo & Cảnh Báo
1. **Tạo Báo Cáo (`report.generate` / `filesystem.write_report`):**
   - Thuộc cấp rủi ro L1 (Conditional). Được phép tạo và lưu trữ tệp báo cáo vào không gian lưu trữ đã cấp phép.
   - **Tạo báo cáo KHÔNG đồng nghĩa với tự ý gửi báo cáo đi.**
2. **Gửi Thông Báo (`notification.send`):**
   - Cảnh báo tự động chỉ được gửi tới người nhận trong phạm vi quy tắc đã được quản trị viên cấu hình.
   - Gửi báo cáo hoặc thông báo tới danh sách email mới bên ngoài bắt buộc phải đi qua quy trình phê duyệt Human-in-the-Loop.
