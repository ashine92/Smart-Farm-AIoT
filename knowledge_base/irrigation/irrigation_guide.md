# Smart Irrigation Guide for Pineapple (Hướng Dẫn Tưới Tiêu Thông Minh Cây Dứa)

## Water Requirements (Nhu cầu nước cây dứa)

Cây dứa có cơ chế quang hợp CAM (Crassulacean Acid Metabolism) giúp tiết kiệm nước và chịu hạn rất tốt, tuy nhiên để đạt năng suất cao và trái mọng nước, việc cấp nước có kiểm soát là yếu tố sống còn:
- **Nhu cầu độ ẩm đất tối ưu**: **50% – 65%**.
- **Nguy cơ ngập úng**: Nếu độ ẩm đất > 75% kéo dài hơn 24 giờ, hệ rễ dứa sẽ bị thiếu oxy dẫn tới thối rễ và chết ngọn.
- **Phương pháp tưới tốt nhất**: Hệ thống tưới nhỏ giọt dọc luống dứa (*Drip Irrigation*) kết hợp màng phủ nilon đen.

---

## Stage-Specific Irrigation (Lịch tưới theo giai đoạn)

| Giai đoạn sinh trưởng | Nhu cầu nước (L/cây/tuần) | Độ ẩm đất mục tiêu (%) | Chu kỳ tưới khuyến nghị |
|---|---|---|---|
| **Mới đặt chồi (0-1 tháng)** | 1.5 - 2.0 | 60 - 65% | 2 ngày/lần để nhanh bén rễ mới |
| **Phát triển sinh khối lá (2-8 tháng)** | 2.5 - 3.5 | 50 - 60% | 3-4 ngày/lần |
| **Xử lý ra hoa (9-10 tháng)** | 0.5 - 1.0 (Siết nước nhẹ) | 40 - 45% | Giảm tưới để kích thích phân hóa mầm hoa |
| **Phát triển trái & Nuôi trái (11-14 tháng)**| 3.0 - 4.0 | 55 - 65% | Duy trì đều đặn để quả to, mắt nở đều |
| **Trước thu hoạch 2 tuần** | 0 (Cắt nước hoàn toàn) | < 40% | Cắt nước để cô đặc đường Brix và chống thối quả |

---

## Smart Automation Rules (Quy tắc tự động hóa tưới dứa)

```
// Quy tắc điều khiển bơm tưới thông minh qua AI Agent / ThingsBoard Rule Engine

IF soil_moisture < 48% AND weather_forecast.rain_probability < 40% THEN
    ACTIVATE water_pump
    SET duration = 25 minutes
    LOG: "Tưới nhỏ giọt bổ sung cho luống dứa"
ENDIF

IF soil_moisture >= 65% OR weather_forecast.is_raining == TRUE THEN
    STOP water_pump
    LOG: "Đã đạt độ ẩm đất chuẩn hoặc có mưa, ngắt bơm tưới"
ENDIF

IF soil_moisture > 75% AND duration > 12_hours THEN
    SEND_ALERT: "Cảnh báo ngập úng luống dứa! Cần mở rãnh thoát nước khẩn cấp phòng thối nõn."
ENDIF
```
