# BÁO CÁO TRIỂN KHAI BẢN ĐỒ LEAFLET & CHỈNH SỬA TỌA ĐỘ (LEAFLET LOCATION IMPLEMENTATION)

## 1. THIẾT KẾ COMPONENT BẢN ĐỒ LEAFLET
Component [`FarmLocationModal.jsx`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/frontend/src/components/FarmLocationModal.jsx) được xây dựng theo tiêu chuẩn Web GIS hiện đại, sử dụng thư viện lõi `leaflet@1.9.4` cùng Leaflet CSS, được tối ưu hóa cho React 18 và Vite 8.

### 1.1. Các đặc tính kỹ thuật cốt lõi
1. **Lớp bản đồ nền (Tile Layer)**:
   - Nguồn: OpenStreetMap Standard (`https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`).
   - Giới hạn mức phóng to: `maxZoom: 19`.
   - Ghi nhận quyền tác giả bắt buộc (Attribution):
     `&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a> contributors`.
   - **Bảo mật**: Không sử dụng hoặc hardcode bất kỳ API key bí mật nào trong mã nguồn giao diện.
2. **Ghim vị trí thông minh (Custom SVG DivIcon)**:
   - Thiết kế ghim hiện đại bằng vector SVG kết hợp hiệu ứng sóng radar nhấp nháy (`ping pulse animation`).
   - Ghim nổi bật trên cả nền bản đồ sáng lẫn tối, không phụ thuộc vào ảnh PNG mặc định của Leaflet vốn hay bị lỗi đường dẫn khi đóng gói Vite/Webpack.
3. **Tương tác hai chiều (Bidirectional Synchronization)**:
   - **Kéo ghim (`draggable: true`)**: Lắng nghe sự kiện `marker.on('dragend')` để đọc tọa độ thực tế và cập nhật tức thì vào các ô nhập liệu `latitude` và `longitude`.
   - **Bấm chọn vị trí (`map.on('click')`)**: Nhấp chuột bất kỳ đâu trên bản đồ sẽ di chuyển ghim mượt mà đến điểm được chọn và đồng bộ số liệu vào form.
   - **Nhập tay số liệu**: Khi người dùng gõ số vào ô vĩ độ/kinh độ, bản đồ tự động di chuyển tâm (`map.panTo`) và cập nhật vị trí ghim tương ứng.
4. **Xử lý co giãn giao diện (Map Resize Lifecycle)**:
   - Leaflet thường xuất hiện các mảng xám nếu kích thước khung chứa thay đổi khi modal mở ra.
   - Component gọi `map.invalidateSize()` sau độ trễ 150ms khi modal mở và hoàn tất animation Framer Motion, đảm bảo toàn bộ các mảnh bản đồ (tiles) được kết xuất liền mạch 100%.

---

## 2. QUY TRÌNH THAO TÁC CỦA NGƯỜI DÙNG (USER WORKFLOW)

```
[Bảng điều khiển (Dashboard)]
           │
           ▼ Click nút "Chỉnh sửa vị trí" (Phân quyền ADMIN / FARM_MANAGER)
┌─────────────────────────────────────────────────────────────┐
│                 FarmLocationModal Mở Ra                     │
│  - Hiển thị tâm điểm hiện tại của Farm                      │
│  - Tải ghim vị trí và Tile map OpenStreetMap                │
└──────────────────────────────┬──────────────────────────────┘
                               │
            ┌──────────────────┴──────────────────┐
            ▼                                     ▼
     Kéo ghim hoặc Click                 Nhập tay số liệu Vĩ/Kinh
            │                                     │
            └──────────────────┬──────────────────┘
                               │
                               ▼
┌─────────────────────────────────────────────────────────────┐
│             Kiểm Thử Tính Hợp Lệ & Khoảng Cách              │
│  - Vĩ độ: [-90, +90], Kinh độ: [-180, +180]                 │
│  - Tính khoảng cách Haversine so với vị trí cũ              │
│  - Nếu > 50km: Hiện banner cảnh báo vi khí hậu mới          │
└──────────────────────────────┬──────────────────────────────┘
                               │
            ┌──────────────────┴──────────────────┐
            ▼                                     ▼
        Nút "Hủy"                           Nút "Lưu vị trí"
(Đóng, giữ nguyên DB)             (Gửi PATCH/PUT /farms/{id}/location)
                                                  │
                                                  ▼
                                      Backend xác nhận 200 OK
                                                  │
                                                  ▼
                                    Làm mới activeFarm & Open-Meteo
```

---

## 3. CÁC NÚT ĐIỀU KHIỂN & TÍNH NĂNG BỔ TRỢ
- **"Đặt lại vị trí gốc" (Reset)**: Phục hồi lại tọa độ đã lưu ban đầu trong cơ sở dữ liệu nếu người dùng kéo ghim nhầm hoặc muốn quay lại điểm xuất phát.
- **"Hủy" (Cancel)**: Đóng modal ngay lập tức, không lưu bất kỳ thay đổi nào xuống máy chủ.
- **"Lưu vị trí" (Save)**: Bị vô hiệu hóa nếu tọa độ vượt ngưỡng hoặc không phải là số hợp lệ. Khi lưu thành công, hiển thị Toast thông báo và tự động cập nhật lại các widget thời tiết trên Dashboard.
- **Hiển thị trạng thái cấu hình**:
  - Đã có tọa độ: Huy hiệu xanh `Đã cấu hình GPS`.
  - Chưa có tọa độ: Huy hiệu vàng `Chưa cấu hình tọa độ` (hướng dẫn nông dân chọn vị trí trên bản đồ).

---

## 4. TÍCH HỢP TRÊN GIAO DIỆN DASHBOARD
1. **Thẻ vi khí hậu Open-Meteo** ([`FarmMonitoringDashboard.jsx`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/frontend/src/components/FarmMonitoringDashboard.jsx)): Bổ sung nút "Chỉnh sửa vị trí" ngay cạnh chỉ số tọa độ GPS hiện tại.
2. **Thanh chọn nông trại đầu trang** ([`Dashboard.jsx`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/frontend/src/pages/Dashboard.jsx)): Bổ sung nút thao tác nhanh "Chỉnh sửa vị trí" dành cho Quản lý trang trại và Quản trị viên.
