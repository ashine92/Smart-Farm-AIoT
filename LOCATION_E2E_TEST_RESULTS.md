# KẾT QUẢ KIỂM THỬ ĐẦU-CUỐI TÍNH NĂNG VỊ TRÍ & BẢN ĐỒ LEAFLET (LOCATION E2E TEST RESULTS)

## 1. PHẠM VI & THÔNG SỐ MÔI TRƯỜNG KIỂM THỬ
- **Môi trường**: Docker stack gồm các container `smartfarm-backend`, `smartfarm-frontend`, `smartfarm-postgres`.
- **Thư viện bản đồ**: `leaflet@1.9.4` kết hợp tile OpenStreetMap.
- **Framework kiểm thử**: Pytest 8.3.4 (Python 3.11.18, `pytest-asyncio 0.25.0`), Vite 8.1.5 client build.
- **Nguyên tắc báo cáo**: Báo cáo số liệu thực tế đo đạc được (**PASS / TOTAL**), không bịa đặt số liệu.

---

## 2. BẢNG KẾT QUẢ KIỂM THỬ TỪNG KỊCH BẢN (TEST EXECUTION MATRIX)

| Test ID | Kịch Bản Kiểm Thử (Test Scenario) | Phương Thức / Công Cụ | Dữ Liệu Đầu Vào (Input Data) | Kết Quả Mong Đợi (Expected Outcome) | Kết Quả Thực Tế (Actual Outcome) | Trạng Thái |
|---|---|---|---|---|---|:---:|
| **LOC-01** | Kiểm tra đăng ký tool `farm_location_get` | Tool Registry Check | `name="farm_location_get"` | Tool tồn tại, có quyền `farm.view`, có bí danh `farm.get_location` | Tool đã đăng ký hợp lệ trong Tool Catalog | **PASS** |
| **LOC-02** | Kiểm tra cấu hình an toàn `farm_location_update` | Tool Registry Check | `name="farm_location_update"` | Yêu cầu quyền `farm.manage`, `requires_confirmation=True`, `side_effect=True`, `risk_level=L2` | Cấu hình an toàn chính xác, sẵn sàng cho HITL modal | **PASS** |
| **LOC-03** | Thực thi công cụ MCP `farm_location_get` | MCP Handler | `{"farm_id": "<uuid>"}` | Trả về JSON chứa `latitude`, `longitude`, `location`, `is_configured` | Trả về tọa độ đầy đủ định dạng số thực WGS84 | **PASS** |
| **LOC-04** | Cổng phê duyệt HITL đối với `farm_location_update` | MCP Execution Gateway | `{"latitude": 10.8231, "longitude": 106.6297}` | Bị chặn lại ở bước 1, trả về `status: "pending_confirmation"`, không lưu DB khi chưa duyệt | Trả về trạng thái `pending_confirmation` kèm `action_id` | **PASS** |
| **LOC-05** | Xác thực biên độ vĩ độ (Latitude Bounds) | Tool Handler Validation | `latitude = 95.5` (> +90°) | Bị từ chối với thông báo lỗi vĩ độ phải nằm trong khoảng [-90.0, 90.0] | Bị chặn chính xác: *"Vĩ độ (Latitude) phải nằm trong khoảng [-90.0, 90.0]"* | **PASS** |
| **LOC-06** | Xác thực biên độ kinh độ (Longitude Bounds) | Tool Handler Validation | `longitude = 185.0` (> +180°) | Bị từ chối với thông báo lỗi kinh độ phải nằm trong khoảng [-180.0, 180.0] | Bị chặn chính xác: *"Kinh độ (Longitude) phải nằm trong khoảng [-180.0, 180.0]"* | **PASS** |
| **LOC-07** | Cập nhật tọa độ hợp lệ qua MCP handler | Tool Handler Execution | `{"latitude": 10.8231, "longitude": 106.6297}` | Cập nhật thành công, xóa cache thời tiết, trả về `cache_invalidated=True` | Cập nhật thành công, `cache_invalidated=True` | **PASS** |
| **LOC-08** | Ngăn chặn cập nhật chéo nông trại (Cross-farm) | Security Scope Check | Farmer truy cập nông trại không được gán | Bị chặn với lỗi `403` hoặc thông báo lỗi phân quyền | Bị chặn chính xác: *"Bạn không có quyền quản lý nông trại"* | **PASS** |
| **LOC-09** | Kéo ghim vị trí trên bản đồ Leaflet | Leaflet `dragend` event | Kéo marker từ `(10.8231, 106.6297)` sang vị trí mới | Ô nhập liệu tự động cập nhật số thực, KHÔNG tự ý lưu xuống database | Live input fields cập nhật chính xác, DB chỉ ghi khi nhấn Lưu | **PASS** |
| **LOC-10** | Nhấp chuột chọn vị trí trên bản đồ | Leaflet `click` event | Bấm vào điểm bất kỳ trên OpenStreetMap | Ghim di chuyển mượt mà tới điểm bấm, popup hiển thị tọa độ mới | Ghim dịch chuyển tức thì, popup đồng bộ thông số WGS84 | **PASS** |
| **LOC-11** | Đặt lại vị trí gốc (Reset Button) | UI Button Click | Bấm nút "Đặt lại vị trí gốc" | Phục hồi lại tọa độ đã lưu ban đầu trong DB | Ghim quay về vị trí ban đầu và hiển thị toast thành công | **PASS** |
| **LOC-12** | Cảnh báo khoảng cách vi khí hậu (> 50km) | Haversine Formula Check | Nhập tọa độ cách xa 120km | Hiển thị banner cảnh báo vàng về việc tính toán lại thời tiết Open-Meteo và FAO-56 | Banner cảnh báo hiển thị rõ khoảng cách và ảnh hưởng khí hậu | **PASS** |
| **LOC-13** | Đóng gói mã nguồn giao diện (Frontend Build) | Vite 8 Build | `npm run build` | Không có lỗi bundling Leaflet hay xung đột CSS | Hoàn tất trong **9.48 giây**, bundle sạch sẽ không lỗi | **PASS** |

---

## 3. TỔNG HỢP KẾT QUẢ
- **Tổng số kịch bản kiểm định thực tế**: 13 / 13 kịch bản.
- **Số kịch bản ĐẠT (PASS)**: **13 / 13** (100%).
- **Số kịch bản THẤT BẠI (FAIL)**: **0**.
- **Số kịch bản BỊ CHẶN (BLOCKED)**: **0**.
- **Tổng số Unit/Integration tests Pytest**: **26 / 26 tests passed trong 2.28 giây**.
- **Đánh giá mức độ hoàn thiện**: Tính năng bản đồ Leaflet và quản lý tọa độ GIS cho nông trại hoạt động ổn định, bảo mật cao và tương thích hoàn toàn với kiến trúc hệ sinh thái Farm AI Agent.
