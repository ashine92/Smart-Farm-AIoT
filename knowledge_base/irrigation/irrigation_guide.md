# Kỹ Thuật Tưới Tiêu và Quản Lý Độ Ẩm Nông Trại Thông Minh (AIoT)

## 1. Nguyên lý quản lý độ ẩm cho cây dứa và cây trồng cạn
- Cây dứa có cơ chế quang hợp CAM (Crassulacean Acid Metabolism), đóng khí khổng vào ban ngày để giảm thoát hơi nước và mở vào ban đêm.
- Độ ẩm đất tối ưu: **60% - 70% dung tích ẩm đồng ruộng (Field Capacity)**.
- Khi độ ẩm đất < 45%: Cây bắt đầu bị stress nhiệt, lá chuyển sang màu nâu tím và giảm tốc độ tích lũy sinh khối.
- Khi độ ẩm đất > 85% kéo dài trên 24 giờ: Rễ bị yếm khí, nguy cơ bùng phát nấm *Phytophthora* và bệnh thối rễ tăng gấp 4 lần.

## 2. Thiết lập thông số điều khiển tự động AIoT (Edge Service Rules)
1. **Lô cây con (Giai đoạn 0 - 3 tháng):**
   - Ngưỡng kích hoạt bơm tưới: Độ ẩm đất < 55%.
   - Ngưỡng ngắt bơm tưới: Độ ẩm đất đạt 70%.
   - Thời gian tưới mỗi chu kỳ: 10 - 15 phút vào sáng sớm (6:00 - 8:00) hoặc chiều mát (16:30 - 18:00).
2. **Lô nuôi quả (Giai đoạn sau ra hoa):**
   - Ngưỡng kích hoạt bơm: Độ ẩm đất < 60%.
   - Ngưỡng ngắt bơm: Độ ẩm đất đạt 75%.
3. **Cảnh báo an toàn (Safety Guardrail):**
   - Tự động ngắt tưới và cảnh báo khẩn cấp nếu cảm biến đo độ ẩm đất > 85% hoặc phát hiện rò rỉ đường ống.
