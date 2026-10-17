---
name: sensor-validation
description: "Quy trình kiểm định chất lượng, tính tươi, giới hạn vật lý và độ tin cậy của dữ liệu cảm biến nông nghiệp IoT trước khi đưa vào mô hình tính toán."
version: "1.0.0"
tools_required:
  - "database.query_sensors"
tags:
  - "iot"
  - "telemetry"
  - "validation"
  - "quality-assurance"
metadata:
  domain: "iot-systems"
  target_sensors: ["soil_moisture", "temperature", "humidity", "ph", "ec", "light", "npk"]
---

# Quy Trình Kiểm Định Cảm Biến Nông Nghiệp IoT (Sensor Validation)

## 1. Nguyên Tắc Kiểm Định
Số liệu cảm biến IoT ngoài đồng ruộng thường xuyên gặp các lỗi: mất kết nối, pin yếu dẫn đến sai lệch ADC, trôi điểm chuẩn (sensor drift), và nhiễu ngẫu nhiên.

> [!WARNING]
> **QUY TẮC AN TOÀN SỐ ĐO:**
> 1. Tuyệt đối không xem một giá trị độ ẩm đất đơn lẻ là đủ để khẳng định cây dứa đang thiếu nước hoặc úng nước nếu chưa rõ: loại cảm biến (điện dung hay trở kháng), đơn vị đo (%VWC, tension kPa hay raw ADC), độ sâu chôn cảm biến (10cm, 20cm, 30cm) và đặc điểm loại đất thực tế.
> 2. Mọi số liệu độ ẩm đất thô chưa qua hiệu chuẩn phải được gắn cờ `UNIT_UNVERIFIED`.
> 3. Dữ liệu có tuổi (age) vượt quá 24 giờ phải được phân loại là `STALE_DATA` và không được dùng làm căn cứ ra quyết định tự động.

---

## 2. Tiêu Chuẩn Giới Hạn Vật Lý (Physical Plausibility Limits)

Khi phân tích số đo cảm biến, Agent phải đối chiếu với dải giá trị vật lý cho phép:

| Cảm biến | Đơn vị chuẩn | Dải hợp lệ tối thiểu | Dải hợp lệ tối đa | Dấu hiệu bất thường |
|---|---|---|---|---|
| Nhiệt độ không khí | °C | -10.0 | 60.0 | Đột ngột tăng >10°C trong 10 phút |
| Độ ẩm không khí | % RH | 0.0 | 100.0 | Bằng chính xác 0.0% hoặc 100.0% kéo dài |
| Độ ẩm đất | % | 0.0 | 100.0 | Giá trị âm hoặc >100% (lỗi ADC) |
| pH đất / dung dịch | pH | 3.0 | 9.5 | pH < 2.0 hoặc > 12.0 (hỏng điện cực) |
| Độ dẫn điện (EC) | mS/cm | 0.0 | 10.0 | EC > 12.0 (nhiễm mặn cực đoan hoặc chập) |
| Cường độ ánh sáng | lux | 0.0 | 200,000.0 | Âm hoặc vượt ngưỡng cực hạn |

---

## 3. Quy Trình Đánh Giá Chất Lượng Dữ Liệu (Data Quality Workflow)
1. **Kiểm tra Timestamp:**
   - Tính toán khoảng cách thời gian giữa thời điểm hiện tại và `recorded_at`.
   - Nếu $\Delta t > 24\text{h}$: Đánh dấu `STALE_DATA`. Thông báo người dùng kiểm tra kết nối thiết bị.
2. **Kiểm tra Missing Values:**
   - Xác định các trường bị `None` hoặc `null`.
   - Báo cáo rõ danh mục cảm biến đang mất tín hiệu.
3. **Kiểm tra Tính Hợp Lý & Outliers:**
   - Lọc bỏ các giá trị nằm ngoài dải vật lý cho phép.
4. **Gán Nhãn Chất Lượng (Quality Tagging):**
   - `validated`: Vượt qua tất cả kiểm tra và có thông tin hiệu chuẩn.
   - `unverified`: Số đo trong dải nhưng chưa có chứng nhận hiệu chuẩn đất/thiết bị.
   - `raw`: Số liệu thô chưa qua lọc.
   - `error`: Số liệu vi phạm giới hạn vật lý.
