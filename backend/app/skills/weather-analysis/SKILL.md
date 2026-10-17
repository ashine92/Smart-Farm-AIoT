---
name: weather-analysis
description: "Phân tích số liệu khí tượng, phân định dữ liệu đo đạc thực tế, dữ liệu dự báo và tham số ước tính phục vụ nông nghiệp chính xác."
version: "1.0.0"
tools_required:
  - "weather.get_current"
  - "weather.get_forecast"
tags:
  - "weather"
  - "meteorology"
  - "forecast"
  - "evapotranspiration"
metadata:
  domain: "meteorology"
  sources: ["OpenWeatherMap", "In-situ Station"]
---

# Quy Trình Phân Tích Dữ Liệu Khí Tượng Nông Nghiệp (Weather Analysis)

## 1. Nguyên Tắc Phân Loại Nguồn Dữ Liệu
Để phục vụ tính toán khoa học FAO-56 và cảnh báo thiên tai, Agent **PHẢI** phân biệt rõ ràng 3 cấp độ dữ liệu khí quyển:

1. **Dữ liệu đo đạc thực tế (Measured Data):**
   - Được đo từ trạm thời tiết hoặc cảm biến nhiệt/ẩm/gió tại hiện trường.
   - Có độ tin cậy cao nhất cho thời điểm hiện tại và quá khứ gần.
2. **Dữ liệu dự báo (Forecast Data):**
   - Được mô hình khí hậu dự đoán trong tương lai (1 đến 5 ngày tới).
   - Mang tính xác suất (đặc biệt là xác suất mưa và lượng mưa tích lũy).
   - Dùng để lập kế hoạch tưới phòng ngừa hoặc hoãn tưới.
3. **Dữ liệu ước tính khoa học (Estimated Data):**
   - Các đại lượng không có cảm biến đo trực tiếp (ví dụ: Bức xạ mặt trời $R_s$, Áp suất hơi bão hòa $e_s$, Bốc thoát hơi $ET_0$).
   - Bắt buộc phải tính toán bằng các công thức chuẩn hóa đã được FAO kiểm chứng (như công thức Hargreaves đối với bức xạ khi chỉ có $T_{max}, T_{min}$).

---

## 2. Quy Trình Phân Tích Biến Khí Tượng

### Bước 1: Trích xuất biến vi khí hậu tức thời
- Truy xuất nhiệt độ ($T$), độ ẩm không khí ($RH$), lượng mưa tức thời, tốc độ gió quy đổi tại độ cao 2m ($u_2$).
- Đánh giá chỉ số thâm hụt áp suất hơi nước ($VPD$):
  - $VPD < 0.5\text{ kPa}$: Không khí quá ẩm, nguy cơ nấm bệnh cao.
  - $0.5 \le VPD \le 1.5\text{ kPa}$: Dải tối ưu cho cây dứa và cây ăn trái nhiệt đới.
  - $VPD > 2.0\text{ kPa}$: Không khí khô nóng, áp lực thoát hơi nước mạnh.

### Bước 2: Đánh giá lượng mưa dự báo (Rainfall Forecast)
- Tổng hợp lượng mưa dự báo trong 24h và 48h tới.
- Phân loại cấp mưa:
  - Mưa nhỏ (< 5 mm): Thường bị bốc hơi mặt đất, lượng nước thấm vào vùng rễ không đáng kể.
  - Mưa vừa (5 – 15 mm): Cung cấp nước hiệu quả, có thể giảm 50% định mức tưới.
  - Mưa lớn (> 15 mm): Đủ bù đắp thâm hụt vùng rễ, kích hoạt **chính sách hoãn tưới tự động**.

### Bước 3: Minh bạch trong báo cáo người dùng
- Trong mọi câu trả lời, luôn ghi chú rõ nguồn gốc dữ liệu: trạm đo thực tế, OpenWeatherMap hay mô phỏng phát triển.
