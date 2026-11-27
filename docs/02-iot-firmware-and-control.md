# 02. Phần Cứng, Firmware STM32 & Điều Khiển An Toàn (Hardware, Firmware & Zero-Trust Control)

## 1. Kiến Trúc Phần Cứng Trạm Thực Địa (Hardware Architecture)

Trạm quan trắc và điều khiển tại vườn dứa MD2 được thiết kế hướng công nghiệp, chịu được điều kiện nhiệt ẩm ngoài trời và truyền dữ liệu qua mạng di động 4G:

### 1.1. Danh mục Linh kiện Phần cứng
- **Vi điều khiển trung tâm (MCU)**: `STM32F103C8T6` (ARM Cortex-M3 32-bit, 72 MHz, 64 KB Flash, 20 KB RAM).
- **Cảm biến đất công nghiệp 9-in-1 (RS485 Modbus RTU)**:
  - Kết nối qua mạch giao tiếp `RS485-to-TTL` vào cổng `USART1` (`PA9/PA10`), tốc độ `9600 bps, 8N1`, địa chỉ Slave `0x02`.
  - Đo đồng thời 9 đại lượng vùng rễ (độ sâu 15–30 cm): Độ ẩm đất (`Moisture %`), Nhiệt độ đất (`Soil Temp °C`), Độ dẫn điện (`EC µS/cm`), Độ pH (`pH`), Đạm (`N mg/kg`), Lân (`P mg/kg`), Kali (`K mg/kg`), Độ mặn (`Salinity mg/L`), Tổng chất rắn hòa tan (`TDS mg/L`).
- **Cảm biến vi khí hậu không khí `SHT30` (I2C1)**:
  - Kết nối vào bus `I2C1` (`PB6/PB7`), địa chỉ `0x44` (`0x88` 8-bit), đo Nhiệt độ không khí (`sht_temp °C`) và Độ ẩm không khí (`sht_hum %RH`).
- **Module truyền thông 4G LTE `SIM7670C` (USART3)**:
  - Kết nối vào cổng `USART3` (`PB10/PB11`), tốc độ `115200 bps`, hỗ trợ tập lệnh `AT+CMQTT*` kết nối trực tiếp tới broker `tcp://eu.thingsboard.cloud:1883`.
- **Khối chấp hành Máy bơm & Nút nhấn Cơ học**:
  - **Relay Bơm (`PA1`, `PA2`)**: Xuất mức logic `HIGH` để kích đóng rơ-le khởi động từ máy bơm tưới.
  - **Nút nhấn cơ học tại chỗ (`PA0`)**: Cấu hình `Input Pull-Up`, cho phép bật/tắt máy bơm trực tiếp tại tủ điện ngoài đồng.

### 1.2. Bảng Đấu Nối Chân Vi Điều Khiển (STM32F103C8T6 Pinout)

| Khối Chức năng | Chân STM32 | Kết nối Ngoại vi | Cấu hình Phần cứng |
| :--- | :---: | :--- | :--- |
| **Modbus RS485 TX** | `PA9` (`USART1_TX`) | `DI / TX` (Module RS485) | `9600 bps, 8N1` — Phát lệnh đọc 9 thanh ghi đất |
| **Modbus RS485 RX** | `PA10` (`USART1_RX`) | `RO / RX` (Module RS485) | `9600 bps, 8N1` — Nhận 23 bytes phản hồi + kiểm tra CRC16 |
| **4G SIM7670C TX** | `PB10` (`USART3_TX`) | `RXD` (SIM7670C) | `115200 bps, 8N1` — Gửi lệnh AT MQTT Publish/Subscribe |
| **4G SIM7670C RX** | `PB11` (`USART3_RX`) | `TXD` (SIM7670C) | `115200 bps, 8N1` — Nhận gói tin RPC & Shared Attributes |
| **SHT30 Clock** | `PB6` (`I2C1_SCL`) | `SCL` (Cảm biến SHT30) | `100 kHz I2C` — Xung đồng hồ I2C |
| **SHT30 Data** | `PB7` (`I2C1_SDA`) | `SDA` (Cảm biến SHT30) | `100 kHz I2C` — Dữ liệu nhiệt ẩm không khí (`0x44 << 1`) |
| **Hardware Button** | `PA0` (`GPIO_Input`) | Nút nhấn cơ học (GND) | `Pull-Up` — Nhấn mức `LOW` đảo trạng thái máy bơm |
| **Pump Relay 1 & 2** | `PA1`, `PA2` (`GPIO_Output`) | `IN1`, `IN2` (Module Relay) | `Push-Pull` — Kích hoạt đồng thời 2 kênh rơ-le máy bơm |

---

## 2. Kiến Trúc Firmware Nhúng (`firmware/stm32/BANCHINH/Core/Src/main.c`)

1. **Giải mã Cảm biến Đất 9-in-1 & Kiểm tra Toàn vẹn CRC-16 (`Read_Soil_Sensor`)**:
   - Truyền khung Modbus RTU 8 bytes `{0x02, 0x03, 0x00, 0x00, 0x00, 0x09, 0x85, 0xF9}`.
   - Nhận 23 bytes phản hồi, kiểm tra `rx_buf[0] == 0x02`, `rx_buf[1] == 0x03`, `rx_buf[2] == 18` và đối chiếu `Modbus_CRC16(rx_buf, 21)`. Nếu CRC sai, firmware tự động loại bỏ gói nhiễu để không gửi dữ liệu rác lên mây.
2. **Đọc Cảm biến SHT30 (`Read_SHT30`)**:
   - Phát lệnh đo `{0x2C, 0x06}` (High Repeatability), đọc 6 bytes và tính nhiệt độ/độ ẩm chính xác tới 0.1°C / 0.1%RH.
3. **Đồng bộ Máy bơm 2 Chiều & Chống Xung đột Lệnh (`Set_Pump_State` & `Smart_Delay`)**:
   - **Chiều từ Ruộng lên Mây (Uplink)**: Khi nông dân nhấn nút `PA0` (chống dội phím 25ms), STM32 lập tức đảo trạng thái `PA1`/`PA2`, đặt `btn_override_until = HAL_GetTick() + 30000` (khóa tạm 30 giây không nhận giá trị cũ từ polling) và đẩy ngay `{"pump": 1|0}` lên topic `v1/devices/me/telemetry`.
   - **Chiều từ Web App / AI Agent xuống Ruộng (Downlink)**: Firmware đăng ký lắng nghe cả `v1/devices/me/attributes` và `v1/devices/me/rpc/request/+`, đồng thời chủ động gọi `Poll_TB_Pump_State()` (`v1/devices/me/attributes/request/1` với `{"sharedKeys":"pump"}`). Hàm `Process_Downlink_Payload()` phân tích mọi biến thể JSON (`"pump":1/true`, `"pump_status":true`, `"setValue"`, `"setPump"`) để đóng/ngắt rơ-le tức thì.

---

## 3. Pipeline Đồng Bộ, Ghi Log Vi Khí Hậu & Hiển Thị Web App (`telemetry_service.py`)

### 3.1. Đồng bộ 2 Chiều ThingsBoard $\leftrightarrow$ PostgreSQL `public.telemetry`
Khi gọi `GET /api/v1/hardware/history` hoặc qua worker nền `sensor_workers.py`:
1. Truy vấn chuỗi thời gian từ ThingsBoard Cloud cho các thiết bị thuộc trang trại (`DATA`, `SENSOR_2`, `PUMP_01`).
2. Chuẩn hóa tên trường cảm biến (`SENSOR_ALIASES`), áp dụng thuật toán **Forward-Fill (LOCF - Last Observation Carried Forward)** theo trục thời gian để bù khuyết các thời điểm cảm biến gửi lệch nhịp.
3. Gọi `_sync_telemetry_to_postgres()` để **ghi log bền vững toàn bộ bản ghi vi khí hậu vào bảng `public.telemetry`** trong PostgreSQL. Nếu ThingsBoard Cloud mất kết nối, hàm `_fallback_postgres_history()` tự động cung cấp dữ liệu lịch sử từ PostgreSQL.
4. Tính toán **Pump Runtime Analytics (`compute_pump_runtime_analytics`)** bằng tích phân khoảng thời gian timestamp thực tế:
   $$\text{Runtime Ratio (\%)} = \frac{\text{ON Duration (s)}}{\text{Valid Observation Duration (s)}} \times 100\%$$

### 3.2. Hiển thị Nhật ký Ghi Log Vi Khí Hậu trên Web App (`FarmMonitoringDashboard.jsx` — Mục B7)
Trên trang `/app/dashboard`, phân mục **B7: Nhật ký Ghi Log Dữ liệu Vi khí hậu & Quan trắc IoT** hiển thị trực tiếp bảng danh sách các bản ghi log từ `public.telemetry` & ThingsBoard với:
- Dấu thời gian chi tiết (`dd-MM-yyyy HH:mm:ss`), tên trạm quan trắc, và 10 cột thông số (*T-Không khí, Ẩm KK, T-Đất vùng rễ, Ẩm đất, pH, EC, N-P-K, Trạng thái Bơm*).
- Tự động đánh giá ngưỡng sinh học dứa MD2 (*`Tối ưu (MD2)`*, *`Khóa an toàn (Ẩm ≥38%)`*, *`Cảnh báo ngưỡng`*, *`Bình thường`*).
- Bộ lọc theo trạng thái, tìm kiếm theo giờ/trạm, phân trang và nút **Xuất CSV (UTF-8 BOM)**.

---

## 4. Pipeline Điều Khiển Máy Bơm Zero-Trust (`DeviceCommandService` & `IoTSafetyInterlock`)

```mermaid
sequenceDiagram
    participant U as Người dùng / AI Agent
    participant API as FastAPI /devices/pump
    participant AC as action_confirmation.py
    participant SI as IoTSafetyInterlock
    participant TB as ThingsBoard Cloud
    participant MCU as STM32F103 + Relay Bơm

    U->>API: 1. Yêu cầu BẬT/TẮT bơm (device.control / POST /devices/pump)
    API->>API: Kiểm tra JWT + 5-Role RBAC (device.control) + require_farm_access
    API->>AC: Phát hành token xác nhận 1 lần action_id (TTL 5 phút)
    API-->>U: Trả về {status: "pending_confirmation", action_id}
    U->>API: 2. Xác nhận thực thi kèm action_id (Nút bấm UI hoặc Giọng nói Live Voice)
    API->>AC: validate_and_consume_action (Chống replay & kiểm tra SHA-256 args)
    alt Lệnh từ AI Agent / Tự động (manual_override == false)
        API->>SI: evaluate_control_request(soil_moisture_pct, forecast_rain_mm)
        SI-->>API: Chặn cứng nếu thiếu số đo, Độ ẩm đất >= 38.0% hoặc Mưa dự báo >= 15.0mm
    end
    API->>TB: Đồng bộ 3 kênh: timeseries/ANY + SHARED_SCOPE + RPC oneway
    TB-->>MCU: Bản tin MQTT Downlink
    MCU-->>TB: Đóng/ngắt Relay PA1/PA2 & gửi Telemetry ACK {"pump": 1|0}
    API-->>U: {status: "transport_accepted", execution_state: "acknowledged"}
```
