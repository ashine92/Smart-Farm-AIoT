# BÁO CÁO AUDIT VÀ ĐÁNH GIÁ CÔNG CỤ THỜI TIẾT (WEATHER TOOL)
**Dự án:** Smart Farm AIoT — Quản trị Canh tác Dứa MD2  
**Đối tượng Audit:** `backend/app/mcp/tools/weather_tool.py`  
**Ngày thực hiện:** Tháng 10/2026  
**Trạng thái:** Đã phân tích mã nguồn và kiểm thử API  

---

## 1. Hiện trạng Triển khai của Weather Tool

Hiện tại, Weather Tool trong dự án được triển khai dưới dạng một MCP Tool (Model Context Protocol), bao gồm 2 chức năng chính:
1. `weather.get_current`: Lấy thông tin thời tiết hiện tại qua OpenWeatherMap API `/weather`.
2. `weather.get_forecast`: Lấy dự báo thời tiết 5 ngày qua OpenWeatherMap API `/forecast`.

### 1.1. Luồng xử lý và Cấu hình:
- Đọc cấu hình từ biến môi trường: `WEATHER_API_KEY`, `WEATHER_LATITUDE` (mặc định 10.8231), `WEATHER_LONGITUDE` (mặc định 106.6297), `WEATHER_API_URL`.
- Kiểm tra tính hợp lệ của API Key qua tập hợp `_PLACEHOLDER_KEYS`. Nếu thiếu API Key, công cụ tự động kích hoạt chế độ giả lập dữ liệu (`_sample_current`, `_sample_forecast`) với nhãn nguồn `"source": "dữ liệu_mẫu"`.

---

## 2. Các Hạn chế Kỹ thuật và Lỗ hổng đối với Bài toán Nông nghiệp

Mặc dù Weather Tool hiện tại hoạt động ổn định cho các nhu cầu thời tiết thông thường (hiển thị nhiệt độ, độ ẩm cho người dùng), công cụ này **KHÔNG ĐÁP ỨNG ĐƯỢC** yêu cầu của hệ thống tính toán nhu cầu nước và hỗ trợ ra quyết định tưới (Irrigation Decision Support) dựa trên FAO-56. Cụ thể:

### 2.1. Thiếu các biến số khí tượng cốt lõi của phương trình FAO-56 Penman-Monteith:
1. **Thiếu Bức xạ Mặt trời ($R_s$ - Solar Radiation) và Số giờ nắng ($n$):**
   - OpenWeatherMap 2.5 API (gói miễn phí) **hoàn toàn không cung cấp** cường độ bức xạ mặt trời ($W/m^2$ hay $MJ/m^2/day$).
   - Trong phương trình FAO-56, bức xạ thuần ($R_n$) chiếm từ **60% đến 85%** tổng năng lượng bốc thoát hơi nước. Việc thiếu $R_s$ buộc hệ thống phải suy đoán bức xạ qua chênh lệch nhiệt độ ngày đêm (công thức Hargreaves), dẫn đến sai số $ET_0$ có thể lên tới $\pm 25\% - 40\%$.
2. **Thiếu Bốc thoát hơi nước tham chiếu ($ET_0$):**
   - OpenWeatherMap không tính sẵn $ET_0$.
3. **Đo đạc Gió không chuẩn hóa độ cao 2m ($u_2$):**
   - OpenWeatherMap đo gió ở trạm khí tượng bề mặt (thường là 10m), không tự động hiệu chỉnh về độ cao tán cây chuẩn 2m theo chuẩn FAO.

### 2.2. Lỗi Logic Tổng hợp Dự báo (Sampling Flaw trong Forecast):
Trong hàm `get_weather_forecast` (dòng 170 của `weather_tool.py`):
```python
for item in data.get("list", [])[:days * 8:8]:
```
- OpenWeatherMap `/forecast` trả về chuỗi dữ liệu dự báo cách nhau mỗi 3 giờ (00:00, 03:00, 06:00, 09:00, 12:00, 15:00, 18:00, 21:00 UTC).
- Việc lấy lát cắt bước nhảy `[:days * 8:8]` chỉ lấy đúng **1 mốc thời gian duy nhất** mỗi ngày (ví dụ chỉ lấy mốc nửa đêm 00:00 UTC = 07:00 sáng VN).
- **Hệ quả nghiêm trọng:** 
  - Nhiệt độ lấy ra không phải là nhiệt độ cực đại ($T_{max}$) hay cực tiểu ($T_{min}$) trong ngày, mà chỉ là nhiệt độ tại thời điểm lấy mẫu ngẫu nhiên.
  - Lượng mưa lấy ra không phải tổng lượng mưa tích lũy cả ngày ($P_{day}$), mà chỉ là xác suất hoặc lượng mưa trong 3 giờ đó. Điều này làm sai lệch hoàn toàn phép cân bằng nước vùng rễ!

---

## 3. Nghiên cứu & Đánh giá các Nguồn Dữ liệu Thời tiết Thay thế

Nhằm phục vụ bài toán nông nghiệp công nghệ cao mà không phát sinh chi phí bản quyền lớn, chúng tôi đã khảo sát và đánh giá 3 nguồn dữ liệu thời tiết hàng đầu:

| Tiêu chí | OpenWeatherMap 2.5 (Hiện tại) | Open-Meteo Agricultural API (Khuyến nghị) | NASA POWER API |
| :--- | :--- | :--- | :--- |
| **Bản quyền / Chi phí** | Yêu cầu API Key (Miễn phí 1000 calls/ngày, gói One Call 3.0 tính phí) | **Hoàn toàn miễn phí, Open Source**, không cần API Key cho phi thương mại | **Miễn phí hoàn toàn**, của cơ quan hàng không vũ trụ NASA |
| **Bốc thoát hơi nước $ET_0$** | **Không có** | **Có sẵn ($et0\_fao\_evapotranspiration$)** tính trực tiếp từ mô hình ECMWF / GFS | Có $ET_0$ theo ngày lịch sử |
| **Bức xạ mặt trời ($R_s$)** | Không có (chỉ có % mây che) | **Có sẵn ($shortwave\_radiation\_sum$)** ($MJ/m^2/day$) | **Rất chính xác ($ALLSKY\_SFC\_SW\_DWN$)** hiệu chỉnh vệ tinh |
| **Lượng mưa tích lũy** | 3-giờ riêng lẻ, dễ sót | **Có sẵn ($precipitation\_sum$)** tổng mm/ngày | Có tổng mưa ngày |
| **Dự báo độ sâu đất** | Không có | **Có nhiệt độ và độ ẩm đất 4 tầng** (0-7cm, 7-28cm, 28-100cm, 100-255cm) | Không có độ ẩm tức thời |
| **Độ trễ phản hồi** | ~200 - 400ms | **Rất nhanh (~150 - 300ms)** | Chậm (~1 - 3 giây) |

---

## 4. Kiến nghị Phương án Nâng cấp Weather Tool

### Kiến trúc Weather Tool Đa tầng (Multi-tier Resilient Architecture):
1. **Tầng 1 (Primary for Irrigation): Open-Meteo Agricultural API**
   - URL: `https://api.open-meteo.com/v1/forecast`
   - Tham số truy vấn: `latitude`, `longitude`, `daily=weathercode,temperature_2m_max,temperature_2m_min,precipitation_sum,et0_fao_evapotranspiration,shortwave_radiation_sum,windspeed_10m_max`.
   - Ưu điểm: Đầy đủ các tham số cần thiết cho FAO-56, tính toán $ET_0$ chuẩn quốc tế, không phụ thuộc vào API Key.
2. **Tầng 2 (Secondary Fallback): OpenWeatherMap 2.5 API**
   - Giữ lại làm nguồn dự phòng khi Open-Meteo gặp sự cố mạng hoặc dùng để lấy mô tả thời tiết sinh động (icons, tiếng Việt mô tả mây).
3. **Tầng 3 (Offline / Missing Data Fallback): Standalone FAO-56 Engine**
   - Khi mất kết nối Internet hoàn toàn, sử dụng module `backend/app/irrigation/fao56.py` với dữ liệu cảm biến IoT tại farm hoặc tham số khí hậu lịch sử theo tháng.
4. **Sửa đổi Logic Tổng hợp Forecast:**
   - Đảm bảo tính toán đầy đủ: $T_{min}$, $T_{max}$, $RH_{mean}$, tổng lượng mưa 24h thay vì lấy mẫu 1 điểm duy nhất.
