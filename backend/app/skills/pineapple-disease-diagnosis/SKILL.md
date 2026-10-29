---
name: pineapple-disease-diagnosis
description: >
  Chẩn đoán sâu bệnh hại dứa MD2 (héo đỏ do rệp sáp PMWaV, thối nõn Phytophthora, thối đen trái Thielaviopsis) qua mô hình AI Vision (Edge Impulse) và đối chiếu phác đồ điều trị, thuốc BVTV, thời gian cách ly (PHI) từ Cơ sở tri thức.
version: "1.0.0"
tools_required:
  - "classify_pineapple_disease"
  - "vision.detect_disease"
  - "kb.search"
  - "knowledge.search"
  - "table.query"
tags:
  - "disease-diagnosis"
  - "edge-impulse"
  - "computer-vision"
  - "pest-management"
metadata:
  domain: "crop-protection"
  canonical_id: "S04"
---

# Kỹ Năng Chẩn Đoán Sâu Bệnh Hại Cây Dứa (S04: Pineapple Disease Diagnosis)

## 1. Quy Trình Chẩn Đoán & Đối Chiếu Bệnh
1. **Kiểm tra và Suy luận Ảnh:**
   - Nhận diện ảnh chụp từ nông dân hoặc camera giám sát.
   - Kích hoạt `classify_pineapple_disease` (hoặc alias `vision.detect_disease`) để chạy mô hình Edge Impulse.
   - Trích xuất: Tên bệnh dự đoán, độ tin cậy (Confidence Score), phiên bản mô hình.
2. **Đối chiếu Bằng Chứng Tri Thức:**
   - Gọi `kb.search` để tra cứu triệu chứng lâm sàng và các bệnh có biểu hiện tương tự (Differential Diagnosis).
   - Tra cứu liều lượng thuốc BVTV và thời gian cách ly (PHI) được phép sử dụng theo danh mục VietGAP thông qua `table.query`.
3. **Ràng buộc an toàn:**
   - Độ tin cậy của mô hình AI không phải là kết luận y khoa/nông học tuyệt đối.
   - Cảnh báo người dùng kiểm tra thực địa trước khi phun thuốc diện rộng.
