# 02. Kiến Trúc IoT, Firmware STM32 & Điều Khiển An Toàn

## 1. Firmware Nhúng (`firmware/stm32/BANCHINH/Core/Src/main.c`)

Thiết bị thực địa dùng vi điều khiển **STM32F103** (C/HAL) kết hợp mô-đun 4G **SIM7670C** giao tiếp qua `UART3` (PB10/PB11):

- **Thu thập cảm biến**:
  - **Cảm biến đất 9-in-1 (Modbus RTU / RS485, Slave ID `0x02`)**: Đọc 9 thanh ghi (`moisture`, `temperature`, `conductivity`, `pH`, `nitrogen`, `phosphorus`, `potassium`, `salinity`, `TDS`).
  - **Cảm biến môi trường SHT30 (I2C1)**: Đọc nhiệt độ không khí (`sht_temp`) và độ ẩm không khí (`sht_hum`).
- **Truyền thông MQTT với ThingsBoard (`tcp://eu.thingsboard.cloud:1883`)**:
  - Publish dữ liệu JSON lên `v1/devices/me/telemetry`.
  - Subscribe hai kênh nhận lệnh: `v1/devices/me/attributes` (Shared Attributes) và `v1/devices/me/rpc/request/+` (RPC).
  - Chủ động gửi `v1/devices/me/attributes/request/1` (`{"sharedKeys":"pump"}`) qua `Poll_TB_Pump_State()` để đồng bộ trạng thái bơm phòng trường hợp mất gói RPC.
  - Hàm `Process_Downlink_Payload()` phân tích linh hoạt nhiều định dạng payload (`"pump":1/0/true/false`, `"pump_status":true/false`, `"value":true/false`, `"params":true/false`, `"setValue"`, `"setPump"`).
- **Điều khiển phần cứng tại chỗ**:
  - Điều khiển relay bơm qua `GPIOA` (`GPIO_PIN_1`, `GPIO_PIN_2`).
  - Hỗ trợ nút nhấn vật lý trên chân `PA0` kèm `btn_override_until` (grace period 30s tạm bỏ qua polling attribute sau khi bấm nút vật lý để tránh ghi đè ngược).

## 2. Pipeline Đồng bộ & Phân tích Telemetry

### 2.1 Truy vấn Lịch sử & Hợp nhất Đa trạm (`backend/app/services/telemetry_service.py`)
Endpoint `GET /api/v1/hardware/history` gọi `get_hardware_history(...)`:
1. Lấy token ThingsBoard qua `get_tb_token()` (`backend/app/core/tb_auth.py`, cache 10 phút).
2. Xác định danh sách thiết bị thuộc trang trại trong bảng `devices` (hỗ trợ lọc theo `device_id` UUID, `tb_device_id`, tên trạm hoặc fallback `settings.thingsboard_device_id`).
3. Truy vấn `GET /api/plugins/telemetry/DEVICE/{tb_id}/values/timeseries` trong cửa sổ `[from, to]`. Nếu cửa sổ thời gian trống, tự động fallback lấy các điểm dữ liệu gần nhất hiện có trên ThingsBoard.
4. Chuẩn hóa alias trường đo (`SENSOR_ALIASES`: ví dụ `sht_temp`/`temperature`, `moisture`/`soil_moisture`, `conductivity`/`ec`, `pump`/`pump_status`/`setValue`), dùng `_parse_pump_value()` để chuẩn hóa trạng thái bơm về `1.0`/`0.0`, và áp dụng **Forward-Fill (LOCF)** theo trục thời gian để tránh đứt gãy biểu đồ đa trạm.
5. Tính **Pump Runtime Analytics** (`compute_pump_runtime_analytics`):
   - Tích phân thời gian bật (`ON`) theo khoảng timestamp thực tế (không đếm mẫu):
     $$\text{Runtime Ratio (\%)} = \frac{\text{ON Duration}}{\text{Observation Window Duration}} \times 100$$
   - Trả về `current_status` (`ON`, `OFF`, `STALE` nếu điểm cuối quá 15 phút, hoặc `UNKNOWN`), `last_known_state`, `runtime_ratio_pct` và `timeline`.
6. Trả về danh sách `devices` kèm metadata (`id`, `name`, `tb_id`, `device_type`, `has_pump`, `latest_ts`, `is_online`) giúp Dashboard xác định chính xác trạm đang online và có bơm.

### 2.2 Background Workers (`backend/app/workers/sensor_workers.py` & `thingsboard_snapshot.py`)
- `fetch_and_broadcast_live_data()`: Polling ThingsBoard mỗi 30 giây và phát broadcast WebSocket `NEW_SENSOR_DATA`.
- `monitor_pump_state_rapidly()`: Polling nhanh `pump,pump_status` mỗi 3 giây trên toàn bộ ThingsBoard device ID; khi phát hiện thay đổi phần cứng thực tế (`observed`), phát WebSocket event và đồng bộ ngược lên `SHARED_SCOPE` để firmware/dashboard nhất quán.
- `ThingsBoardSnapshotService`: Định kỳ ghi snapshot telemetry JSON vào `TELEMETRY_SNAPSHOT_DIR` phục vụ đối chiếu RAG.

## 3. Pipeline Điều khiển Thiết bị Zero-Trust

Mọi lệnh điều khiển máy bơm (`POST /api/v1/devices/pump` từ Dashboard hoặc qua AI Agent tool `device.control`) đều đi qua `DeviceCommandService.execute_pump_command` (`backend/app/services/device_command_service.py`):

```mermaid
sequenceDiagram
    participant U as Người dùng / AI Agent
    participant API as FastAPI /devices/pump
    participant AC as action_confirmation.py
    participant SI as IoTSafetyInterlock
    participant TB as ThingsBoard Cloud
    participant MCU as STM32 + Relay

    U->>API: 1. POST {enabled: true, device_id, tb_device_id, manual_override}
    API->>API: Kiểm tra Auth + RBAC (device.control) + require_farm_access
    API->>AC: Tạo token xác nhận 2 bước (TTL 5 phút)
    API-->>U: {status: "pending_confirmation", action_id}
    U->>API: 2. POST {..., action_id}
    API->>AC: validate_and_consume_action (Single-use + Anti-replay + Binding)
    alt manual_override == false
        API->>SI: evaluate_control_request(soil_moisture_pct, forecast_rain_mm)
        SI-->>API: Chặn nếu thiếu dữ liệu, ẩm >= 38% hoặc mưa >= 15mm
    end
    API->>TB: POST timeseries/ANY + POST SHARED_SCOPE + POST rpc/oneway
    TB-->>MCU: MQTT Attributes / RPC downlink
    API-->>U: {status: "transport_accepted", execution_state: "acknowledged", observed: null}
```

### Các lớp bảo vệ cốt lõi
1. **Phân quyền & Phạm vi Farm**: Chỉ `ADMIN`, `FARM_MANAGER`, `FARMER` có quyền `device.control`. `require_farm_access` kiểm tra quyền theo `user.farm_id` và `FarmAssignmentRepository` cho manager quản lý nhiều farm.
2. **Xác nhận 2 bước (`backend/app/core/action_confirmation.py`)**:
   - Token `action_id` ràng buộc `user_id`, `farm_id`, `device_id`, `action` và `SHA-256(arguments)`.
   - Tiêu thụ nguyên tử một lần (`PENDING -> CONSUMED`), chặn replay, chặn token đã bị `DECLINED` hoặc hết hạn (`EXPIRED`, TTL 5 phút).
3. **Khóa Liên động Nông học (`backend/app/guardrails/iot_safety_interlock.py`)**:
   - **Fail-closed**: Chặn bật bơm nếu thiếu `soil_moisture_pct`, giá trị `NaN`/`Infinity`, hoặc ngoài `[0, 100]`.
   - **Ngưỡng bão hòa đất (`HIGH_SOIL_MOISTURE_THRESHOLD = 38.0%`)**: Ngăn úng rễ dứa MD2 (*Phytophthora*).
   - **Ngưỡng mưa dự báo (`RAIN_LOCKOUT_MM = 15.0 mm`)**: Hoãn tưới khi sắp mưa lớn.
4. **Điều khiển Thủ công trên Dashboard (`frontend/src/components/FarmMonitoringDashboard.jsx`)**:
   - Chọn trạm điều khiển ưu tiên theo trạm đang lọc (`selectedDeviceId`), sau đó đến thiết bị loại `actuator`/`pump` hoặc thiết bị `has_pump` đang online mới nhất; truyền đồng thời `device_id` và `tb_device_id`.
   - Hiển thị 2 nút **BẬT MÁY BƠM** và **TẮT MÁY BƠM** độc lập (gửi `manual_override: true`), không bị khóa cứng khi trạng thái `STALE` hoặc độ ẩm cao (chỉ hiển thị cảnh báo khuyến cáo).
   - Ở tầng `_dispatch_rpc`, hệ thống kiểm tra HTTP status từ ThingsBoard (tự refresh token nếu `401`) và trả lỗi `502 Bad Gateway` nếu cả `SHARED_SCOPE` và `oneway` RPC đều thất bại.

