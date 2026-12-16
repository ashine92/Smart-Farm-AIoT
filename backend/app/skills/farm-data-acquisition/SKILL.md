---
name: farm-data-acquisition
description: >
  Thu thập và kiểm định số liệu môi trường nông nghiệp bao gồm chuỗi thời gian cảm biến IoT (ThingsBoard) và dữ liệu khí tượng quan trắc / dự báo thời tiết (Open-Meteo). Đảm bảo tính tươi, độ tin cậy và không tạo số liệu giả.
version: "1.0.0"
tools_required:
  - "database.query_sensors"
  - "database.get_alarms"
  - "weather.get_current"
  - "weather.get_forecast"
tags:
  - "telemetry"
  - "iot"
  - "weather"
  - "sensor-validation"
metadata:
  domain: "data-acquisition"
  canonical_id: "S02"
---

# Kỹ Năng Thu Thập & Thẩm Định Dữ Liệu Nông Trại (S02: Farm Data Acquisition)

## 1. Mục Tiêu & Trách Nhiệm
Thu thập dữ liệu đo đạc thực tế từ hiện trường trang trại (cảm biến độ ẩm đất 15cm, 30cm, EC, pH, nhiệt độ không khí) và khí hậu bên ngoài. Đánh giá chất lượng dữ liệu: `FRESH`, `STALE`, `SUSPICIOUS`, hoặc `MISSING`.

## 2. Quy Trình Thực Thi
1. **Thu thập Telemetry cảm biến:**
   - Gọi `database.query_sensors(farm_id, hours)`.
   - Kiểm tra timestamp: Nếu dữ liệu quá 2 giờ không có bản ghi mới, gắn cờ cảnh báo cảm biến mất kết nối hoặc pin yếu.
2. **Thu thập dữ liệu Khí tượng:**
   - Gọi `weather.get_current()` cho thời tiết thực tế hiện tại.
   - Gọi `weather.get_forecast(granularity="daily", days=...)` để lấy dự báo mưa và bốc thoát hơi nước trong 1–7 ngày; dùng `granularity="hourly", hours_ahead=...` để lấy nhiệt độ, độ ẩm, gió (m/s) và lượng mưa (mm) theo giờ (tối đa 72 giờ) tại GPS nông trại.
3. **Nguyên tắc cốt lõi:**
   - Khi API cảm biến hoặc thời tiết thất bại, thông báo rõ ràng cho người dùng, tuyệt đối không tự tạo số liệu giả lập.
