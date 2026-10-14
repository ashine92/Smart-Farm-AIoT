# CƠ SỞ KHOA HỌC FAO-56 PENMAN–MONTEITH VÀ MÔ HÌNH HỖ TRỢ RA QUYẾT ĐỊNH TƯỚI DỨA MD2
**Tác giả:** Đội ngũ Kỹ sư AIoT & Chuyên gia Thủy văn Nông nghiệp  
**Tài liệu tham chiếu:** FAO Irrigation and Drainage Paper No. 56 (Allen, Pereira, Raes, Smith, 1998)  
**Mục tiêu:** Cung cấp nền tảng toán học - nông học chuẩn xác, đánh giá giới hạn, khoảng trống dữ liệu và cơ chế vận hành an toàn.  

---

## 1. Phương trình Bốc thoát hơi nước Tham chiếu FAO-56 Penman–Monteith

Phương trình FAO-56 Penman–Monteith là tiêu chuẩn vàng quốc tế để ước tính bốc thoát hơi nước của bề mặt cỏ tham chiếu giả định (chiều cao cỏ 0.12 m, điện trở tán lá $r_s = 70\text{ s/m}$, suất phản chiếu albedo $\alpha = 0.23$):

$$ET_0 = \frac{0.408 \Delta (R_n - G) + \gamma \frac{900}{T_{mean} + 273} u_2 (e_s - e_a)}{\Delta + \gamma (1 + 0.34 u_2)}$$

Trong đó:
- $ET_0$: Bốc thoát hơi nước tham chiếu ($\text{mm/day}$).
- $R_n$: Bức xạ thuần bề mặt ($\text{MJ/m}^2/\text{day}$).
- $G$: Thông lượng nhiệt truyền vào đất ($\text{MJ/m}^2/\text{day}$, tính cho chu kỳ ngày $G \approx 0$).
- $T_{mean}$: Nhiệt độ không khí trung bình ngày ($^\circ\text{C}$).
- $u_2$: Tốc độ gió tại độ cao 2 m ($\text{m/s}$).
- $e_s$: Áp suất hơi bão hòa ($\text{kPa}$).
- $e_a$: Áp suất hơi thực tế ($\text{kPa}$).
- $e_s - e_a$: Độ hụt áp suất hơi bão hòa (Vapour Pressure Deficit - VPD, $\text{kPa}$).
- $\Delta$: Độ dốc của đường cong áp suất hơi bão hòa theo nhiệt độ ($\text{kPa/}^\circ\text{C}$).
- $\gamma$: Hằng số phong vũ biểu (Psychrometric constant, $\text{kPa/}^\circ\text{C}$).

---

## 2. Hệ số Cây trồng ($K_c$) và Đặc thù "Đường cong Ngược" của Dứa MD2

### 2.1. Phương pháp Đơn hệ số ($ET_c = K_c \times ET_0$):
Theo FAO-56 Chương 6, bốc thoát hơi nước thực tế của cây trồng ($ET_c$) được tính bằng cách nhân $ET_0$ với hệ số cây trồng $K_c$.

### 2.2. Nghịch lý Sinh lý CAM và Đường cong $K_c$ Ngược:
Đối với các cây trồng thông thường (C3/C4 như ngô, lúa, đậu tương, cây ăn trái có múi), đường cong $K_c$ có dạng hình chuông: thấp ở giai đoạn đầu ($K_{c\_ini} \approx 0.3 - 0.5$), đạt đỉnh cao nhất ở giai đoạn phát triển rực rỡ/nở hoa ($K_{c\_mid} \approx 1.05 - 1.25$), và giảm dần khi thu hoạch ($K_{c\_end} \approx 0.6 - 0.8$).

**Tuy nhiên, Dứa MD2 (Cây CAM) có đặc tính hoàn toàn ngược lại:**
- Khi cây còn nhỏ (Initial Stage), mặt đất còn hở nhiều, đất bốc hơi tự do khi có mưa hoặc tưới: $K_{c\_ini} \approx 0.50$.
- Khi tán dứa khép kín (Mid-season Stage), lá dứa che phủ toàn bộ mặt luống, cộng với cơ chế đóng khí khổng hoàn toàn vào ban ngày của sinh lý CAM, lượng nước bốc hơi qua khí khổng giảm xuống mức cực tiểu:
$$K_{c\_mid} \approx 0.30 - 0.35$$
- Đây là hiện tượng **đường cong $K_c$ dốc xuống** đặc thù của dứa mà rất nhiều kỹ sư thủy lợi nhầm lẫn khi áp dụng máy móc các công thức cây ăn trái thông thường.

### Bảng Hệ số $K_c$ Dứa theo FAO-56 và Tác động của Màng Phủ:
| Giai đoạn sinh trưởng | Thời gian (tháng) | $K_c$ FAO-56 (Đất trống) | $K_c$ Khi có Màng Phủ Nilon | Phân loại Độ tin cậy |
| :--- | :---: | :---: | :---: | :---: |
| **Giai đoạn đầu (Initial)** | 1 - 3 | 0.50 | **0.35 - 0.40** | `ASSUMPTION` (Giả định) |
| **Phát triển sinh dưỡng (Development)** | 4 - 9 | 0.40 | **0.30 - 0.35** | `ASSUMPTION` (Giả định) |
| **Giữa mùa (Mid-season: Ép hoa - Trái non)** | 10 - 15 | 0.30 | **0.25 - 0.30** | `ASSUMPTION` (Giả định) |
| **Cuối mùa (Late season: Chín quả)** | 16 - 18 | 0.30 | **0.20 - 0.25** | `ASSUMPTION` (Giả định) |

> **CẢNH BÁO KHOA HỌC:** Các giá trị $K_c$ trên được trích xuất từ FAO-56 Bảng 12 (nghiên cứu tổng quát trên giống dứa Smooth Cayenne ở vùng khí hậu bán khô hạn). **Chưa có công trình nghiên cứu lysimeter nào hiệu chuẩn chính xác $K_c$ cho giống dứa MD2 trên nền đất phù sa/đất phèn Đồng bằng Sông Cửu Long (ĐBSCL) hoặc đất đỏ bazan Lâm Đồng.** Do đó, mọi tính toán hiện tại phải được phân loại là `ASSUMPTION` (Giả định học thuật).

---

## 3. Cân bằng Nước Vùng Rễ (Root-Zone Soil Water Balance)

### 3.1. Các Thông số Nước Thổ nhưỡng Cốt lõi:
1. **Tổng lượng nước khả dụng (Total Available Water - $TAW$):**
   $$TAW = 1000 \times (\theta_{FC} - \theta_{WP}) \times Z_r$$
   - $\theta_{FC}$: Độ ẩm đất tại điểm dung tích đồng ruộng ($\text{m}^3/\text{m}^3$ hoặc $\%$ thể tích).
   - $\theta_{WP}$: Độ ẩm đất tại điểm héo vĩnh viễn ($\text{m}^3/\text{m}^3$ hoặc $\%$ thể tích).
   - $Z_r$: Độ sâu tầng rễ hữu hiệu ($\text{m}$). Với dứa MD2, $Z_r = 0.4 - 0.5\text{ m}$.
2. **Lượng nước hữu dụng dễ tiêu (Readily Available Water - $RAW$):**
   $$RAW = p \times TAW$$
   - $p$: Hệ số suy kiệt nước mà không gây stress hạn cho cây ($0 < p < 1$). Với dứa MD2, do rễ cạn nhưng lá mọng nước chứa mô trữ nước đặc thù, $p$ thường chọn trong khoảng **$0.40 - 0.50$**.

### 3.2. Phương trình Cập nhật Độ Suy kiệt Nước Vùng Rễ Hàng Ngày:
Theo FAO-56 Công thức 85:
$$D_{r,i} = D_{r,i-1} - (P_i - RO_i) - I_i - CR_i + ET_{c,i} + DP_i$$

Trong đó:
- $D_{r,i}$: Độ suy kiệt tích lũy tại cuối ngày $i$ ($\text{mm}$).
- $D_{r,i-1}$: Độ suy kiệt ngày hôm trước ($\text{mm}$).
- $P_i$: Lượng mưa ngày $i$ ($\text{mm}$).
- $RO_i$: Lượng dòng chảy mặt tràn qua luống ($\text{mm}$).
- $I_i$: Lượng nước tưới đưa vào tầng rễ ($\text{mm}$).
- $CR_i$: Lượng nước mao dẫn dâng từ mực nước ngầm ($\text{mm}$, bỏ qua nếu mực nước ngầm $> 1.0\text{ m}$).
- $ET_{c,i}$: Bốc thoát hơi nước của dứa ngày $i$ ($\text{mm}$).
- $DP_i$: Lượng nước thấm sâu vượt quá dung tích đồng ruộng ($\text{mm}$).

### 3.3. Quy tắc Kích hoạt Tưới (Irrigation Decision Trigger):
- **Trạng thái AN TOÀN ($D_r < RAW$):** Đất còn đủ ẩm dễ tiêu, **KHÔNG CẦN TƯỚI**.
- **Trạng thái DỰ PHÒNG ($D_r + ET_{c,next} - P_{forecast} \ge RAW$):** Dự báo ngày mai lượng nước suy kiệt sẽ vượt ngưỡng stress và không có mưa, **KHUYẾN NGHỊ TƯỚI SỚM**.
- **Trạng thái CẦN TƯỚI ($D_r \ge RAW$):** Cây bắt đầu chịu ảnh hưởng của stress thiếu nước, **KHUYẾN NGHỊ TƯỚI BỔ SUNG** lượng nước $I = D_r$ (đưa đất về lại dung tích đồng ruộng).
- **Trạng thái NGUY HIỂM — NGẬP ÚNG ($D_r \le 0$):** Độ ẩm đất vượt quá $\theta_{FC}$, các mao quản khí bị bịt kín bởi nước. **LẬP TỨC CẢNH BÁO NGUY CƠ NẤM PHYTOPHTHORA VÀ CẤM TƯỚI**.

---

## 4. Phân loại Minh bạch Giữa Cơ sở Khoa học và Khoảng trống Dữ liệu (Data Gaps)

Để đảm bảo tính trung thực tuyệt đối trong kỹ thuật AIoT, toàn bộ các biến số được hệ thống phân loại nghiêm ngặt:

```
[Mô hình Toán FAO-56] ───► VALIDATED (Công thức chuẩn mực quốc tế, đã kiểm thử 15/15 tests)
[Dữ liệu Thời tiết]   ───► ESTIMATED (Đo đạc từ trạm hoặc Open-Meteo API)
[Hệ số Kc Dứa MD2]    ───► ASSUMPTION (Trích từ bảng FAO chung, CHƯA hiệu chuẩn thực địa)
[Đặc tính Đất Farm]   ───► DATA GAP (Chưa có kết quả phân tích mẫu đất pF phòng thí nghiệm)
[Phản hồi Năng suất]  ───► DATA GAP (Chưa có dữ liệu cảm biến đo sinh khối trái theo thời gian)
```

---

## 5. Nguyên tắc An toàn Tuyệt đối: Tại sao Không Triển khai Điều khiển Bơm Tự động Khép kín?

Hệ thống **KHÔNG BAO GIỜ** được phép kích hoạt rơ-le máy bơm tự động chỉ dựa trên suy luận của AI hoặc công thức toán. Bắt buộc phải duy trì mô hình **Human-in-the-Loop (Con người kiểm duyệt)** vì các lý do an toàn sống còn sau:

1. **Rủi ro Dịch bệnh Tuyệt chủng (Phytophthora Outbreak):**
   - Dứa MD2 chịu hạn cực giỏi (nhờ CAM) nhưng chịu úng cực kém.
   - Một lỗi tính toán (ví dụ cảm biến độ ẩm đất bị hỏng báo giả hạn) khiến máy bơm tự động tưới đẫm trong 2-3 ngày mưa ẩm sẽ làm nấm *Phytophthora* phát tán, gây thối nõn và tiêu hủy 100% diện tích canh tác mà không thể cứu vãn.
2. **Sai số Cảm biến Thổ nhưỡng (Sensor Drift & Cavitation):**
   - Cảm biến độ ẩm đất điện dung (Capacitive Soil Moisture Sensor) dễ bị hở tiếp xúc với đất khi đất khô co ngót, hoặc bị sai lệch do nồng độ muối phân bón (EC).
3. **Sự cố Cơ điện Thủy lực:**
   - Nguy cơ vỡ ống tưới nhỏ giọt, kẹt van từ, tụt áp máy bơm đòi hỏi công nhân thủy nông phải kiểm tra thực địa trước khi mở van chính.
4. **Trách nhiệm Pháp lý và Quyết định Cuối cùng:**
   - AI Agent chỉ đóng vai trò **Cố vấn Nông học (Agronomic Advisor / Decision Support System)**. Trách nhiệm ra quyết định thuộc về Chủ trang trại / Kỹ sư nông học phụ trách qua thao tác nhấn nút "Phê duyệt (Approve)" trên Web Dashboard hoặc Telegram Bot.
