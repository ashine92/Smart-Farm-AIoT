# 08. Cơ sở Toán học Mô hình Cân bằng Nước & Tưới tiêu FAO-56 cho Cây Dứa MD2 (Thực vật CAM)

Tài liệu này trình bày đầy đủ hệ thống công thức toán học và thuật toán được triển khai trong mô-đun **`backend/app/services/fao56_service.py`** (kết hợp thư viện khoa học **`pyfao56==1.4.3`**) dựa trên tiêu chuẩn quốc tế **FAO Irrigation and Drainage Paper No. 56 (Allen et al., 1998)**, được hiệu chỉnh chuyên biệt cho cơ chế quang hợp **CAM (Crassulacean Acid Metabolism)** của cây **Dứa MD2 (*Ananas comosus*)**.

---

## 1. Thông số Sinh lý Cây Dứa MD2 (CAM Crop) & Thổ nhưỡng

Khác với cây trồng nhóm C3 và C4 mở khí khổng ban ngày, cây dứa MD2 thực hiện chu trình cố định carbon **CAM**: đóng khí khổng vào ban ngày để giảm thiểu thất thoát hơi nước và chỉ mở khí khổng vào ban đêm khi nhiệt độ giảm và độ ẩm không khí cao.

### 1.1. Bảng Hằng số Nông học Mặc định trong Hệ thống (`fao56_service.py`)

| Ký hiệu | Tên thông số | Giá trị thiết lập cho Dứa MD2 | Đơn vị | Ý nghĩa vật lý & Nông học |
| :---: | :--- | :---: | :---: | :--- |
| $K_{cb,\text{ini}}$ | Hệ số cây trồng cơ sở giai đoạn đầu ($0-60$ DAT) | $0.15$ | - | Chồi dứa mới trồng, diện tích lá nhỏ, khí khổng đóng ban ngày |
| $K_{cb,\text{mid}}$ | Hệ số cây trồng cơ sở giai đoạn giữa vụ ($211-390$ DAT) | $0.30$ | - | Tán lá khép kín, giai đoạn xử lý ra hoa và nuôi quả |
| $K_{cb,\text{end}}$ | Hệ số cây trồng cơ sở giai đoạn cuối vụ ($391-450$ DAT) | $0.25$ | - | Quả chín sinh lý, nhu cầu nước giảm để tăng độ Brix |
| $Z_r$ | Chiều sâu bộ rễ hoạt động hiệu dụng | $0.15 \rightarrow 0.30$ | $\text{m}$ | Rễ dứa ăn nông ở tầng mặt ($15-30\text{ cm}$) |
| $\theta_{FC}$ | Độ ẩm đất tại sức chứa ẩm đồng ruộng (Field Capacity) | $0.28$ ($28\%$) | $\text{m}^3/\text{m}^3$ | Ngưỡng giữ nước tối đa của đất thịt pha cát trồng dứa |
| $\theta_{WP}$ | Độ ẩm đất tại điểm héo vĩnh viễn (Wilting Point) | $0.12$ ($12\%$) | $\text{m}^3/\text{m}^3$ | Ngưỡng ẩm mà rễ dứa không thể hút được nước |
| $p$ | Hệ số cạn kiệt ẩm cho phép (Depletion Fraction) | $0.45 - 0.50$ | - | Tỷ lệ nước hữu dụng có thể cạn kiệt trước khi cây bị stress |

---

## 2. Ước lượng Các Biến Khí tượng Đầu vào

Khi trạm quan trắc chỉ có cảm biến nhiệt độ không khí ($T_{\min}, T_{\max}, T_{\text{mean}}$) và độ ẩm tương đối ($RH_{\min}, RH_{\max}, RH_{\text{mean}}$) từ **SHT30** hoặc dữ liệu từ **Open-Meteo API**, các đại lượng bức xạ và áp suất hơi nước được tính như sau:

### 2.1. Áp suất Hơi nước Bão hòa ($e_s$) và Thực tế ($e_a$)
Áp suất hơi nước bão hòa tại nhiệt độ $T$ ($^\circ\text{C}$):
$$e^\circ(T) = 0.6108 \cdot \exp\left(\frac{17.27 \cdot T}{T + 237.3}\right) \quad [\text{kPa}]$$

Áp suất hơi nước bão hòa trung bình ngày ($e_s$):
$$e_s = \frac{e^\circ(T_{\max}) + e^\circ(T_{\min})}{2} \quad [\text{kPa}]$$

Áp suất hơi nước thực tế ($e_a$) tính từ độ ẩm tương đối trung bình ($RH_{\text{mean}}$):
$$e_a = e_s \cdot \frac{RH_{\text{mean}}}{100} \quad [\text{kPa}]$$

Độ dốc của đường cong áp suất hơi nước bão hòa ($\Delta$):
$$\Delta = \frac{4098 \cdot e^\circ(T_{\text{mean}})}{(T_{\text{mean}} + 237.3)^2} \quad [\text{kPa}/^\circ\text{C}]$$

### 2.2. Bức xạ Mặt trời ($R_s$) và Bức xạ Thuần ($R_n$)
Nếu Open-Meteo cung cấp trực tiếp bức xạ sóng ngắn $R_s$, hệ thống sử dụng giá trị thực đo. Trong trường hợp mất kết nối Internet (chế độ Offline Fallback chỉ dùng cảm biến SHT30 tại chỗ), $R_s$ được ước lượng bằng công thức **Hargreaves-Samani**:
$$R_s = k_{Rs} \cdot \sqrt{T_{\max} - T_{\min}} \cdot R_a \quad [\text{MJ}\cdot\text{m}^{-2}\cdot\text{ngày}^{-1}]$$
*(với $k_{Rs} \approx 0.16$ cho vùng nội địa và $R_a$ là bức xạ ngoài khí quyển tính theo vĩ độ nông trại và ngày Julius trong năm).*

Bức xạ thuần tại bề mặt cây trồng ($R_n$) là hiệu số giữa bức xạ sóng ngắn thuần ($R_{ns}$, với hệ số phản xạ albedo $\alpha = 0.23$) và bức xạ sóng dài thuần ($R_{nl}$):
$$R_n = R_{ns} - R_{nl} = (1 - 0.23) R_s - R_{nl} \quad [\text{MJ}\cdot\text{m}^{-2}\cdot\text{ngày}^{-1}]$$

---

## 3. Phương trình FAO-56 Penman-Monteith Tính $ET_0$

Lượng bốc thoát hơi nước tham chiếu hàng ngày ($ET_0$, $\text{mm/ngày}$) được tính theo **Phương trình số 6 của FAO-56**:

$$ET_0 = \frac{0.408 \cdot \Delta \cdot (R_n - G) + \gamma \cdot \frac{900}{T_{\text{mean}} + 273} \cdot u_2 \cdot (e_s - e_a)}{\Delta + \gamma \cdot (1 + 0.34 \cdot u_2)} \quad [\text{mm/ngày}]$$

Trong đó:
- $ET_0$: Lượng bốc thoát hơi nước của bề mặt cỏ tham chiếu ($\text{mm/ngày}$).
- $R_n$: Bức xạ thuần tại bề mặt cây trồng ($\text{MJ}\cdot\text{m}^{-2}\cdot\text{ngày}^{-1}$).
- $G$: Thông lượng nhiệt đất ($\text{MJ}\cdot\text{m}^{-2}\cdot\text{ngày}^{-1}$, với bước thời gian 1 ngày thì $G \approx 0$).
- $T_{\text{mean}}$: Nhiệt độ không khí trung bình ngày ở độ cao 2m ($^\circ\text{C}$).
- $u_2$: Tốc độ gió ở độ cao 2m ($\text{m/s}$).
- $(e_s - e_a)$: Độ hụt áp suất hơi nước bão hòa ($\text{kPa}$).
- $\Delta$: Độ dốc đường cong áp suất hơi bão hòa ($\text{kPa}/^\circ\text{C}$).
- $\gamma$: Hằng số nhiệt ẩm kế ($\gamma = 0.000665 \cdot P \approx 0.067\text{ kPa}/^\circ\text{C}$ ở áp suất khí quyển tiêu chuẩn).

---

## 4. Cân bằng Nước Vùng Rễ & Hệ số Cây trồng Kép (Dual Crop Coefficient)

### 4.1. Tổng Lượng Nước Hữu dụng ($TAW$) và Nước Dễ Hữu dụng ($RAW$)
Tổng lượng nước hữu dụng trong tầng rễ ($TAW$, $\text{mm}$):
$$TAW = 1000 \cdot (\theta_{FC} - \theta_{WP}) \cdot Z_r \quad [\text{mm}]$$

Lượng nước dễ hữu dụng mà cây dứa có thể hút mà không bị suy giảm sinh trưởng ($RAW$, $\text{mm}$):
$$RAW = p \cdot TAW \quad [\text{mm}]$$

### 4.2. Độ Hụt Ẩm Vùng Rễ Thực tế từ Cảm biến Đất RS485 ($D_r$)
Với giá trị độ ẩm đất thể tích thực đo $\theta_{\text{sensor}}$ ($\text{m}^3/\text{m}^3$) đọc trực tiếp từ cảm biến RS485 9-in-1 trong bảng `public.telemetry`, độ hụt ẩm vùng rễ hiện tại ($D_r$, $\text{mm}$) được xác định tức thời:
$$D_r = \max\Big(0,\; 1000 \cdot (\theta_{FC} - \theta_{\text{sensor}}) \cdot Z_r\Big) \quad [\text{mm}]$$

### 4.3. Hệ số Stress Nước ($K_s$) và Bốc thoát hơi nước Thực tế ($ET_c, ET_a$)
Khi độ hụt ẩm $D_r$ vượt quá ngưỡng $RAW$, cây dứa bắt đầu chịu stress thiếu nước ($K_s < 1$):
$$K_s = \begin{cases} 
1.0 & \text{nếu } D_r \le RAW \\
\dfrac{TAW - D_r}{TAW - RAW} = \dfrac{TAW - D_r}{(1 - p) \cdot TAW} & \text{nếu } RAW < D_r < TAW \\
0.0 & \text{nếu } D_r \ge TAW
\end{cases}$$

Lượng bốc thoát hơi nước thực tế của cây dứa theo phương pháp hệ số cây trồng kép (`pyfao56`):
$$ET_a = (K_{cb} \cdot K_s + K_e) \cdot ET_0 \quad [\text{mm/ngày}]$$
*(trong đó $K_e$ là hệ số bốc hơi nước từ mặt đất trống; với canh tác dứa MD2 có phủ màng nilon nông nghiệp giữ ẩm thì $K_e \approx 0.05$).*

Phương trình cân bằng nước vùng rễ theo ngày thứ $i$:
$$D_{r,i} = D_{r,i-1} - (P_i - RO_i) - I_i - CR_i + ET_{a,i} + DP_i \quad [\text{mm}]$$
*(với $P_i$: lượng mưa, $RO_i$: dòng chảy mặt, $I_i$: lượng nước tưới, $CR_i$: mao dẫn, $DP_i$: thấm sâu).*

---

## 5. Cây Quyết định Tưới tiêu Thông minh & Quy đổi Thời gian Bật Bơm

Hệ thống sử dụng cây quyết định 4 tầng trong `fao56_service.py` để đưa ra khuyến nghị hoặc lệnh điều khiển bơm `iot.control_pump`:

```
                 [Đọc θ_sensor từ public.telemetry & Mưa dự báo P_24h]
                                          │
                                          ▼
                       ┌────────────────────────────────────┐
                       │ 1. θ_sensor >= θ_FC (28.0%)?       │
                       └──────────┬───────────────┬─────────┘
                              Có  │               │ Không
                                  ▼               ▼
             [NGỪNG TƯỚI / CẢNH BÁO ÚNG RỄ]   ┌────────────────────────────────────┐
             (Nguy cơ nấm Phytophthora)       │ 2. Dự báo mưa P_24h >= 5.0 mm?     │
                                              └──────────┬───────────────┬─────────┘
                                                     Có  │               │ Không
                                                         ▼               ▼
                                    [HOÃN TƯỚI CHỜ MƯA TỰ NHIÊN]   ┌──────────────────────────┐
                                    (Tiết kiệm nước & điện năng)   │ 3. Độ hụt ẩm D_r > RAW?  │
                                                                   └─────┬──────────────┬─────┘
                                                                     Có  │              │ Không
                                                                         ▼              ▼
                                                           [KÍCH HOẠT TƯỚI BÙ ẨM]   [ĐỘ ẨM ĐẤT ĐẠT CHUẨN]
                                                           (Tính lượng nước I_net)  (Chưa cần tưới hôm nay)
```

Khi cần tưới bù ẩm ($D_r > RAW$), lượng nước tưới thực tế cần cấp ($I_{\text{gross}}$, $\text{mm}$) với hiệu suất hệ thống tưới nhỏ giọt $\eta_{\text{drip}} = 0.90$:
$$I_{\text{net}} = \max(0,\; D_r - P_{\text{eff}}), \qquad I_{\text{gross}} = \frac{I_{\text{net}}}{\eta_{\text{drip}}} \quad [\text{mm hay L/m}^2]$$

Thời gian bật Relay Bơm ($t_{\text{pump}}$, giây) cho diện tích khu tưới $A$ ($\text{m}^2$) và lưu lượng máy bơm $Q_{\text{pump}}$ ($\text{L/giây}$):
$$t_{\text{pump}} = \text{round}\left(\frac{I_{\text{gross}} \cdot A}{Q_{\text{pump}}}\right) \quad [\text{giây}]$$

---

## 6. Ví dụ Tính toán Số học Thực tế tại Nông trại

Giả sử lô dứa MD2 đang ở **Giai đoạn Giữa vụ (250 ngày sau trồng - Mid-season)** với các số liệu đo đạc thực tế trong bảng `public.telemetry`:
- Chiều sâu bộ rễ: $Z_r = 0.30\text{ m}$, $K_{cb,\text{mid}} = 0.30$, $K_e = 0.05$, hệ số cạn kiệt $p = 0.45$.
- Đặc tính đất: $\theta_{FC} = 0.28$ ($28\%$), $\theta_{WP} = 0.12$ ($12\%$).
- Cảm biến đất RS485 9-in-1 đo được: **$\theta_{\text{sensor}} = 19.5\% = 0.195\text{ m}^3/\text{m}^3$**.
- Khí tượng trong ngày: $ET_0 = 4.20\text{ mm/ngày}$, dự báo mưa 24h tới $P_{24h} = 0.0\text{ mm}$.

**Các bước tính toán của `fao56.compute_irrigation`:**
1. **Tính $TAW$ và ngưỡng $RAW$**:
   $$TAW = 1000 \cdot (0.28 - 0.12) \cdot 0.30 = 48.0\text{ mm}$$
   $$RAW = 0.45 \cdot 48.0 = 21.6\text{ mm}$$
2. **Tính độ hụt ẩm hiện tại $D_r$**:
   $$D_r = 1000 \cdot (0.28 - 0.195) \cdot 0.30 = 25.5\text{ mm}$$
3. **Đánh giá trạng thái ẩm độ và hệ số stress $K_s$**:
   - Vì $D_r = 25.5\text{ mm} > RAW = 21.6\text{ mm}$, đất vùng rễ đã vượt ngưỡng cạn kiệt cho phép!
   - Hệ số stress nước hiện tại:
     $$K_s = \frac{48.0 - 25.5}{48.0 - 21.6} = \frac{22.5}{26.4} \approx 0.852$$
4. **Tính nhu cầu nước trong ngày $ET_a$ và lượng nước cần tưới bù $I_{\text{gross}}$**:
   $$ET_a = (0.30 \cdot 0.852 + 0.05) \cdot 4.20 = 1.28\text{ mm/ngày}$$
   - Để đưa độ ẩm vùng rễ trở về mức tối ưu ($\theta_{FC}$), lượng nước tưới thô cần cấp (với $\eta_{\text{drip}} = 0.90$):
     $$I_{\text{gross}} = \frac{25.5}{0.90} = 28.33\text{ mm} \equiv 28.33\text{ L/m}^2$$

Kết quả trên được `FarmAgent` trình bày rõ ràng cho nông dân kèm đề xuất thời lượng bật bơm tưới tương ứng với công suất đường ống của lô canh tác.

---

## 7. Tác giả (Author)

* **Họ và tên**: **Nguyễn Ánh** (`ashine92`)
* **Email**: [nguyenatm0902@gmail.com](mailto:nguyenatm0902@gmail.com)
* **GitHub**: [https://github.com/ashine92/Smart-Farm-AIoT](https://github.com/ashine92/Smart-Farm-AIoT)
