# 05. Kiến Trúc Nông Học FAO-56, Chẩn Đoán Bệnh & VietGAP

## 1. Động cơ Tưới tiêu FAO-56 (`backend/app/services/irrigation/`)

Hệ thống tách biệt hoàn toàn tính toán khoa học khỏi suy luận LLM:

### 1.1 Tham số Dứa MD2 (`crop_parameters.py`)
- Dứa MD2 (*Ananas comosus* cv. 'MD2') có sinh lý quang hợp **CAM**, sử dụng hệ số cây trồng theo **FAO-56 Bảng 12** (Allen et al., 1998):
  - $K_{cm,\text{ini}} = 0.50$
  - $K_{cm,\text{mid}} = 0.30$
  - $K_{cm,\text{end}} = 0.30$
- Mọi tham số đều gắn siêu dữ liệu nguồn gốc (`CalibrationStatus`: `LITERATURE_REFERENCE`, `ASSUMED`, `FIELD_MEASURED`, `CALIBRATED`, `VALIDATED` và `DataSourceType`).

### 1.2 Tính toán Cân bằng nước (`fao56_service.py` & `decision_service.py`)
- **`FAO56IrrigationService`**: Bọc thư viện `pyfao56==1.4.3` để tính:
  - Bốc thoát hơi nước tham chiếu $ET_0$ (ASCE Standardized / Penman-Monteith).
  - Bốc thoát hơi nước cây trồng $ET_c$, bốc thoát hơi nước thực tế $ET_a$ và độ cạn kiệt ẩm vùng rễ $D_r$.
- **`IrrigationDecisionService`**: Kết hợp đầu ra từ `FAO56IrrigationService`, số đo độ ẩm đất thực địa (`SensorObservationInput`) và dự báo mưa (`ForecastRainfallInput`) để đưa ra trạng thái quyết định (`DecisionStatus`: `NO_IRRIGATION_NEEDED`, `IRRIGATION_RECOMMENDED`, `POSSIBLE_WATER_STRESS`, `POSSIBLE_EXCESS_WATER`, `SENSOR_CONFLICT`, `INSUFFICIENT_DATA`) kèm lượng nước tưới khuyến nghị (net/gross depth mm, lít/$m^3$). Dịch vụ này **chỉ khuyến cáo**, không tự động kích hoạt phần cứng.

## 2. Dịch vụ Khí tượng (`backend/app/services/weather/`)

- Sử dụng **`OpenMeteoProvider`** (`open_meteo.py`) lấy dữ liệu nhiệt độ min/max, độ ẩm, tốc độ gió, bức xạ mặt trời (phục vụ FAO-56), lượng mưa quá khứ (`past_days`) và dự báo nhiều ngày (`forecast_days`) theo tọa độ GPS của từng trang trại (`Farm.latitude`, `Farm.longitude`).
- **`WeatherService`** (`service.py`) cache dữ liệu theo ngày và `farm_id` trong bảng `weather_cache` với `CACHE_TTL_MINUTES = 15`.

## 3. Chẩn đoán Bệnh Lá Dứa (`backend/app/services/edge_impulse_client.py`)

- Tích hợp qua HTTP tới container **`pineapple-disease-inference`** (`EDGE_IMPULSE_INFERENCE_URL=http://pineapple-disease-inference:1337`).
- Phân loại 4 lớp bệnh chuẩn cho cây dứa:
  1. `Fusarium`
  2. `Healthy`
  3. `Leaf Blight`
  4. `Mealybug Wilt`
- **`EdgeImpulseInferenceClient`**: Chuẩn hóa đầu vào ảnh, đo độ trễ inference và kiểm tra ngưỡng bất định (`UNCERTAINTY_CONFIDENCE_THRESHOLD = 0.60`, `UNCERTAINTY_MARGIN_THRESHOLD = 0.15`) để đánh dấu `is_uncertain` kèm lý do nếu mô hình không chắc chắn.

## 4. VietGAP Phụ lục C, Báo cáo & Truy xuất Nguồn gốc

- **VietGAP Annex C (TCVN 11892-1:2026)** (`api/v1/vietgap.py`, `services/vietgap_service.py`, `services/vietgap_validator.py`, `models/vietgap.py`):
  - Quản lý 4 biểu mẫu chuẩn:
    - **C.1**: Đánh giá vùng trồng & điều kiện sản xuất (`VietGAPC1Assessment`).
    - **C.2**: Nhật ký sử dụng vật tư đầu vào: giống, phân bón, thuốc BVTV (`VietGAPC2InputMaterial`).
    - **C.3**: Nhật ký sản xuất, thu hoạch & tiêu thụ (`VietGAPC3ProductionSales`).
    - **C.4**: Kiểm soát mối nguy & ô nhiễm (`VietGAPC4Contamination`).
  - Hỗ trợ kiểm tra mức độ hoàn thiện hồ sơ (`VietGAPCompletenessSummary`) và xuất PDF/Excel.
- **Lô thu hoạch & QR Truy xuất (`api/v1/batch.py`, `models/batch.py`, `PublicTraceability.jsx`)**:
  - Quản lý `FarmBatch` và `BatchTimelineEvent`, sinh mã QR (`qrcode[pil]`) cho phép người tiêu dùng quét xem thông tin truy xuất công khai tại route `/traceability`.
- **Báo cáo Định kỳ (`api/v1/reports.py`, `services/report_service.py`, `report_catalog_service.py`)**:
  - Hỗ trợ lập lịch xuất báo cáo (`ReportSchedule`, `ReportScheduleExecution`) và xuất file PDF (`reportlab`) / Excel (`openpyxl`).

## 5. Tương tác Giọng nói (`api/v1/speech.py`, `services/speech_provider.py`, `speech_evaluator.py`)

- Hỗ trợ cấu hình Speech-to-Text (STT) và Text-to-Speech (TTS) tiếng Việt (`vi-VN`) qua các provider `browser`, `azure` (`vi-VN-HoaiMyNeural`, `vi-VN-NamMinhNeural`), và `local`.

