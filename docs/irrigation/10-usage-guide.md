# Phase 10 – Developer & Operator Usage Guide

**Date:** 2026-10-16  
**Status:** COMPLETED  
**Audience:** Farm Operators, Agronomists, Software Developers, AI Engineers  

---

## 1. Quick Start

### 1.1 Running in CLI Chat (AI Agent Interaction)
You can directly ask the AI Agent in natural Vietnamese or English via `backend/cli_chat.py`:

```bash
python cli_chat.py
```

**Example queries:**
- `"Hôm nay vườn dứa MD2 khu A có cần tưới không?"`
- `"Có cần tưới nước cho dứa hôm nay không?"`
- `"Tư vấn lượng nước tưới cho lô 2"`
- `"Cây dứa có bị thiếu nước không?"`
- `"Kiểm tra cân bằng nước FAO-56 hôm nay"`

**Agent Output Sample:**
```markdown
### 🍍 Khuyến Nghị Tưới Tiêu FAO-56 – Cây Dứa MD2
**Khu vực:** `MD2_ZONE_A` | **Ngày đánh giá:** `2026-10-16`
**Trạng thái quyết định:** 🟢 **CHƯA CẦN TƯỚI (Độ ẩm an toàn)**
**Mức độ khẩn cấp:** `NONE`

**Căn cứ nông học:** Độ ẩm đất vẫn nằm trong vùng nước dễ tiêu (Dr = 10.8 mm < RAW = 22.5 mm). Cây dứa MD2 hấp thụ nước bình thường, không bị stress (Ks = 1.00). Chưa cần tưới.

#### 📊 Bảng Cân Bằng Nước Vùng Rễ (Root-Zone Water Balance)
| Chỉ số FAO-56 | Ký hiệu | Giá trị | Đơn vị | Ý nghĩa nông học |
|---|---|---|---|---|
| Suy giảm nước vùng rễ | **Dr** | `10.8` | mm | Độ thiếu hụt nước hiện tại so với Sức chứa ẩm đồng ruộng |
| Ngưỡng nước dễ tiêu | **RAW** | `22.5` | mm | Giới hạn bắt đầu kích hoạt tưới (p = 0.50) |
| Tổng lượng nước hữu dụng | **TAW** | `45.0` | mm | Tổng dung tích nước cây có thể khai thác |
| Hệ số stress nước | **Ks** | `1.00` | - | 1.0 = Bình thường; < 1.0 = Cây bị ức chế thoát hơi nước |
| Bốc thoát hơi tham chiếu | **ET0** | `4.42` | mm/ngày | Nhu cầu bốc thoát hơi mặt cỏ chuẩn ASCE |
| Nhu cầu nước cây dứa | **ETc** | `1.33` | mm/ngày | Nhu cầu nước sinh lý dứa (CAM metabolism, Kc ~ 0.30 - 0.50) |
| Lượng mưa ngày | **Rain** | `0.0` | mm | Lượng mưa đo được hoặc nạp từ API |

---
⚠️ **Giới hạn khoa học & Nguồn gốc tham số:**
- Nguồn dữ liệu khí tượng: `OPENWEATHERMAP_API`
- Trạng thái hiệu chuẩn tham số MD2: `LITERATURE_REFERENCE`
- **NGUYÊN TẮC AN TOÀN:** Hệ thống là công cụ hỗ trợ ra quyết định (Decision Support Tool). Tuyệt đối **không tự động kích hoạt máy bơm**.
```

---

## 2. Calling via REST API

### 2.1 Analyze Irrigation Need
`POST /api/v1/irrigation/analyze`

**Request Body:**
```json
{
  "plot_id": "MD2_ZONE_01",
  "include_forecast": true,
  "irrigated_area_m2": 1500.0,
  "flow_rate_m3_h": 6.0,
  "simulation_days": 7
}
```

**Response (HTTP 200 OK):**
```json
{
  "plot_id": "MD2_ZONE_01",
  "status": "SUCCESS",
  "calibration_status": "LITERATURE_REFERENCE",
  "data_quality_score": 0.85,
  "recommendation": {
    "decision_status": "IRRIGATION_RECOMMENDED",
    "urgency": "MEDIUM",
    "root_zone_depletion_mm": 23.5,
    "readily_available_water_mm": 22.5,
    "total_available_water_mm": 45.0,
    "water_stress_coefficient_ks": 0.98,
    "irrigation_quantity": {
      "net_depth_mm": 23.5,
      "gross_depth_mm": 27.65,
      "volume_m3": 41.475,
      "duration_minutes": 414.75
    }
  }
}
```

### 2.2 Get MD2 Parameters & Provenance
`GET /api/v1/irrigation/parameters/md2`

Returns complete metadata of crop coefficients, stages, heights, root depths, and references.

---

## 3. Running Programmatically in Python

```python
from datetime import date, timedelta
from app.services.irrigation import (
    FAO56IrrigationService,
    IrrigationDecisionService,
    WeatherInputDataset,
    DailyWeatherRecord,
    IrrigationSystemParameters,
    get_default_md2_parameters,
)

# 1. Setup services
calc_service = FAO56IrrigationService()
decision_service = IrrigationDecisionService()

# 2. Build weather dataset
today = date.today()
records = [
    DailyWeatherRecord(
        date=today - timedelta(days=i),
        tmax_c=33.0,
        tmin_c=24.5,
        rhmean_pct=75.0,
        wind_speed_m_s=2.0,
        rain_mm=0.0
    )
    for i in range(7, 0, -1)
]
dataset = WeatherInputDataset(latitude=10.82, records=records)

# 3. Calculate water balance
crop_params, soil_params = get_default_md2_parameters()
fao_output = calc_service.calculate(dataset, crop_params, soil_params)

# 4. Evaluate decision
system_params = IrrigationSystemParameters(irrigated_area_m2=1000.0, flow_rate_m3_per_hour=5.0)
recommendation = decision_service.evaluate(fao_output, system_params=system_params)

print("Decision:", recommendation.decision_status.value)
print("Depletion (Dr):", recommendation.root_zone_depletion_mm, "mm")
print("RAW threshold:", recommendation.readily_available_water_mm, "mm")
if recommendation.irrigation_quantity:
    print("Recommended gross depth:", recommendation.irrigation_quantity.gross_depth_mm, "mm")
    print("Estimated duration:", recommendation.irrigation_quantity.duration_minutes, "minutes")
```

---

## 4. Running the Test Suite

```bash
cd backend
pytest tests/test_irrigation.py -v
```
All 18 tests will verify the formulas, provenance, calculations, decisions, tool executions, and intent routing.
