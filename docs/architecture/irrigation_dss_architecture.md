# THIẾT KẾ KIẾN TRÚC HỆ THỐNG HỖ TRỢ RA QUYẾT ĐỊNH TƯỚI (IRRIGATION DSS) CHO DỨA MD2
**Dự án:** Smart Farm AIoT — Quản trị Canh tác Dứa MD2  
**Mục tiêu:** Tích hợp Cảm biến IoT + Dự báo Thời tiết + Mô hình FAO-56 + AI Agent + Cơ chế Duyệt Human-in-the-Loop  
**Ngày lập:** Tháng 10/2026  

---

## 1. Sơ đồ Kiến trúc Tổng thể Hệ sinh thái Thủy nông Thông minh

Hệ thống được tổ chức thành 6 tầng chức năng khép kín nhưng tuân thủ nghiêm ngặt ranh giới an toàn:

```
[ TẦNG 1: THU THẬP THỰC ĐỊA (IoT FIELD LAYER) ]
  ├── Cảm biến Độ ẩm đất tầng rễ (15cm & 30cm - FDR)
  ├── Cảm biến Nhiệt độ đất
  └── Thước đo mưa tự động (Tipping Bucket)
          │ (MQTT qua LoRaWAN / 4G NB-IoT)
          ▼
[ TẦNG 2: THỜI TIẾT KHÍ TƯỢNG (METEOROLOGICAL LAYER) ]
  ├── Open-Meteo Agricultural API (Bức xạ mặt trời Rs, ET0 tham chiếu, Gió u2)
  └── Dự báo Mưa 7 ngày tới (Precipitation Forecast)
          │
          ▼
[ TẦNG 3: ĐỘNG CƠ TÍNH TOÁN KHOA HỌC (SCIENTIFIC ENGINE - fao56.py) ]
  ├── FAO-56 Penman-Monteith Calculator (Kiểm chứng đầu vào)
  ├── Bộ hiệu chỉnh Hệ số Cây trồng MD2 (Kc CAM & Màng phủ)
  ├── Mô hình Cân bằng Ẩm Vùng rễ (Dr, TAW, RAW)
  └── Phân loại Độ tin cậy (VALIDATED / ESTIMATED / ASSUMPTION)
          │
          ▼
[ TẦNG 4: TRÍ TUỆ NHÂN TẠO HỖ TRỢ QUYẾT ĐỊNH (AI AGENT REASONING) ]
  ├── Farm Agent (Tích hợp RAG Nông học & Lịch sử nông trại)
  ├── Kiểm tra Khóa an toàn Ngập úng (Waterlogging Circuit Breaker)
  └── Soạn thảo Báo cáo Khuyến nghị (Recommendation Card)
          │
          ▼
[ TẦNG 5: TRẠM KIỂM SOÁT CON NGƯỜI (HUMAN-IN-THE-LOOP GATEWAY) ]
  ├── Dashboard Web / Ứng dụng Di động / Bot Telegram Quản lý Farm
  └── [NÚT PHÊ DUYỆT (APPROVE)] / [NÚT BÁC BỎ (REJECT)]
          │ (Chỉ khi được Kỹ sư bấm PHÊ DUYỆT)
          ▼
[ TẦNG 6: THỰC THI PHẦN CỨNG (ACTUATION LAYER) ]
  └── Bộ điều khiển ESP32 / PLC kích hoạt Rơ-le Van từ Tưới nhỏ giọt
```

---

## 2. Các Khóa An toàn Bắt buộc (Safety Circuit Breakers)

Để bảo vệ vườn dứa MD2 khỏi nguy cơ thối rễ/thối nõn do nấm *Phytophthora*, hệ thống cài đặt sẵn 4 khóa bảo vệ phần mềm độc lập:

1. **Khóa Chống Ngập Úng (Waterlogging Lockout):**
   - Nếu độ ẩm đất đo được tại rễ $\theta \ge \theta_{FC}$ (Dung tích đồng ruộng) hoặc độ suy kiệt $D_r \le 0$:
   - **HÀNH ĐỘNG:** Khóa toàn bộ lệnh tưới, đổi trạng thái sang `WATERLOGGED_ALERT`, gửi thông báo cảnh báo úng nước và khuyến nghị kiểm tra rãnh thoát nước.
2. **Khóa Dự báo Thời tiết Mưa Lớn (Rain Inhibit Lockout):**
   - Nếu dự báo thời tiết trong 24-48 giờ tới có lượng mưa $P_{forecast} \ge 15\text{ mm}$:
   - **HÀNH ĐỘNG:** Tự động hủy khuyến nghị tưới định kỳ nhằm tận dụng nguồn nước mưa tự nhiên và tránh làm đất bị sũng nước.
3. **Giới hạn Lượng Tưới Tối đa (Maximum Water Cap):**
   - Lượng nước tưới khuyến nghị cho một chu kỳ $I_{rec}$ tuyệt đối không vượt quá $RAW$ ($I_{rec} \le RAW \approx 15 - 25\text{ mm}$).
   - Ngăn chặn lỗi phần mềm gửi lệnh tưới kéo dài hàng giờ làm trôi dinh dưỡng và ngạt rễ dứa.
4. **Khóa Lỗi Cảm biến (Sensor Sanity Interlock):**
   - Nếu cảm biến báo độ ẩm $0\%$ (đứt dây) hoặc $100\%$ kéo dài bất thường:
   - **HÀNH ĐỘNG:** Đánh dấu dữ liệu là `DATA_GAP`, cách ly cảm biến lỗi, chuyển sang tính toán dự phòng theo cân bằng nước khí tượng và thông báo cho kỹ thuật viên bảo trì.

---

## 3. Cấu trúc Báo cáo Khuyến nghị (Recommendation Card) Trình Kỹ sư Phê duyệt

Khi hệ thống phát hiện đến chu kỳ cần tưới, AI Farm Agent sẽ khởi tạo một bản ghi đề xuất dạng cấu trúc (JSON & Markdown) gửi đến giao diện của Kỹ sư trưởng Nông trại:

```json
{
  "recommendation_id": "IRR-20261014-FARM01-ZONEA",
  "zone_id": "Lô dứa MD2 - Khu A (DAP: 180 ngày)",
  "growth_stage": "Giai đoạn Phát triển Sinh dưỡng (Kc = 0.35)",
  "current_depletion_mm": 25.4,
  "raw_threshold_mm": 24.0,
  "status": "APPROACHING_STRESS",
  "confidence_level": "ASSUMPTION (Kc FAO + Open-Meteo)",
  "recommended_action": "Tưới nhỏ giọt bổ sung bù ẩm",
  "recommended_amount_mm": 25.0,
  "equivalent_duration_minutes": 45,
  "forecast_rain_24h_mm": 0.0,
  "justification": "Độ suy kiệt vùng rễ đã vượt ngưỡng RAW (25.4mm >= 24.0mm). Thời tiết 2 ngày tới nắng gắt, không mưa. Cần bổ sung nước để đưa độ ẩm về dung tích đồng ruộng.",
  "approval_status": "PENDING_HUMAN_APPROVAL",
  "actions_available": ["APPROVE_AND_EXECUTE", "REJECT", "MODIFY_DURATION"]
}
```

---

## 4. Ma trận Phân quyền và Trách nhiệm (RACI Matrix)

| Tác vụ | AI Agent | FAO-56 Engine | Kỹ sư Nông học | Hệ thống Bơm IoT |
| :--- | :---: | :---: | :---: | :---: |
| **Thu thập dữ liệu cảm biến & thời tiết** | I (Informed) | C (Consulted) | I (Informed) | **R (Responsible)** |
| **Tính toán cân bằng ẩm $D_r, TAW, RAW$** | I (Informed) | **R (Responsible)** | I (Informed) | - |
| **Đánh giá rủi ro ngập úng & sâu bệnh** | **R (Responsible)** | C (Consulted) | A (Accountable) | - |
| **Ra quyết định tưới (Phê duyệt lệnh)** | - | - | **A / R (Chịu trách nhiệm tối cao)** | - |
| **Thực hiện đóng mở van từ thủy lực** | - | - | I (Informed) | **R (Responsible)** |
