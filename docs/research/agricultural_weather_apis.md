# BÁO CÁO NGHIÊN CỨU & SO SÁNH CÁC NGUỒN DỮ LIỆU THỜI TIẾT NÔNG NGHIỆP
**Chuyên đề:** Tích hợp API Khí tượng Phục vụ Mô hình FAO-56 Penman–Monteith  
**Dự án:** Smart Farm AIoT — Quản trị Canh tác Dứa MD2  
**Ngày lập:** Tháng 10/2026  

---

## 1. Yêu cầu Dữ liệu Khí tượng của Mô hình Thủy văn Nông nghiệp

Mô hình tính toán bốc thoát hơi nước tham chiếu FAO-56 Penman–Monteith đòi hỏi 5 thông số vật lý then chốt theo chu kỳ ngày:
1. **Nhiệt độ cực đại ($T_{max}$) và cực tiểu ($T_{min}$) ($^\circ\text{C}$):** Dùng tính nhiệt độ trung bình, độ dốc $\Delta$ và áp suất hơi bão hòa $e_s$.
2. **Độ ẩm tương đối ($RH_{min}$, $RH_{max}$ hoặc $RH_{mean}$) ($\%$):** Dùng tính áp suất hơi thực tế $e_a$.
3. **Bức xạ mặt trời ngắn ($R_s$) ($\text{MJ/m}^2/\text{day}$):** Yếu tố quyết định bức xạ thuần $R_n$ (chiếm 60-85% năng lượng bốc hơi).
4. **Tốc độ gió ở độ cao 2m ($u_2$) ($\text{m/s}$):** Động lực khuếch tán hơi nước từ mặt đất/tán lá vào khí quyển.
5. **Tổng lượng mưa ngày ($P$) ($\text{mm/day}$):** Yếu tố bù hoàn nước trong cân bằng ẩm vùng rễ.

---

## 2. Phân tích Chi tiết Các API Thời tiết Ứng viên

### 2.1. Open-Meteo Agricultural API (Khuyến nghị số 1 cho Sản phẩm)
- **Đặc điểm kiến trúc:** Open-Meteo là nền tảng API thời tiết mã nguồn mở, tổng hợp dữ liệu từ các mô hình dự báo thời tiết tiên tiến nhất thế giới: **ECMWF IFS (Độ phân giải 9 km - tốt nhất toàn cầu)**, DWD ICON (11 km), và NOAA GFS (13 km).
- **Endpoint Chuyên biệt Nông nghiệp:** `https://api.open-meteo.com/v1/forecast`
- **Các trường dữ liệu cung cấp sẵn:**
  - `et0_fao_evapotranspiration`: Tính sẵn $ET_0$ chuẩn FAO-56 từ mô hình ECMWF!
  - `shortwave_radiation_sum`: Tổng bức xạ mặt trời ngắn ($\text{MJ/m}^2$).
  - `precipitation_sum`: Tổng lượng mưa tích lũy ngày ($\text{mm}$).
  - `temperature_2m_max`, `temperature_2m_min`: Nhiệt độ ngày cực đại và cực tiểu.
  - `relative_humidity_2m_max`, `relative_humidity_2m_min`: Độ ẩm cực đại/cực tiểu.
  - `wind_speed_10m_max`: Tốc độ gió chuẩn.
  - `soil_temperature_0_to_7cm`, `soil_moisture_0_to_7cm`: Nhiệt độ và độ ẩm đất tầng canh tác.
- **Chính sách cấp phép:** Miễn phí phi thương mại lên tới **10,000 lượt gọi/ngày**, không cần đăng ký tài khoản, không cần API Key, không bị giới hạn IP ngặt nghèo.
- **Độ trễ phản hồi:** Siêu nhanh ($150 - 250\text{ ms}$).

### 2.2. NASA POWER API (Khuyến nghị cho Hiệu chuẩn Lịch sử & Fallback)
- **Đặc điểm kiến trúc:** Nền tảng dữ liệu vệ tinh của NASA (Prediction Of Worldwide Energy Resources) kết hợp dữ liệu máy đo bức xạ CERES trên vệ tinh và mô hình tái phân tích khí hậu MERRA-2.
- **Endpoint:** `https://power.larc.nasa.gov/api/temporal/daily/point`
- **Tham số nổi bật:**
  - `ALLSKY_SFC_SW_DWN`: Bức xạ mặt trời toàn phần chạm mặt đất ($\text{MJ/m}^2/\text{day}$). Đây là nguồn dữ liệu bức xạ có độ tin cậy khoa học cao nhất hành tinh.
  - `T2M_MAX`, `T2M_MIN`, `RH2M`, `WS2M`, `PRECTOTCORR`.
- **Hạn chế:**
  - Có độ trễ cập nhật từ 2 đến 3 ngày đối với số liệu chính thức (chưa phù hợp cho dự báo thời gian thực từng giờ).
  - Tốc độ phản hồi API chậm ($1.5 - 3.5\text{ giây}$).
- **Vị trí ứng dụng:** Rất thích hợp để chạy mô phỏng đối chứng lịch sử (Backtesting), đánh giá nhu cầu nước trung bình nhiều năm của nông trại và làm nguồn dữ liệu hiệu chuẩn thứ cấp.

### 2.3. OpenWeatherMap API (Hiện tại của Dự án)
- **Đặc điểm:** API thương mại phổ biến, dữ liệu cập nhật theo thời gian thực.
- **Ưu điểm:** Tên mô tả thời tiết tiếng Việt chuẩn, icon thời tiết phong phú, thích hợp hiển thị giao diện người dùng.
- **Nhược điểm chí tử:** Không có bức xạ mặt trời ($R_s$), không có $ET_0$, dữ liệu dự báo 5 ngày bị phân mảnh thành các khối 3 giờ khiến việc trích xuất tổng lượng mưa ngày bị sai lệch nếu không xử lý tổng hợp tích lũy.

---

## 3. Bảng So sánh Tổng hợp và Ma trận Quyết định

| Tiêu chuẩn Kỹ thuật | Open-Meteo Agriculture | NASA POWER | OpenWeatherMap 2.5 | Trạm IoT Nội bộ (Farm Sensor) |
| :--- | :---: | :---: | :---: | :---: |
| **Bốc thoát hơi nước $ET_0$** | **Có sẵn (Chuẩn FAO)** | Có (Ngày qua) | **Không có** | Phải tính qua công thức |
| **Bức xạ mặt trời ($R_s$)** | **Có ($\text{MJ/m}^2$)** | **Cực chuẩn (Vệ tinh)** | Không có | **Có (Nếu gắn Pyranometer)** |
| **Tổng mưa ngày ($P$)** | **Có sẵn** | Có sẵn | Dễ bị sót mẫu | **Chuẩn xác tại farm** |
| **Độ ẩm & Nhiệt độ đất** | **Có 4 tầng đất** | Không có | Không có | **Thời gian thực tại rễ** |
| **Chi phí bản quyền** | **0 VNĐ (Free)** | **0 VNĐ (Free)** | Giới hạn Free tier | Chi phí đầu tư cảm biến |
| **Yêu cầu API Key** | **Không cần** | Không cần | Bắt buộc | Mạng LoRaWAN / MQTT |
| **Độ ổn định / Uptime** | 99.9% | 99.8% | 99.9% | Phụ thuộc nguồn điện farm |

---

## 4. Thiết kế Kỹ thuật Tích hợp Open-Meteo vào Hệ thống AIoT

### Đề xuất Mẫu Request Open-Meteo:
```http
GET https://api.open-meteo.com/v1/forecast?latitude=10.8231&longitude=106.6297&daily=weathercode,temperature_2m_max,temperature_2m_min,relative_humidity_2m_max,relative_humidity_2m_min,precipitation_sum,et0_fao_evapotranspiration,shortwave_radiation_sum,windspeed_10m_max&timezone=Asia%2FHo_Chi_Minh&forecast_days=7
```

### Kiến trúc Phối hợp Đa nguồn (Data Fusion Architecture):
```
                       ┌─────────────────────────┐
                       │ Trạm Cảm biến IoT Farm   │ (Độ ẩm đất thực tế, mưa thực tế)
                       └────────────┬────────────┘
                                    │ (Trọng số ưu tiên 1)
                                    ▼
┌──────────────────────┐   ┌─────────────────┐   ┌──────────────────────┐
│ Open-Meteo API       ├──►│ Bộ Hợp nhất Dữ  ├──►│ Module FAO-56 Engine │
│ (Bức xạ, ET0, Dự báo)│   │ liệu Khí tượng  │   │ (fao56.py)           │
└──────────────────────┘   └─────────────────┘   └──────────┬───────────┘
                                    ▲                       │
                                    │ (Fallback dự phòng)   ▼
                       ┌────────────┴────────────┐  ┌───────────────────┐
                       │ OpenWeatherMap / NASA   │  │ Khuyến nghị Tưới  │
                       └─────────────────────────┘  │ Cho Farm Agent    │
                                                    └───────────────────┘
```
