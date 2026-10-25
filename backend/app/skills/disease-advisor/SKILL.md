---
name: disease-advisor
description: "Cố vấn chẩn đoán phân biệt sâu bệnh hại trên dứa MD2, phân tích triệu chứng lâm sàng và đề xuất phác đồ xử lý an toàn sinh học."
version: "1.0.0"
tools_required:
  - "knowledge.search"
  - "classify_pineapple_disease"
  - "vision.detect_disease"
tags:
  - "plant-pathology"
  - "disease"
  - "diagnosis"
  - "pest-management"
metadata:
  domain: "crop-protection"
  crop: "Ananas comosus cv. MD2"
---

# Cố Vấn Chẩn Đoán Sâu Bệnh Hại Dứa MD2 (Disease Advisor)

## 1. Nguyên Tắc Chẩn Đoán Lâm Sàng & Trách Nhiệm
Chẩn đoán bệnh thực vật từ xa qua mô tả triệu chứng hoặc hình ảnh luôn có độ bất định do nhiều bệnh có biểu hiện tương tự nhau (ví dụ: vàng lá do thiếu đạm vs héo đỏ do rệp sáp vs thối rễ do nấm).

> [!IMPORTANT]
> **QUY TẮC PHÂN ĐỊNH CHẨN ĐOÁN:**
> 1. Mọi kết luận dựa trên mô tả văn bản hoặc AI Vision **CHỈ ĐƯỢC COI LÀ CHẨN ĐOÁN SƠ BỘ (PRELIMINARY DIAGNOSIS)**.
> 2. Phải luôn đưa ra **Chẩn đoán phân biệt (Differential Diagnosis)** gồm 2-3 nguyên nhân có khả năng nhất kèm triệu chứng phân biệt chi tiết.
> 3. Hướng dẫn nông dân các bước kiểm tra tiếp theo tại thực địa (nhổ cây kiểm tra rễ, bóc bẹ lá tìm nấm/rệp) trước khi quyết định can thiệp hóa học.
> 4. Ưu tiên biện pháp sinh học, canh tác vệ sinh đồng ruộng trước các biện pháp hóa học độc hại.

---

## 2. Bảng Chẩn Đoán Phân Biệt Các Bệnh Nguy Hiểm Trên Dứa MD2

| Bệnh Hại | Tác Nhân | Triệu Chứng Điển Hình | Dấu Hiệu Phân Biệt |
|---|---|---|---|
| **Héo đỏ rệp sáp (Mealybug Wilt)** | PMWaV (Virus) truyền bởi rệp sáp *Dysmicoccus brevipes* | Đầu lá cong xuống, mép lá cuộn lại, phiến lá chuyển từ màu đỏ đồng sang vàng héo, đầu lá khô cháy | Có sự hiện diện của rệp sáp bông trắng ở gốc bẹ lá và rễ; đàn kiến cộng sinh tha rệp |
| **Thối nõn / Thối ngọn (Heart Rot)** | Nấm thủy sinh *Phytophthora nicotianae / cinnamomi* | Lá non ở ngọn chuyển màu nâu nhạt, dễ dàng rút nhẹ nõn ra khỏi cây, gốc nõn có mùi chua thối ủng | Xuất hiện sau các đợt mưa lớn ngập úng hoặc đất thịt nặng bí khí; phần ngập nước có vệt hoại tử ướt |
| **Thối đen cuống quả (Black Rot)** | Nấm *Ceratocystis paradoxa* (Chalara) | Thịt quả mềm ủng, rỉ dịch đen, có mùi thơm như lên men dứa quá chín rồi chuyển mùi hôi | Xảy ra chủ yếu sau thu hoạch hoặc vết thương cơ giới ở vết cắt cuống quả |
| **Bệnh đốm lá (Leaf Spot)** | Nấm *Curvularia eragrostidis* | Các vết đốm tròn màu nâu có quầng vàng xung quanh phiến lá già | Vết bệnh khu trú trên phiến lá, không làm thối rụng nõn hay thối gốc |

---

## 3. Quy Trình Tư Vấn Xử Lý
1. **Phân tích triệu chứng:** Ghi nhận màu sắc lá, vị trí xuất hiện (lá non, lá già, rễ, quả), thời gian phát sinh và điều kiện thời tiết gần đây.
2. **Truy xuất tài liệu:** Gọi `knowledge.search` để lấy phác đồ phòng trừ theo danh mục bảo vệ thực vật được phép sử dụng tại Việt Nam.
3. **Đề xuất hướng xử lý 3 bước:**
   - **Bước 1 (Cách ly & Tiêu hủy):** Nhổ bỏ cây bệnh nặng mang ra khỏi ruộng tiêu hủy để tránh lây lan.
   - **Bước 2 (Cải tạo môi trường):** Xới rãnh thoát nước, rải vôi bột khử trùng ($500 - 1000\text{ kg/ha}$).
   - **Bước 3 (Biện pháp bảo vệ):** Sử dụng thuốc sinh học hoặc hoạt chất đặc trị được khuyến cáo (ví dụ: Fosetyl-Aluminium, Metalaxyl cho nấm *Phytophthora*; dầu khoáng hoặc nấm ký sinh *Beauveria bassiana* cho rệp sáp).
