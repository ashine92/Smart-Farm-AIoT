# 08. Cách tính FAO-56 — Bốc thoát hơi nước, Cân bằng nước vùng rễ & Khuyến nghị tưới

Tài liệu này mô tả chi tiết mô hình toán học và luồng xử lý kỹ thuật của **động cơ tính toán tưới tiêu chuẩn FAO-56** dành cho **dứa MD2** trong hệ thống Smart Farm AIoT.

> **Nguyên tắc thiết kế cốt lõi:** Toàn bộ phép tính FAO-56 được thực hiện **xác định (deterministic)** bằng Python và thư viện khoa học `pyfao56` (`1.4.3`), tách biệt hoàn toàn khỏi suy đoán của LLM. Hệ thống chỉ đóng vai trò **hỗ trợ ra quyết định (Decision Support)** và **không tự động bật máy bơm** từ kết quả mô hình.

---

## 1. Kiến trúc tổng thể

Luồng tính toán FAO-56 được tổ chức thành 3 lớp độc lập trong `backend/app/services/irrigation/` và các lớp gọi ngoài (API, MCP Tool, Agent Handler):

```mermaid
flowchart TD
    IN["Dữ liệu đầu vào:<br/>Thời tiết (Open-Meteo/OpenWeather/Fallback) + Profile Nông trại + Cảm biến đất"]
    CP["crop_parameters.py<br/>CropParameters (Dứa MD2) · SoilParameters · IrrigationSystemParameters"]
    F56["fao56_service.py<br/>Tiền xử lý khí tượng → pyfao56.Model (hoặc _fallback_et0) → TAW, RAW, Dr, Ks, ET0, ETc, ETa"]
    DEC["decision_service.py<br/>Đối chiếu cảm biến VWC · Dự báo mưa · Cây quyết định · Thể tích & Thời gian tưới"]
    OUT["Kênh đầu ra:<br/>REST API (/api/v1/irrigation/*) · MCP (irrigation.analyze_need) · Chat Agent (handlers.py)"]

    IN --> F56
    CP --> F56
    F56 --> DEC
    CP --> DEC
    DEC --> OUT
```

| Thành phần | Tệp nguồn | Vai trò chính |
| --- | --- | --- |
| Bộ tham số & Provenance | `backend/app/services/irrigation/crop_parameters.py` | Lưu trữ tham số mặc định cho Dứa MD2, đất thịt và hệ thống tưới kèm trạng thái hiệu chuẩn |
| Động cơ FAO-56 | `backend/app/services/irrigation/fao56_service.py` | Tính $R_a$, ước lượng $R_s, e_a$, chạy `pyfao56` (kèm fallback Penman-Monteith Eq. 6) và chấm điểm chất lượng |
| Bộ ra quyết định tưới | `backend/app/services/irrigation/decision_service.py` | Đối chiếu cảm biến VWC, xét hoãn mưa dự báo, phân loại `DecisionStatus`/`UrgencyLevel` và tính $m^3$, phút bơm |
| MCP Tool | `backend/app/mcp/tools/irrigation_tool.py` | Công cụ `irrigation.analyze_need` lấy dữ liệu thời tiết, farm profile, telemetry mới nhất và chạy chuỗi tính toán |
| Direct Tool / API / Agent | `backend/app/tools/fao56_tool.py`, `backend/app/api/v1/irrigation.py`, `backend/app/agents/handlers.py` | Cung cấp REST API, công cụ `FAO56Tool` và fast-path tính trực tiếp từ số liệu người dùng nhập trong chat |

---

## 2. Bộ tham số Dứa MD2, Đất & Hệ thống tưới (`crop_parameters.py`)

Mỗi tham số được bọc trong `ParameterValue` để ghi nhận giá trị, đơn vị, nguồn tài liệu và trạng thái hiệu chuẩn (`CalibrationStatus`).

### 2.1. Tham số cây trồng — Dứa MD2 (`CropParameters`)

Do đặc trưng sinh lý **CAM (Crassulacean Acid Metabolism)** — mở khí khổng vào ban đêm để hạn chế thoát hơi nước ban ngày — hệ số cây trồng của dứa thấp hơn đáng kể so với cây $C_3/C_4$ thông thường:

| Tham số | Ký hiệu | Giá trị mặc định | Đơn vị | Trạng thái | Nguồn tham chiếu |
| --- | --- | --- | --- | --- | --- |
| Hệ số cây trồng đơn đầu vụ | `Kcm_ini` | `0.50` | — | `LITERATURE_REFERENCE` | FAO-56 Table 12 |
| Hệ số cây trồng đơn giữa vụ | `Kcm_mid` | `0.30` | — | `LITERATURE_REFERENCE` | FAO-56 Table 12 |
| Hệ số cây trồng đơn cuối vụ | `Kcm_end` | `0.30` | — | `LITERATURE_REFERENCE` | FAO-56 Table 12 |
| Hệ số cây trồng cơ bản đầu vụ | `Kcb_ini` | `0.15` | — | `LITERATURE_REFERENCE` | FAO-56 Table 17 (Pineapple) |
| Hệ số cây trồng cơ bản giữa vụ | `Kcb_mid` | `0.25` | — | `LITERATURE_REFERENCE` | FAO-56 Table 17 |
| Hệ số cây trồng cơ bản cuối vụ | `Kcb_end` | `0.25` | — | `LITERATURE_REFERENCE` | FAO-56 Table 17 |
| Độ dài các giai đoạn sinh trưởng | `Lini / Ldev / Lmid / Lend` | `60 / 120 / 180 / 60` | ngày | `ASSUMED` | Chu kỳ dứa MD2 nhiệt đới (~420 ngày) |
| Chiều cao cây ban đầu / tối đa | `hini` / `hmax` | `0.20` / `1.20` | m | `ASSUMED` / `LITERATURE_REFERENCE` | FAO-56 Table 12 |
| Độ sâu rễ ban đầu / tối đa | `Zrini` / `Zrmax` | `0.15` / `0.30` | m | `ASSUMED` / `LITERATURE_REFERENCE` | FAO-56 Table 22 (vùng rễ nông `0.30–0.60 m`) |
| Tỷ lệ nước dễ tiêu được phép rút | `pbase` | `0.50` | — | `LITERATURE_REFERENCE` | FAO-56 Table 22 (`0.30–0.70`) |

### 2.2. Tham số đất & hệ thống tưới (`SoilParameters`, `IrrigationSystemParameters`)

| Tham số | Giá trị mặc định | Đơn vị | Trạng thái / Ghi chú |
| --- | --- | --- | --- |
| Độ ẩm đồng ruộng (`thetaFC`) | `0.30` | $\text{cm}^3/\text{cm}^3$ | `ASSUMED` — đất thịt (loam) điển hình |
| Điểm héo vĩnh viễn (`thetaWP`) | `0.15` | $\text{cm}^3/\text{cm}^3$ | `ASSUMED` — đất thịt |
| Độ ẩm ban đầu khi bắt đầu mô phỏng (`theta0`) | `0.25` | $\text{cm}^3/\text{cm}^3$ | `ASSUMED` |
| Độ sâu lớp bốc hơi bề mặt (`Ze`) | `0.10` | m | `LITERATURE_REFERENCE` (FAO-56 Chapter 7) |
| Lượng nước dễ bốc hơi bề mặt (`REW`) | `8.0` | mm | `ASSUMED` (FAO-56 Table 19 cho đất thịt) |
| Phần diện tích mặt đất bị làm ướt (`fw`) | `1.0` | — | Mặc định tưới phủ đều |
| Hiệu suất hệ thống tưới (`efficiency`) | `0.85` | — | `85%` (tưới nhỏ giọt / béc phun) |
| Diện tích tưới (`irrigated_area_m2`) | `None` | $\text{m}^2$ | Lấy từ hồ sơ `Farm.area_m2` hoặc tham số đầu vào (không tự bịa `1000 m²`) |
| Lưu lượng bơm (`flow_rate_m3_per_hour`) | `None` | $\text{m}^3/\text{giờ}$ | Dùng để quy đổi ra giờ/phút bơm khi có giá trị `> 0` |

**Cơ chế đánh giá mức hiệu chuẩn tổng thể (`get_overall_calibration_status()`):** hệ thống lấy trạng thái **thấp nhất** trong tập tham số theo thứ tự:
`ASSUMED` < `LITERATURE_REFERENCE` < `FIELD_MEASURED` < `CALIBRATED` < `VALIDATED`.
Vì bộ mặc định vẫn còn các thông số `ASSUMED` (độ dài giai đoạn, đất thịt), trạng thái mặc định của model là `ASSUMED` cho tới khi người dùng cung cấp thông số đo đạc thực địa.

---

## 3. Tiền xử lý & Ước tính dữ liệu khí tượng (`fao56_service.py`)

Trước khi đưa vào `pyfao56`, `FAO56IrrigationService` chuẩn hóa chuỗi `DailyWeatherRecord` như sau:

1. **Kiểm tra nhiệt độ ($T_{\max}, T_{\min}$):**
   - Bắt buộc có `tmax_c` và `tmin_c` khác `NaN`.
   - Nếu $T_{\max} < T_{\min}$, hệ thống tự động hoán đổi hai giá trị và ghi cảnh báo vào `warnings`.

2. **Bức xạ ngoài khí quyển $R_a$ (`compute_extraterrestrial_radiation_ra`, FAO-56 Eq. 21, 23–26, 28):**
   Với vĩ độ $\varphi = \text{radians}(\text{latitude})$ và ngày thứ $J$ trong năm (`DOY`):
   - $d_r = 1 + 0.033 \cos\left(\frac{2\pi}{365} J\right)$
   - $\delta = 0.409 \sin\left(\frac{2\pi}{365} J - 1.39\right)$
   - $\omega_s = \arccos\big(\text{clamp}(-\tan\varphi \tan\delta, -1, 1)\big)$
   - $R_a = \frac{1440}{\pi} \cdot G_{sc} \cdot d_r \cdot \big(\omega_s \sin\varphi \sin\delta + \cos\varphi \cos\delta \sin\omega_s\big)$, với $G_{sc} = 0.0820\ \text{MJ m}^{-2}\text{ min}^{-1}$.

3. **Ước tính bức xạ mặt trời $R_s$ theo Hargreaves (FAO-56 Eq. 50) khi thiếu cảm biến/API:**
   Khi `solar_radiation_mj_m2` bị thiếu hoặc $\le 0$ và `allow_srad_estimation=True`:
   $$R_s = k_{Rs} \cdot \sqrt{\max(0,\ T_{\max} - T_{\min})} \cdot R_a$$
   trong đó $k_{Rs} = 0.16$ cho vùng nội địa (mặc định `default_coastal=False`) hoặc $0.19$ cho vùng ven biển.

4. **Áp suất hơi bão hòa $e^\circ(T)$ (FAO-56 Eq. 11) và áp suất hơi thực tế $e_a$:**
   $$e^\circ(T) = 0.6108 \cdot \exp\left(\frac{17.27 \cdot T}{T + 237.3}\right)\quad (\text{kPa})$$
   Hàm `estimate_actual_vapor_pressure_ea` tính $e_a$ theo 3 mức ưu tiên:
   - **Ưu tiên 1** (có cả `rhmax_pct` và `rhmin_pct`, FAO-56 Eq. 17):
     $$e_a = \frac{e^\circ(T_{\min}) \cdot \frac{RH_{\max}}{100} + e^\circ(T_{\max}) \cdot \frac{RH_{\min}}{100}}{2}$$
   - **Ưu tiên 2** (chỉ có `rhmean_pct`, FAO-56 Eq. 19):
     $$e_a = \frac{RH_{\text{mean}}}{100} \cdot \frac{e^\circ(T_{\max}) + e^\circ(T_{\min})}{2}$$
   - **Ưu tiên 3** (thiếu toàn bộ ẩm độ không khí, FAO-56 Eq. 39 giả định $T_{\text{dew}} \approx T_{\min}$):
     $$e_a = e^\circ(T_{\min})$$

5. **Tốc độ gió $u_2$:** nếu thiếu hoặc là `NaN`, dùng mặc định trung bình toàn cầu FAO-56 là `2.0 m/s`.

---

## 4. Tính $ET_0$ & Cân bằng nước vùng rễ (`FAO56IrrigationService.calculate`)

### 4.1. Thực thi qua `pyfao56` và các đại lượng đầu ra

`FAO56IrrigationService.calculate` khởi tạo:
- `pyfao56.Parameters` từ `CropParameters` và `SoilParameters`
- `pyfao56.Weather` với vĩ độ `lat`, cao trình `z`, chiều cao đo gió `wndht`, cây chuẩn cỏ ngắn `rfcrp="S"`
- `pyfao56.Irrigation` (nếu có sự kiện tưới đầu vào `irrigation_mm > 0`, hiệu quả làm ướt `fw = 1.0`, độ sâu `100.0`)

Với từng ngày trong chuỗi, dịch vụ gọi `wth.compute_etref(idx)`. Sau đó chạy `pyfao56.Model(start_idx, end_idx, par, wth, irr=irr_obj).run()` để trích xuất chuỗi `FAO56DailyResult`:

| Biến đầu ra | Ý nghĩa | Đơn vị |
| --- | --- | --- |
| `et0_mm` (`ETref`) | Bốc thoát hơi nước tham chiếu | mm/ngày |
| `etc_mm` (`ETc`) | Bốc thoát hơi nước cây trồng chuẩn (không thiếu nước) | mm/ngày |
| `eta_mm` (`ETa`) | Bốc thoát hơi nước thực tế (sau khi xét stress $K_s$) | mm/ngày |
| `taw_mm` (`TAW`) | Tổng lượng nước hữu dụng trong vùng rễ | mm |
| `raw_mm` (`RAW`) | Lượng nước dễ tiêu trong vùng rễ ($p \cdot TAW$) | mm |
| `dr_mm` (`Dr`) | Lượng thiếu hụt nước vùng rễ (Root zone depletion) | mm |
| `ks` (`Ks`) | Hệ số stress nước ($0 \dots 1$; $K_s < 1$ khi $D_r > RAW$) | — |
| `dp_mm` (`DP`) | Lượng nước thấm sâu xuống dưới vùng rễ | mm |
| `zr_m` (`Zr`) | Độ sâu vùng rễ mô phỏng tại ngày đó | m |
| `rain_mm`, `irrig_mm` | Lượng mưa và lượng tưới đầu vào trong ngày | mm |

### 4.2. Công thức dự phòng Penman-Monteith FAO-56 Eq. 6 (`_fallback_et0`)

Nếu `wth.compute_etref(idx)` ném ngoại lệ hoặc trả về giá trị $\le 0$ / `NaN`, hệ thống tự động chuyển sang `_fallback_et0` triển khai đầy đủ **FAO-56 Eq. 6**:

$$ET_0 = \frac{0.408\ \Delta (R_n - G) + \gamma \frac{900}{T_{\text{mean}} + 273} u_2 (e_s - e_a)}{\Delta + \gamma (1 + 0.34\ u_2)}$$

trong đó ($G \approx 0$ cho bước tính ngày):
- $T_{\text{mean}} = \frac{T_{\max} + T_{\min}}{2}$
- $\Delta = \frac{4098 \cdot \left[0.6108 \exp\left(\frac{17.27\ T_{\text{mean}}}{T_{\text{mean}} + 237.3}\right)\right]}{(T_{\text{mean}} + 237.3)^2}$ (Eq. 13)
- Áp suất khí quyển: $P = 101.3 \left(\frac{293 - 0.0065\ z}{293}\right)^{5.26}$ (Eq. 7); hằng số ẩm kế: $\gamma = 0.000665 \cdot P$ (Eq. 8)
- Bức xạ sóng ngắn ròng: $R_{ns} = (1 - 0.23) R_s = 0.77 R_s$ (Eq. 38)
- Bức xạ trời quang: $R_{so} = (0.75 + 2 \times 10^{-5} z) R_a$ (Eq. 37); hệ số mây: $f_{cd} = \text{clamp}(R_s / R_{so},\ 0.3,\ 1.0)$
- Bức xạ sóng dài ròng:
  $$R_{nl} = \sigma \left(\frac{(T_{\max}+273.16)^4 + (T_{\min}+273.16)^4}{2}\right) (0.34 - 0.14\sqrt{e_a}) (1.35 f_{cd} - 0.35)\quad (\sigma = 4.903 \times 10^{-9},\ \text{Eq. 39})$$
- Bức xạ ròng: $R_n = \max(0,\ R_{ns} - R_{nl})$ (Eq. 40)
- $e_s = \frac{e^\circ(T_{\max}) + e^\circ(T_{\min})}{2}$ (Eq. 12), $u_2 = \max(0.5,\ \text{wind\_speed})$
- Kết quả cuối: $\max\left(0.5,\ \frac{\text{num}}{\text{den}}\right)$ mm/ngày (chặn dưới `0.5 mm/ngày` cho đầu ra fallback).

### 4.3. Điểm chất lượng dữ liệu (`data_quality_score`)

`FAO56IrrigationService.calculate` bắt đầu với `quality = 1.0` và trừ điểm theo mức độ thiếu hụt/giả định (chặn trong đoạn `[0.2, 1.0]`):

| Điều kiện | Mức trừ |
| --- | --- |
| Tham số cây trồng chưa hiệu chuẩn (`ASSUMED` hoặc `LITERATURE_REFERENCE`) | `-0.15` |
| Tham số đất ở mức `ASSUMED` | `-0.10` |
| Chuỗi ngày thời tiết đầu vào bị ngắt quãng | `-0.10` |
| Mỗi ngày phải ước tính $R_s$ (Hargreaves) | `-0.05` / ngày |
| Mỗi ngày thiếu ẩm độ không khí (dùng $T_{\text{dew}} \approx T_{\min}$) | `-0.05` / ngày |

Nếu có ít nhất một ngày phải dùng ước tính hoặc `_fallback_et0`, `status` chuyển từ `SUCCESS` thành `PARTIAL_ESTIMATED`.

---

## 5. Logic ra quyết định tưới & Liều lượng nước (`decision_service.py`)

`IrrigationDecisionService` (mặc định: `forecast_rain_threshold_mm = 8.0`, `rain_probability_threshold_pct = 60.0`, `sensor_conflict_threshold_pct = 12.0`) đánh giá kết quả ngày mới nhất (`latest_result`) theo 4 bước:

### Bước 1: Đối chiếu chéo với cảm biến độ ẩm đất (nếu có)
Nếu có telemetry gần nhất và cảm biến **không** ở trạng thái `OFFLINE` hoặc `ANOMALOUS`:
- Quy đổi thiếu hụt vùng rễ $D_r$ từ mô hình sang `%VWC`:
  $$\text{model\_vwc\_pct} = \text{clamp}\left(\left(\theta_{FC} - \frac{D_r}{1000 \cdot Z_r}\right) \times 100,\ 0.0,\ 100.0\right)$$
- Nếu $|\text{sensor\_vwc\_pct} - \text{model\_vwc\_pct}| > 12.0\%$, đánh dấu `sensor_conflict = True` và đính kèm cảnh báo khuyến nghị kiểm tra thực địa / hiệu chuẩn cảm biến (nhưng **không** ghi đè phép tính cân bằng nước FAO-56).

### Bước 2: Kiểm tra điều kiện hoãn tưới do dự báo mưa
$$\text{rain\_postpone\_applied} = (\text{rain\_probability\_pct} \ge 60.0) \land (\text{total\_rain\_forecast\_mm} \ge 8.0)$$

### Bước 3: Cây quyết định trạng thái (`DecisionStatus`) & mức khẩn cấp (`UrgencyLevel`)

```mermaid
flowchart TD
    S["Ngày mới nhất: Dr, RAW, Ks"] --> C1{"Dr <= 0.0?"}
    C1 -- Có --> R1["POSSIBLE_EXCESS_WATER (NONE)"]
    C1 -- Không --> C2{"Ks < 0.95 và Dr > RAW?"}
    C2 -- Có --> C2a{"rain_postpone_applied<br/>và forecast_rain >= Dr?"}
    C2a -- Có --> R2["NO_IRRIGATION_NEEDED (LOW)<br/>Hoãn tưới chờ mưa lớn"]
    C2a -- Không --> R3["POSSIBLE_WATER_STRESS<br/>Urgency: HIGH nếu Ks < 0.8 else MEDIUM"]
    C2 -- Không --> C3{"Dr >= RAW?"}
    C3 -- Có --> C3a{"rain_postpone_applied?"}
    C3a -- Có --> R4["NO_IRRIGATION_NEEDED (LOW)<br/>Hoãn tưới do dự báo mưa"]
    C3a -- Không --> R5["IRRIGATION_RECOMMENDED (MEDIUM)"]
    C3 -- Không --> R6["NO_IRRIGATION_NEEDED (NONE)<br/>0 < Dr < RAW"]
```

### Bước 4: Tính liều lượng & thời gian tưới (`IrrigationQuantity`)
Chỉ tính khi trạng thái là `IRRIGATION_RECOMMENDED` hoặc `POSSIBLE_WATER_STRESS`:
- **Lượng tưới tịnh (mm):** $I_{\text{net}} = \max(0.0,\ D_r)$
- **Lượng tưới thô (mm):** $I_{\text{gross}} = \frac{I_{\text{net}}}{\text{efficiency}}$ (với `efficiency` mặc định `0.85`)
- **Thể tích nước** (khi có `irrigated_area_m2 > 0`):
  $$V\ (\text{m}^3) = \frac{I_{\text{gross}}}{1000} \times \text{area\_m2}, \qquad V_{\text{liters}} = V \times 1000$$
- **Thời gian vận hành bơm** (khi có thêm `flow_rate_m3_per_hour > 0`):
  $$t_{\text{hours}} = \frac{V}{\text{flow\_rate\_m3\_per\_hour}}, \qquad t_{\text{minutes}} = t_{\text{hours}} \times 60$$

---

## 6. Điểm tích hợp trong hệ thống (MCP, REST API & Agent)

### 6.1. MCP Tool `irrigation.analyze_need` (`backend/app/mcp/tools/irrigation_tool.py`)
Khi được Agent gọi (yêu cầu quyền `irrigation.view` và kiểm tra `allowed_farm_ids`):
1. Lấy tọa độ, diện tích (`Farm.area_m2`) và cao trình từ `_get_farm_profile`.
2. Lấy chuỗi thời tiết thực tế (`past_days = clamp(simulated_days, 3, 30)`, `forecast_days = 3`) qua `WeatherService` (Open-Meteo / OpenWeather), kèm fallback từng ngày (`tmax=31.0, tmin=24.0, rhmean=75.0, wind=2.0`) hoặc offline fallback (`tmax=32.0, tmin=24.0`) khi mất mạng. Tổng hợp lượng mưa dự báo cho 2 ngày kế tiếp (`offset in (1, 2)`).
3. Lấy telemetry `soil_moisture` mới nhất của nông trại (nếu có).
4. Chạy `FAO56IrrigationService.calculate` $\rightarrow$ `IrrigationDecisionService.evaluate` và trả về JSON kèm `scientific_disclaimer`.

### 6.2. REST API `/api/v1/irrigation` (`backend/app/api/v1/irrigation.py`)

| Method & Path | Chức năng |
| --- | --- |
| `POST /api/v1/irrigation/analyze` | Phân tích đầy đủ nhu cầu tưới từ chuỗi thời tiết & tham số đầu vào |
| `POST /api/v1/irrigation/simulate` | Mô phỏng cân bằng nước nhiều ngày |
| `GET /api/v1/irrigation/parameters/md2` | Trả về bộ tham số dứa MD2, tham số đất kèm provenance và danh sách giới hạn (`limitations`) |
| `GET /api/v1/irrigation/history/{farm_id}` | Lấy chuỗi lịch sử cân bằng nước 3–30 ngày gần đây cho nông trại |
| `GET /api/v1/irrigation/recommendation/{farm_id}` | Khuyến nghị chuẩn hóa hiển thị trên tab Dashboard |
| `POST /api/v1/irrigation/scenarios` | So sánh 3 kịch bản tưới (Không tưới, FAO-56, Tùy chỉnh) — chỉ mô phỏng toán học, không điều khiển thiết bị |

### 6.3. Fast-path trực tiếp trên Chat Agent (`handlers.py` & `FAO56Tool`)
- **`FAO56Tool` (`backend/app/tools/fao56_tool.py`)**: cung cấp `calculate_reference_eto` (tính $ET_0$ 1 ngày) và `calculate_crop_water_balance` (tính cân bằng nước cho chuỗi ngày).
- **`handle_irrigation_analysis` (`backend/app/agents/handlers.py`, L2204–L2251)**: nếu người dùng nhập trực tiếp các giá trị số trong prompt chat (`kc`, `zr`, `et0`, `fc`, `pwp`, `theta`), Agent tính trực tiếp bằng công thức chuẩn FAO-56 với `p = 0.50` mà không cần gọi LLM tính nhẩm:
  - $ET_c = K_c \times ET_0$
  - $TAW = 1000 \times (\theta_{FC} - \theta_{PWP}) \times Z_r$
  - $RAW = p \times TAW$
  - $D_r = 1000 \times (\theta_{FC} - \theta) \times Z_r$
  - $\text{Cần tưới} = (D_r > RAW)$; nếu cần tưới thì $I_{\text{net}} = D_r$, ngược lại `0.0 mm`.

---

## 7. Ví dụ tính toán minh họa bằng số

Giả sử người dùng hỏi với thông số đầu vào trực tiếp tại lô dứa MD2:
- $K_c = 0.30$, $ET_0 = 4.5\ \text{mm/ngày}$, $Z_r = 0.30\ \text{m}$
- $\theta_{FC} = 0.30$, $\theta_{PWP} = 0.15$, độ ẩm đất hiện tại $\theta = 0.21\ (\text{cm}^3/\text{cm}^3)$, $p = 0.50$
- Diện tích lô `1000 m²`, hiệu suất tưới `0.85`, lưu lượng bơm `5.0 m³/giờ`, không có mưa dự báo lớn

**Các bước tính:**
1. $ET_c = 0.30 \times 4.5 = 1.35\ \text{mm/ngày}$
2. $TAW = 1000 \times (0.30 - 0.15) \times 0.30 = 45.0\ \text{mm}$
3. $RAW = 0.50 \times 45.0 = 22.5\ \text{mm}$
4. $D_r = 1000 \times (0.30 - 0.21) \times 0.30 = 27.0\ \text{mm}$
5. So sánh ngưỡng: vì $D_r = 27.0\ \text{mm} > RAW = 22.5\ \text{mm}$ $\rightarrow$ **Cần tưới** (`IRRIGATION_RECOMMENDED`).
6. Quy đổi liều lượng tưới:
   - $I_{\text{net}} = 27.0\ \text{mm}$
   - $I_{\text{gross}} = \frac{27.0}{0.85} \approx 31.76\ \text{mm}$
   - $V = \frac{31.7647}{1000} \times 1000 \approx 31.76\ \text{m}^3$ (`31,765 lít`)
   - Thời gian bơm = $\frac{31.7647}{5.0} \approx 6.35\ \text{giờ}$ ($\approx 381\ \text{phút}$)

