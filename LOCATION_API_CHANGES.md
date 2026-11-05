# TÀI LIỆU THAY ĐỔI API VỊ TRÍ & MCP TOOLS (LOCATION API CHANGES)

## 1. DANH SÁCH ENDPOINTS BACKEND

### 1.1. Truy vấn vị trí nông trại
- **Phương thức & Đường dẫn**: `GET /api/v1/farms/{farm_id}/location`
- **Quyền yêu cầu**: `farm.view` (kèm xác thực người dùng thuộc nông trại).
- **Phản hồi thành công (200 OK)**:
```json
{
  "success": true,
  "data": {
    "farm_id": "87567b2e-33ab-4f96-b15d-a78c5f24b827",
    "name": "Nông trại Dứa MD2 Tân Lập",
    "latitude": 10.8231,
    "longitude": 106.6297,
    "location": "Tân Lập, Mộc Hóa, Long An",
    "is_configured": true,
    "updated_at": "2026-11-05T18:05:00Z"
  },
  "message": null
}
```

---

### 1.2. Cập nhật vị trí nông trại
- **Phương thức & Đường dẫn**:
  - `PUT /api/v1/farms/{farm_id}/location`
  - `PATCH /api/v1/farms/{farm_id}/location` (Hỗ trợ cả PUT và PATCH)
- **Quyền yêu cầu**: `farm.manage` (Admin hoặc Farm Manager được phân công quản lý nông trại đó).
- **Cấu trúc dữ liệu gửi lên (Request Body)**:
```json
{
  "latitude": 10.824512,
  "longitude": 106.631245,
  "location_name": "Khu A - Tân Lập, Mộc Hóa, Long An",
  "entity_type": "farm",
  "entity_id": "87567b2e-33ab-4f96-b15d-a78c5f24b827"
}
```
- **Ràng buộc kiểm thực (Validation Rules)**:
  - `latitude`: Số thực bắt buộc, nằm trong khoảng $[-90.0, +90.0]$. Từ chối `NaN` và `Infinity` (Mã lỗi `422 Unprocessable Entity`).
  - `longitude`: Số thực bắt buộc, nằm trong khoảng $[-180.0, +180.0]$. Từ chối `NaN` và `Infinity` (Mã lỗi `422 Unprocessable Entity`).
  - `entity_type`: Phải là `"farm"` (nếu gửi thực thể khác sẽ nhận lỗi `400 Bad Request`).
  - `entity_id`: Nếu cung cấp, phải trùng khớp với `farm_id` trên URL.
  - Phân quyền: Nếu tài khoản không được phân công quản lý `farm_id` $\rightarrow$ Trả về `403 Forbidden`.
- **Tác vụ nội bộ được kích hoạt khi lưu**:
  1. Cập nhật `Farm.latitude`, `Farm.longitude`, `Farm.location` trong PostgreSQL.
  2. Xóa sạch các bản ghi cache thời tiết cũ trong bảng `weather_cache` (`weather_service.invalidate_cache`).
  3. Ghi vết kiểm toán (Audit Trail) ra logger `audit.farm.location` và lưu một bản ghi lịch sử `FarmLog` (`activity_type="maintenance"`).

---

## 2. CÔNG CỤ NỘI BỘ MỚI (INTERNAL MCP TOOLS)

### 2.1. `farm_location_get` (Bí danh: `farm.get_location`)
- **Mô tả**: Lấy tọa độ GPS (vĩ độ, kinh độ) và trạng thái cấu hình vị trí của trang trại.
- **Quyền yêu cầu**: `farm.view`.
- **Mức độ rủi ro**: `L0` (Chỉ đọc, an toàn).
- **Tham số**:
  - `farm_id` (string, optional - tự động lấy từ phiên làm việc nếu bỏ trống).
- **Đầu ra**: JSON chứa `farm_id`, `name`, `latitude`, `longitude`, `location`, `is_configured`.

---

### 2.2. `farm_location_update` (Bí danh: `farm.update_location`)
- **Mô tả**: Cập nhật tọa độ GPS cho trang trại và làm mới bộ nhớ đệm thời tiết Open-Meteo.
- **Quyền yêu cầu**: `farm.manage`.
- **Đặc tính an toàn (Safety Flags)**:
  - `side_effect = True`
  - `requires_confirmation = True` (Bắt buộc Human-in-the-Loop)
  - `risk_level = RiskLevel.L2`
- **Tham số bắt buộc**:
  - `latitude` (number): Vĩ độ trong khoảng $[-90.0, +90.0]$.
  - `longitude` (number): Kinh độ trong khoảng $[-180.0, +180.0]$.
  - `farm_id` (string, optional): ID trang trại cần cập nhật.
  - `location_name` (string, optional): Tên địa chỉ mới.
  - `reason` (string, optional): Lý do thay đổi tọa độ.
- **Cơ chế hoạt động**:
  - Khi Agent gọi công cụ này lần đầu, hệ thống chặn lại và trả về thông báo `status: "pending_confirmation"`, tạo mã `action_id`.
  - Người dùng bấm nút xác nhận trên giao diện Trợ lý AI $\rightarrow$ Hệ thống kiểm tra chữ ký SHA-256 tham số và thực thi lệnh cập nhật an toàn.
