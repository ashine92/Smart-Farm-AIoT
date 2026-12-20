# Kiểm tra dashboard ngày 19/12/2026

## Những điểm đã sửa

- Bảng dự báo: số liệu bình thường màu đen trong giao diện sáng; màu sáng dễ đọc trong giao diện tối. Nhiệt độ ngoài khoảng cấu hình 20–35°C, cân bằng ngày ≤ −2,5 mm và hoãn tưới do mưa ngày ≥ 10 mm hiển thị đỏ. Các quy tắc này được ghi rõ là tham khảo.
- Bỏ khuyến nghị thời lượng tưới 30 phút gán cứng. P − ET₀ chưa đủ để tính nhu cầu nước vùng rễ hoặc thời lượng vận hành bơm.
- Nhật ký: nhiệt độ/ẩm không khí, nhiệt độ/ẩm đất, pH, EC, độ mặn, N/P/K riêng, bơm và các trường bổ sung khi có dữ liệu. Thống nhất đánh giá bảng theo `SENSOR_META.normal`; thiếu dữ liệu hiển thị `--`, không suy diễn bơm OFF.
- Nhật ký dùng `log_items` trước khi điền giá trị cũ cho biểu đồ. Các bản ghi mới đồng bộ vào PostgreSQL cũng giữ số đo thực nhận, không điền giá trị của lần đo trước.
- Lịch sử dài hoặc nhiều trạm được chia nhỏ khi đạt giới hạn 10.000 dòng, loại bản ghi trùng theo trạm/thời điểm và chỉ hiển thị nhật ký trong khoảng người dùng chọn.
- Hiển thị chu kỳ từ cấu hình máy chủ, mặc định 300 giây. Cảnh báo khoảng gián đoạn vượt chu kỳ với dung sai 30 giây; không tạo số đo giả để lấp khoảng thiếu.
- Phần xu hướng cảm biến chỉ còn NPK. Bỏ các biểu đồ không khí, đất/pH và EC/độ mặn trong phần này.
- Bỏ các số thời tiết mặc định khi thiếu dữ liệu; không lấy nhiệt độ không khí làm nhiệt độ đất. Chỉ lấy bản ghi có `is_today` cho số liệu ngày hiện tại.
- Gắn cảnh báo cho nguồn `offline-climatology`; không đưa ra khuyến nghị dự báo từ nguồn này. Giải thích cân bằng khí hậu và ngưỡng tham khảo, bỏ hằng số RAW ≈ 25 mm không gắn với cấu hình đất.

## Phạm vi xác minh thực tế

Đã đối chiếu UI với API lịch sử ThingsBoard/PostgreSQL, ánh xạ trường cảm biến, cấu hình chu kỳ và API cân bằng khí hậu. Đây là kiểm tra tính đúng của phần mềm; chưa phải đối chứng số đo với thiết bị chuẩn ngoài đồng.

- Chu kỳ 300 giây là cấu hình kỳ vọng. Dashboard không thể bảo đảm thiết bị luôn gửi đúng 5 phút hoặc khôi phục số đo chưa được thu thập.
- Ngưỡng nông học đang là cấu hình tham khảo. Cần hiệu chuẩn theo cảm biến, đất và giai đoạn cây trước khi xem chúng là ngưỡng vận hành ngoài đồng.
- Schema PostgreSQL hiện tại không lưu riêng độ mặn, bơm, CO₂, pin và RSSI. Những trường này có thể hiển thị từ lịch sử ThingsBoard khi được gửi lên; nguồn PostgreSQL dự phòng có thể thiếu chúng. Dashboard hiển thị `--` cho trường thiếu.
- Dữ liệu PostgreSQL cũ từng được lưu sau bước điền giá trị cũ không có thông tin để truy ngược giá trị nào là đo trực tiếp. Thay đổi không sửa hoặc ghi đè lịch sử cũ.
- API thời tiết hiện có tọa độ mặc định nếu nông trại chưa cấu hình GPS. Cần cấu hình đúng vị trí để thời tiết phản ánh khu vực canh tác.

## Kiểm chứng

- `npm run build`: thành công.
- `node --test tests/dashboardTelemetry.test.mjs tests/dashboardTelemetryRender.test.mjs`: 7 kiểm thử qua, gồm màu bảng render, dữ liệu thiếu/0, hoãn tưới, nguồn ngoại tuyến, gián đoạn chu kỳ và lịch sử nhiều trạm vượt 10.000 dòng.
- `python -m pytest tests/unit/test_dashboard_measured_logs.py tests/unit/test_telemetry_field_mapping.py -q`: 5 kiểm thử qua, gồm tách số đo thực nhận khỏi dữ liệu biểu đồ và ánh xạ nhiệt độ đất/không khí.
