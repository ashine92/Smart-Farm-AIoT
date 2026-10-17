# Cẩm Nang Khoa Học Tưới Tiêu FAO-56 Cho Cây Dứa MD2

## 1. Giới thiệu và Nguyên lý FAO-56 Penman-Monteith
Phương pháp FAO-56 (Allen et al., 1998) là tiêu chuẩn quốc tế để ước tính lượng bốc thoát hơi nước tham chiếu ($ET_0$), nhu cầu nước cây trồng ($ET_c$) và tính toán cân bằng nước vùng rễ ($Dr$).

### 1.1 Bốc thoát hơi nước tham chiếu ($ET_0$)
$ET_0$ được tính theo phương trình chuẩn ASCE Standardized Penman-Monteith cho mặt cỏ tham chiếu (Short crop, chiều cao 0.12 m):
$$ET_0 = \frac{0.408 \Delta (R_n - G) + \gamma \frac{900}{T + 273} u_2 (e_s - e_a)}{\Delta + \gamma (1 + 0.34 u_2)}$$
Trong đó:
- $R_n$: Bức xạ thuần mặt đất ($MJ/m^2/ngày$)
- $G$: Thông lượng nhiệt trong đất ($MJ/m^2/ngày$, với bước thời gian ngày thì $G \approx 0$)
- $T$: Nhiệt độ không khí trung bình hàng ngày ($^\circ C$)
- $u_2$: Tốc độ gió ở độ cao 2m ($m/s$)
- $e_s - e_a$: Độ thiếu hụt áp suất hơi bão hòa ($kPa$)
- $\Delta$: Độ dốc đường cong áp suất hơi bão hòa ($kPa/^\circ C$)
- $\gamma$: Hằng số tâm lý học ($kPa/^\circ C$)

### 1.2 Nhu cầu nước cây trồng ($ET_c$) và Tiếp cận Hệ số Kép (Dual Crop Coefficient)
Nhu cầu nước cây trồng dưới điều kiện tiêu chuẩn:
$$ET_c = K_c \times ET_0 = (K_{cb} + K_e) \times ET_0$$
- $K_{cb}$: Hệ số cây trồng cơ bản (Thoát hơi nước qua khí khổng bề mặt lá)
- $K_e$: Hệ số bốc hơi từ lớp đất mặt ($0 - 10$ cm)

Khi vùng rễ bị suy giảm độ ẩm vượt quá giới hạn nước dễ tiêu ($Dr > RAW$), hệ số stress nước $K_s < 1.0$ làm giảm thoát hơi nước thực tế:
$$ET_a = (K_s K_{cb} + K_e) \times ET_0$$
$$K_s = \frac{TAW - Dr}{TAW - RAW} = \frac{TAW - Dr}{(1 - p) TAW}$$

---

## 2. Đặc điểm Nông học & Sinh lý Thoát Hơi Nước của Dứa MD2

### 2.1 Sinh lý quang hợp CAM (Crassulacean Acid Metabolism)
Dứa (*Ananas comosus*, đặc biệt là giống thương phẩm MD2) là cây trồng thực vật CAM điển hình:
1. **Khí khổng mở vào ban đêm:** Dứa hấp thụ $CO_2$ vào ban đêm khi nhiệt độ thấp và độ ẩm cao, dự trữ dưới dạng axit malic trong không bào.
2. **Khí khổng đóng vào ban ngày:** Vào ban ngày, khí khổng khép chặt để bảo toàn nước, quá trình quang hợp sử dụng $CO_2$ giải phóng từ axit malic.
3. **Hệ số $K_c$ rất thấp:** Khác với ngô, lúa hay cà chua ($K_c \approx 1.0 - 1.2$), hệ số $K_c$ của dứa theo FAO-56 chỉ ở mức **$0.30 - 0.50$**, và $K_{cb} \approx 0.15 - 0.25$. Việc áp dụng sai hệ số của các cây trồng C3/C4 sẽ dẫn đến tưới thừa nghiêm trọng, gây thối rễ (*Phytophthora*) và lãng phí nước.

### 2.2 Hệ rễ và Tầng nước hữu dụng (TAW, RAW)
- **Hệ rễ nông:** Rễ dứa chủ yếu tập trung ở tầng mặt $0 - 30$ cm ($Z_r = 0.15 - 0.30$ m, hiếm khi vượt quá 0.5 m).
- **Tổng lượng nước hữu dụng ($TAW$):**
  $$TAW = 1000 \times (\theta_{FC} - \theta_{WP}) \times Z_r$$
  Với đất thịt ($\theta_{FC} = 0.30$, $\theta_{WP} = 0.15$) và $Z_r = 0.30$ m:
  $$TAW = 1000 \times (0.30 - 0.15) \times 0.30 = 45 \text{ mm}$$
- **Ngưỡng cạn kiệt cho phép ($p$):** FAO-56 quy định $p = 0.50$ cho cây dứa.
- **Lượng nước dễ tiêu ($RAW$):**
  $$RAW = p \times TAW = 0.50 \times 45 = 22.5 \text{ mm}$$

---

## 3. Quản lý Tưới Tiêu và Ra Quyết Định

### 3.1 Quy tắc Kích hoạt Tưới
- **$Dr < RAW$:** Đất vẫn còn nước dễ tiêu, $K_s = 1.0$, cây phát triển bình thường $\rightarrow$ **CHƯA CẦN TƯỚI (NO_IRRIGATION_NEEDED)**.
- **$Dr \ge RAW$:** Lượng nước dễ tiêu đã cạn kiệt, cần bổ sung nước để đưa vùng rễ về Sức chứa ẩm đồng ruộng ($FC$) $\rightarrow$ **KHUYẾN NGHỊ TƯỚI (IRRIGATION_RECOMMENDED)**.
- **$K_s < 0.95$ và $Dr > RAW$:** Cây dứa bắt đầu chịu hạn sinh lý $\rightarrow$ **CẢNH BÁO THIẾU NƯỚC (POSSIBLE_WATER_STRESS)**, cần bổ sung ngay.
- **$Dr \le 0$:** Độ ẩm đất đạt hoặc vượt mức bão hòa $\rightarrow$ **THỪA NƯỚC (POSSIBLE_EXCESS_WATER)**, dừng tưới và tiêu nước.

### 3.2 Tích hợp Dự Báo Mưa
Nếu dự báo có mưa $\ge 8$ mm trong vòng 48 giờ tới với xác suất $\ge 60\%$, khuyến nghị **TẠM HOÃN TƯỚI** để tận dụng nước mưa tự nhiên và ngăn ngừa úng rễ.

### 3.3 Tính Toán Định Mức Tưới
- **Độ sâu tưới tịnh ($I_{net}$):** $I_{net} = \max(0, Dr)$ (mm)
- **Độ sâu tưới thô ($I_{gross}$):** $I_{gross} = \frac{I_{net}}{\text{Hiệu suất tưới } E_a}$ (với tưới nhỏ giọt $E_a \approx 0.85$)
- **Thể tích nước tưới ($V$):** $V = \frac{I_{gross}}{1000} \times \text{Diện tích } (m^3)$
- **Thời gian vận hành bơm ($t$):** $t = \frac{V}{\text{Lưu lượng bơm } Q} \times 60$ (phút)

---

## 4. An toàn Vận hành và Giới hạn Hiệu chuẩn
1. **Decision Support Only:** Kết quả tính toán từ FAO-56 chỉ mang tính chất tư vấn kỹ thuật hỗ trợ nhà nông, **tuyệt đối không tự động kích hoạt máy bơm hoặc van điện từ** mà không có sự kiểm tra của người vận hành.
2. **Trạng thái hiệu chuẩn (Provenance):** Các thông số dứa MD2 hiện tại là `LITERATURE_REFERENCE` (FAO-56 Tables 12, 17, 22). Cần tiến hành hiệu chuẩn tại vườn với dữ liệu đo đạc thực địa trước khi áp dụng sản xuất diện rộng.
