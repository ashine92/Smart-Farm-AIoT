---
name: vietgap-traceability
description: >
  Quản lý hồ sơ nhật ký canh tác điện tử, kiểm định mức độ tuân thủ theo tiêu chuẩn Quốc gia TCVN 11892-1:2026 (Phụ lục C: Bảng C.1, C.2, C.3, C.4) và khởi tạo mã QR truy xuất nguồn gốc cho các lô dứa MD2 xuất khẩu.
version: "1.0.0"
tools_required:
  - "vietgap.get_form"
  - "vietgap.create_draft"
  - "vietgap.confirm_record"
  - "vietgap.check_completeness"
  - "qr.generate"
tags:
  - "vietgap"
  - "traceability"
  - "tcvn-11892"
  - "qr-code"
  - "farm-journal"
metadata:
  domain: "compliance-traceability"
  canonical_id: "S07"
  standard: "TCVN 11892-1:2026"
---

# Kỹ Năng Truy Xuất Nguồn Gốc & Nhật Ký Canh Tác VietGAP (S07: VietGAP Traceability)

## 1. Mục Tiêu & Phạm Vi Áp Dụng
Kỹ năng này chuẩn hóa toàn bộ quy trình ghi chép, kiểm định hồ sơ nhật ký sản xuất nông nghiệp tốt (VietGAP) theo **TCVN 11892-1:2026 (Phụ lục C)** và phát hành mã QR truy xuất nguồn gốc cho từng lô dứa MD2.

### Hệ thống 4 biểu mẫu chuẩn Phụ lục C (TCVN 11892-1:2026):
- **Bảng C.1:** Kết quả đánh giá đất và nguồn nước tưới (chỉ tiêu hóa lý, vi sinh, kim loại nặng).
- **Bảng C.2:** Quản lý mua và tự sản xuất giống, phân bón, thuốc bảo vệ thực vật (BVTV), vật tư đầu vào.
- **Bảng C.3:** Nhật ký canh tác thực địa theo lô/thửa (bón phân, phun thuốc BVTV kèm thời gian cách ly PHI, thu hoạch và tiêu thụ sản phẩm).
- **Bảng C.4:** Quản lý sản phẩm không phù hợp, cảnh báo an toàn thực phẩm và thu hồi lô hàng.

---

## 2. Quy Trình Thực Thi 4 Bước Chuẩn Hóa (4-Step Workflow)

### Bước 1: Tra cứu biểu mẫu & Kiểm định mức độ đầy đủ hồ sơ (`vietgap.get_form`, `vietgap.check_completeness`)
1. Khi người dùng yêu cầu xem nhật ký hoặc kiểm tra tuân thủ VietGAP của lô dứa:
   - Gọi `vietgap.get_form(form_code, plot_reference, start_date, end_date)` để trích xuất bảng dữ liệu C1, C2, C3 hoặc C4 theo đúng cấu trúc TCVN 11892-1:2026.
   - Gọi `vietgap.check_completeness(farm_id)` để rà soát điểm tuân thủ tổng thể và liệt kê các trường thông tin bắt buộc còn thiếu trên toàn trang trại.

### Bước 2: Trích xuất thông tin & Khởi tạo bản ghi nháp (`vietgap.create_draft`)
1. Khi nông dân hoặc quản lý yêu cầu ghi nhật ký canh tác bằng ngôn ngữ tự nhiên (ví dụ: *"Ghi nhật ký lô B2 hôm nay bón 150kg Kali Sunfat"*):
   - Phân tích và ánh xạ sang mã biểu mẫu tương ứng (`C1`, `C2`, `C3`, hoặc `C4`).
   - Gọi `vietgap.create_draft(form_code, data, farm_id)` để kiểm tra các trường bắt buộc theo TCVN 11892-1:2026 (`missing_fields`) và sinh mã xác nhận `confirmation_token`.
2. Nếu `status == "MISSING_FIELDS"`, thông báo rõ các trường còn thiếu để người dùng bổ sung, tuyệt đối không tự bịa số liệu.

### Bước 3: Phê duyệt Human-in-the-Loop & Lưu trữ chính thức (`vietgap.confirm_record`)
1. Trình bày bản xem trước (`preview`) và mã `confirmation_token` để người dùng kiểm tra chéo.
2. Chỉ khi người dùng xác nhận đồng ý, gọi `vietgap.confirm_record(form_code, draft_data, confirmation_token, farm_id)` để ghi bản ghi chính thức vào cơ sở dữ liệu với đầy đủ dấu vết kiểm toán (audit provenance).

### Bước 4: Đóng gói thông tin lô canh tác & Xuất mã QR truy xuất (`qr.generate`)
1. Khi người dùng yêu cầu tạo mã QR truy xuất nguồn gốc cho lô dứa hoặc bản ghi nhật ký VietGAP:
   - Tổng hợp chuỗi định danh truy xuất nguồn gốc chuẩn (bao gồm: Mã nông trại, Mã lô dứa `plot_reference`, Giống `Dứa MD2`, Tiêu chuẩn `VietGAP TCVN 11892-1:2026`, Ngày thu hoạch/kiểm định, Thời gian cách ly PHI đã tuân thủ).
   - Gọi `qr.generate(data)` để kết xuất hình ảnh mã QR (Base64 PNG) hiển thị trực tiếp trên giao diện phục vụ in ấn tem nhãn nông sản.
