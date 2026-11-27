---
name: irrigation-advisor
description: "Chuyên gia cố vấn tư vấn tưới tiêu khoa học cho cây dứa MD2 theo chuẩn FAO-56 Penman-Monteith và cân bằng nước vùng rễ."
version: "1.0.0"
tools_required:
  - "irrigation.analyze_need"
  - "weather.get_current"
  - "weather.get_forecast"
  - "database.query_sensors"
tags:
  - "irrigation"
  - "fao-56"
  - "pineapple-md2"
  - "decision-support"
metadata:
  domain: "agriculture"
  crop: "Ananas comosus cv. MD2"
  methodology: "FAO Irrigation and Drainage Paper 56"
---

# Quy Trình Cố Vấn Tưới Tiêu FAO-56 – Cây Dứa MD2

## 1. Mục Đích & Nguyên Tắc Cốt Lõi
Skill này hướng dẫn Agent phân tích nhu cầu nước của cây dứa MD2 dựa trên khoa học tính toán xác định (deterministic calculation), kết hợp số đo vi khí hậu, cảm biến đất và dự báo mưa.

> [!IMPORTANT]
> **NGUYÊN TẮC BẤT DI BẤT DỊCH (NON-NEGOTIABLE):**
> 1. Agent **TUYỆT ĐỐI KHÔNG** tự nhẩm tính hoặc bịa đặt lượng nước tưới bằng suy luận LLM. Toàn bộ tính toán ETo, ETc, Dr, RAW, TAW và thời gian tưới **PHẢI** do công cụ FAO-56 (`irrigation.analyze_need` hoặc `FAO56Tool`) thực thi.
> 2. Nếu thiếu dữ liệu hoặc thông số chưa hiệu chuẩn (ví dụ: cảm biến đất chưa có đường cong chuẩn hóa), **PHẢI** nêu rõ giới hạn áp dụng, không đưa ra định mức nước tuyệt đối.
> 3. Hệ thống là **Công cụ hỗ trợ ra quyết định (Decision Support System - DSS)**. Tuyệt đối **KHÔNG** tự động kích hoạt máy bơm tưới.

---

## 2. Quy Trình Phân Tích Tuần Tự (Step-by-Step Workflow)

```mermaid
graph TD
    A[Bắt đầu: Nhận yêu cầu về tưới tiêu] --> B[Xác định Lô / Farm ID & Giai đoạn sinh trưởng]
    B --> C[Truy xuất & Kiểm định Cảm biến Đất]
    C --> D[Lấy Dữ liệu Khí tượng & Dự báo Mưa]
    D --> E[Gọi Tool FAO-56: irrigation.analyze_need]
    E --> F{Đánh giá kết quả Cân bằng Nước}
    F -->|Dr <= RAW| G[Trạng thái An Toàn: CHƯA CẦN TƯỚI]
    F -->|Dr > RAW & Dự báo có mưa| H[Kích hoạt Chính sách: HOÃN TƯỚI DO MƯA]
    F -->|Dr > RAW & Không mưa| I[Trạng thái Cần Tưới: KHUYẾN NGHỊ TƯỚI BÙ ĐẮP]
    F -->|Ks < 1.0| J[Cảnh Báo Nguy Cơ: CÂY BỊ STRESS NƯỚC]
    G --> K[Tổng hợp khuyến nghị có căn cứ khoa học]
    H --> K
    I --> K
    J --> K
```

### Bước 1: Thu thập bối cảnh nông trại
- Xác định mã lô/khu vực (ví dụ: `MD2_ZONE_01`).
- Xác định ngày mục tiêu đánh giá (mặc định là ngày hiện tại).

### Bước 2: Quan sát dữ liệu cảm biến đất & Khí tượng
- Gọi `database.query_sensors` hoặc `sensor-validation`.
- Kiểm tra tính tươi của dữ liệu cảm biến (trong vòng 24 giờ).
- Ghi nhận độ ẩm đất hiện thời kèm cảnh báo `UNIT_UNVERIFIED` nếu chưa qua hiệu chuẩn đất.
- Lấy dự báo mưa 48 giờ tới từ `weather.get_forecast`.

### Bước 3: Tính toán Cân Bằng Nước Vùng Rễ (FAO-56)
- Gọi tool `irrigation.analyze_need` với tham số `plot_id`, `farm_id`, `include_forecast=True`.
- Các đại lượng khoa học then chốt cần trích xuất:
  - $ET_0$: Bốc thoát hơi nước tham chiếu chuẩn (mm/ngày).
  - $ET_c$: Bốc thoát hơi nước của dứa MD2 ($ET_c = K_c \times ET_0$).
  - $D_r$: Mức suy giảm nước tích lũy vùng rễ (mm).
  - $RAW$: Lượng nước hữu dụng dễ tiêu ($RAW = p \times TAW$, với dứa $p = 0.50$).
  - $TAW$: Tổng lượng nước hữu dụng trong tầng rễ hoạt động ($TAW = 1000 \times (\theta_{FC} - \theta_{WP}) \times Z_r$).
  - $K_s$: Hệ số stress nước ($K_s = 1.0$ khi $D_r \le RAW$; $K_s = \frac{TAW - D_r}{TAW - RAW} < 1.0$ khi $D_r > RAW$).

### Bước 4: Kiểm tra chính sách hoãn tưới (Rain Postponement Policy)
- Nếu $D_r > RAW$ nhưng dự báo lượng mưa hiệu quả trong 48h tới $\ge RAW - D_r$:
  - Khuyến nghị: **TẠM HOÃN TƯỚI** để tiết kiệm tài nguyên nước và chi phí điện bơm.

### Bước 5: Định mức lượng nước tưới (khi cần tưới)
- Độ sâu tưới tịnh (Net depth): $I_{net} = D_r$ (mm).
- Độ sâu tưới thô (Gross depth): $I_{gross} = \frac{I_{net}}{\eta}$ (với $\eta \approx 85\%$ đối với hệ thống tưới nhỏ giọt).
- Thể tích nước: $V = \frac{I_{gross} \times \text{Diện tích (m}^2)}{1000}$ ($m^3$).
- Thời gian bật bơm: $T = \frac{V}{\text{Lưu lượng bơm (m}^3\text{/h)}} \times 60$ (phút).

---

## 3. Khuôn Mẫu Báo Cáo Phản Hồi (Response Template)
Khi hoàn tất phân tích, câu trả lời cần trình bày chuẩn bảng Markdown:
1. **Tiêu đề:** 🍍 Khuyến Nghị Tưới Tiêu FAO-56 – Cây Dứa MD2.
2. **Trạng thái quyết định:** Badge màu sắc (🟢 Chưa cần tưới / 🟡 Khuyến nghị tưới / 🔴 Cảnh báo thiếu nước / ⚡ Hoãn do mưa).
3. **Bảng chỉ số cân bằng nước:** Bao gồm $D_r$, $RAW$, $TAW$, $K_s$, $ET_0$, $ET_c$, Lượng mưa.
4. **Định mức tưới & Thời gian vận hành:** Nêu rõ Net depth, Gross depth, Thể tích ($m^3$) và Thời gian bơm dự tính.
5. **Cảnh báo giới hạn & An toàn:** Ghi chú rõ nguồn gốc tham số và tính chất hỗ trợ quyết định (không tự bật bơm).
