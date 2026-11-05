# KIỂM TOÁN KIẾN TRÚC TỌA ĐỘ & BẢN ĐỒ GIS NÔNG TRẠI (LOCATION ARCHITECTURE AUDIT)

## 1. TỔNG QUAN HỆ TỌA ĐỘ & MÔ HÌNH GIS
- **Hệ quy chiếu tọa độ chuẩn (CRS)**: **WGS84 / EPSG:4326** (Vĩ độ - Latitude, Kinh độ - Longitude theo hệ thập phân `decimal degrees`).
  - Phạm vi vĩ độ: $[-90.0^\circ, +90.0^\circ]$ (Bán cầu Bắc: giá trị dương, Bán cầu Nam: giá trị âm).
  - Phạm vi kinh độ: $[-180.0^\circ, +180.0^\circ]$ (Bán cầu Đông: giá trị dương, Bán cầu Tây: giá trị âm).
  - Độ chính xác lưu trữ: Kiểu số thực `FLOAT / DOUBLE PRECISION` trong PostgreSQL và Python float (tương đương 6-8 chữ số thập phân, mang lại độ phân giải không gian $\approx 0.01 - 1.1\text{m}$ trên thực địa).
  - **Quy tắc chuyển đổi**: Không thực hiện chuyển đổi CRS ngoài ý muốn; bảo lưu nguyên vẹn hệ WGS84 từ cơ sở dữ liệu tới Leaflet Map và Open-Meteo REST API.

---

## 2. PHÂN ĐỊNH PHẠM VI THỰC THỂ (ENTITY SCOPE ISOLATION)
Hệ thống AIoT phân cấp rõ rệt 4 lớp thực thể địa lý để tránh việc chỉnh sửa tọa độ nông trại làm ảnh hưởng ngoài ý muốn tới các thiết bị hoặc lô đất canh tác:

```
┌─────────────────────────────────────────────────────────────┐
│                 Nông trại (Farm Entity)                     │
│  - Tọa độ tâm điểm WGS84: (latitude, longitude)             │
│  - Phục vụ: Dịch vụ thời tiết Open-Meteo & Mô hình FAO-56   │
└──────────────────────────────┬──────────────────────────────┘
                               │ 1 : N
                               ▼
┌─────────────────────────────────────────────────────────────┐
│                  Lô/Thửa (Plot Entity)                      │
│  - Định danh: Zone D1, Zone D2 (Mã lô, diện tích m²)         │
│  - Không ghi đè polygon/ranh giới lô khi sửa tâm Farm       │
└──────────────────────────────┬──────────────────────────────┘
                               │ 1 : N
                               ▼
┌─────────────────────────────────────────────────────────────┐
│          Trạm quan trắc & Cảm biến (Sensor Nodes)           │
│  - Trạm thời tiết, Cảm biến đa tầng đất (SHT30, NPK, VWC)   │
│  - Thiết bị kế thừa vị trí theo lô, không bị đổi ID phần cứng│
└──────────────────────────────┬──────────────────────────────┘
                               │ 1 : N
                               ▼
┌─────────────────────────────────────────────────────────────┐
│           Cơ cấu chấp hành (Actuators / Pumps / Valves)     │
│  - Máy bơm tưới khu A, van điện từ phân khu                 │
│  - Điều khiển qua ThingsBoard RPC Token (Độc lập tọa độ)    │
└─────────────────────────────────────────────────────────────┘
```

- **Nguyên tắc an toàn**: Chỉnh sửa vị trí Nông trại (`Farm`) chỉ cập nhật tâm điểm hành chính và điểm tham chiếu vi khí hậu của nông trại. Tuyệt đối không thay đổi mã phần cứng (`device_id`), telemetry telemetry keys hay di chuyển dữ liệu đo đạc lịch sử.

---

## 3. PHỤ THUỘC THỜI TIẾT & BỐC THOÁT HƠI NƯỚC (WEATHER & FAO-56 DEPENDENCIES)
Các dịch vụ phụ thuộc vào tọa độ GPS của Farm gồm:
1. **Open-Meteo API Gateway** ([`open_meteo.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/services/weather/open_meteo.py)): Truy vấn nhiệt độ $T$, độ ẩm $RH$, bức xạ mặt trời $R_s$, tốc độ gió $u_2$, lượng mưa $P$ theo cặp `(latitude, longitude)`.
2. **Weather Database Cache** ([`weather_cache.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/models/weather_cache.py)): Bảng lưu trữ bản ghi thời tiết theo từng `farm_id`. Khi tọa độ nông trại thay đổi, hệ thống kích hoạt `weather_service.invalidate_cache(farm_id)` để xóa toàn bộ cache cũ, ngăn chặn việc sử dụng dự báo thời tiết của vị trí cũ.
3. **Mô hình cân bằng nước FAO-56** ([`fao56_service.py`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/services/irrigation/fao56_service.py)): Tọa độ vĩ độ $\phi$ được dùng trực tiếp trong phương trình tính độ lệch trục mặt trời $\delta$, khoảng cách tương đối Trái Đất - Mặt Trời $d_r$, và bức xạ ngoài khí quyển $R_a$. Tọa độ mới sẽ lập tức tái hiệu chỉnh $R_a$ và $ET_0$.

---

## 4. MA TRẬN PHÂN QUYỀN TRUY CẬP (RBAC & ACCESS CONTROL)
- **Xem vị trí (`farm.view`)**: Người dùng vai trò `ADMIN`, `FARM_MANAGER` và `FARMER` được phân công vào nông trại có quyền xem tọa độ và hiển thị bản đồ Leaflet.
- **Cập nhật vị trí (`farm.manage`)**: Chỉ có `ADMIN` và `FARM_MANAGER` (được phân công quản lý farm đó) mới có quyền lưu tọa độ mới. `FARMER` không có quyền chỉnh sửa.
- **Cô lập liên nông trại (Cross-farm Isolation)**: Bất kỳ yêu cầu nào cố gắng chỉnh sửa tọa độ của một trang trại không thuộc phạm vi phân quyền sẽ bị chặn ngay lập tức với mã lỗi `403 Forbidden`.
