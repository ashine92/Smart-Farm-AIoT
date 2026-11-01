# BÁO CÁO TÍCH HỢP HỆ THỐNG CÓ CHỌN LỌC
## TÍCH HỢP THINGSBOARD TELEMETRY, MULTI-STATION MONITORING & PUMP CONTROL PIPELINE
### ĐỀ TÀI: NGHIÊN CỨU VÀ PHÁT TRIỂN HỆ THỐNG AIoT TÍCH HỢP AI AGENT HỖ TRỢ RA QUYẾT ĐỊNH TRONG QUẢN LÝ CANH TÁC

---

## 1. TÓM TẮT ĐIỀU HÀNH (EXECUTIVE SUMMARY)

### 1.1. Bối cảnh và Mục tiêu
Hệ thống **Farm AIoT** hướng tới việc tự động hóa giám sát nông nghiệp thông minh và hỗ trợ ra quyết định nông học chuyên sâu cho cây dứa MD2. Trước khi tiến hành tích hợp, repository tồn tại hai nhánh mã nguồn riêng biệt:
- **`master` (Commit `b4319c5`)**: Nhánh cơ sở, lưu trữ toàn bộ hệ sinh thái cốt lõi gồm: Evaluation Framework v2.2 (với 80 test cases độc lập đạt 100% PASS), Knowledge Base Auto-Sync & BGE-M3 Embedder, kiến trúc Multi-Agent RAG (FAO-56 Water Balance, Soil Chemistry, Agronomy RAG), cơ chế bảo vệ Zero-Trust Guardrails (RBAC, Multi-tenant Isolation, Two-step Human Confirmation Token, Agronomic Safety Interlocks).
- **`30-10-thoa-update` (Commit `37fc36d`)**: Nhánh tính năng do Developer B phát triển, tập trung vào việc hiện đại hóa dashboard cảm biến ThingsBoard (hỗ trợ nhiều trạm quan trắc SHT30, cảm biến NPK, độ mặn, nhiệt độ đất), bổ sung cơ chế forward-fill telemetry, và giao diện điều khiển máy bơm qua ThingsBoard RPC.

**Mục tiêu tích hợp:** Thực hiện **Selective Integration** (tích hợp có chọn lọc) nhằm tiếp nhận các cải tiến telemetry và điều khiển thiết bị của nhánh `30-10-thoa-update`, đồng thời **bảo toàn tuyệt đối** kiến trúc an ninh, pipeline bảo vệ cây trồng, framework đánh giá khoa học và tính toàn vẹn của cơ sở dữ liệu trên `master`.

### 1.2. Nhánh làm việc và Trạng thái hoàn thành
- **Nhánh tích hợp chuyên dụng:** `integration/thingsboard-telemetry-pump`.
- **Commit tích hợp:** `2787d43 feat(iot): selectively integrate ThingsBoard telemetry, multi-station dashboard & pump control`.
- **Trạng thái tuân thủ:**
  - Tuyệt đối **không merge toàn bộ nhánh** `30-10-thoa-update`.
  - Tuyệt đối **không push trực tiếp lên remote repository** và **không merge vào `master`** trước khi nghiệm thu.
  - Loại bỏ hoàn toàn các file build artifact nhị phân của firmware (`firmware/stm32/BANCHINH/Debug/*.elf`, `*.o`, `*.list`).
  - Toàn bộ 80/80 bài kiểm thử tự động (Evaluation Framework v2.2 + Pump Control Integration) đều đạt **100% PASS** trong 17.14 giây.
  - Frontend production build (`npm run build`) hoàn thành thành công 100% (2781 modules compiled, 0 lỗi cú pháp/import).

---

## 2. SO SÁNH VÀ PHÂN TÍCH HAI NHÁNH (BRANCH COMPARISON)

### 2.1. Git Topology & Commits
```
* 2787d43 (HEAD -> integration/thingsboard-telemetry-pump) feat(iot): selectively integrate ThingsBoard telemetry, multi-station dashboard & pump control
* b4319c5 (master) feat(eval,kb): preserve Evaluation Framework v2.2, independent verification & knowledge base sync
| * 37fc36d (origin/30-10-thoa-update) update firmware and add frontend pump
|/  
* 595eb92 (merge-base) docs: add comprehensive prompt document for Evaluation Framework v2.1
```

### 2.2. Ma trận khác biệt và Đánh giá Rủi ro

| Thành phần | Nhánh `master` (Nền tảng) | Nhánh `30-10-thoa-update` (Dev B) | Quyết định tích hợp (Selective Rationale) |
|:---|:---|:---|:---|
| **ThingsBoard Token** | Đăng nhập mỗi lần gửi request (`get_tb_token`) | Có hàm caching 10 phút nhưng thiếu `force_refresh` | **Tích hợp có nâng cấp**: Đưa JWT token caching (10 phút) vào `tb_auth.py`, bổ sung cờ `force_refresh: bool = False` để tự phục hồi khi ThingsBoard trả về HTTP 401. |
| **Telemetry Aliases & Fields** | Hỗ trợ các trường cơ bản: `temperature`, `humidity`, `soil_moisture` | Bổ sung `salinity`, `soil_temp`, cảm biến vi khí hậu SHT30 (`sht_temp`, `sht_hum`) | **Tích hợp**: Cập nhật `SENSOR_FIELDS` và `SENSOR_ALIASES` trong `telemetry_service.py`. SHT30 được ưu tiên trước cảm biến thông thường để tránh dữ liệu 0.0 ghi đè giá trị thực. |
| **Xử lý chuỗi thời gian (Timeseries)** | Raw database / API query, thỉnh thoảng xuất hiện điểm `null` | Thuật toán LOCF (Last Observation Carried Forward) nội suy dữ liệu rời rạc | **Tích hợp**: Áp dụng LOCF trong `telemetry_service.py` để biểu đồ và bảng điều khiển luôn liên tục ngay cả khi ThingsBoard gửi payload không đồng nhất (ví dụ chỉ gửi trạng thái bơm). |
| **Pipeline điều khiển bơm** | Quy trình Zero-Trust: RBAC -> 2-step confirmation token (`action_id`) -> IoTSafetyInterlock -> Audit Log | Gọi RPC trực tiếp từ client/backend sang ThingsBoard, không kiểm tra độ ẩm đất, không xác thực 2 bước | **BẢO TOÀN KIẾN TRÚC `master` VÀ MỞ RỘNG**: Giữ trọn vẹn quy trình 2-step token và khóa an toàn nông học. Mở rộng hỗ trợ đa trạm (`tb_device_id`), đa dạng phương thức RPC (`set_coil`, `setValue`, `setPump`), và đồng bộ song song shared attributes. |
| **Vòng đời trạng thái điều khiển** | Phân biệt `requested` vs `executed` | Đồng nhất HTTP 200 RPC với việc phần cứng đã bật/tắt | **CHUẨN HÓA KHOA HỌC 3 PHA**: Phân định rõ ràng: `requested` (yêu cầu từ người dùng) $\to$ `acknowledged` (ThingsBoard nhận lệnh) $\to$ `observed` (phần cứng xác nhận qua telemetry feedback). |
| **Rapid Pump Monitoring** | Worker kiểm tra định kỳ 10 giây | Worker kiểm tra nhanh 3 giây bắt trạng thái nút nhấn vật lý | **Tích hợp an toàn**: Bổ sung `monitor_pump_state_rapidly` (chu kỳ 3s) vào `sensor_workers.py` và gắn vào FastAPI lifespan, tự động phát hiện nút nhấn vật lý tại trạm và broadcast WebSocket `execution_state: "observed"`. |
| **Frontend Dashboard** | Dashboard 1 trạm, bảng điều khiển cố định | Dashboard đa trạm (Multi-station strip), bộ lọc trạm, biểu đồ dải thời gian (1h, 6h, 24h, 7d), thẻ NPK & độ mặn | **Tích hợp hoàn toàn giao diện**: Chuyển giao toàn bộ giao diện dashboard của B, nhưng chuẩn hóa cơ chế thông báo bằng `react-hot-toast` thay vì `alert()` đồng bộ làm nghẽn UI. |
| **Evaluation Framework v2.2** | 77 unit/integration tests khoa học, held-out gold benchmark, Ragas replay | Không có hoặc bị xóa / không cập nhật | **BẢO TOÀN TUYỆT ĐỐI**: Giữ nguyên vẹn toàn bộ bộ test và baseline của `master`, nâng tổng số test lên 80 bài kiểm thử. |

---

## 3. KIẾN TRÚC TỔNG THỂ VÀ MÔ HÌNH ĐE DỌA (ARCHITECTURE & THREAT MODEL)

### 3.1. Sơ đồ Kiến trúc Điều khiển Khép kín (Closed-Loop Architecture)
Hệ thống AIoT được thiết kế theo nguyên tắc phòng thủ theo chiều sâu (Defense-in-Depth):

```mermaid
flowchart TD
    subgraph Client ["Tầng Người dùng & Giao diện (Frontend)"]
        UI["React Dashboard & Device Management"]
        WS_Client["useTelemetry (WebSocket + HTTP Polling Fallback)"]
    end

    subgraph Gateway ["Tầng Bảo vệ API & Zero-Trust (Backend)"]
        AuthFilter["1. JWT Authentication & Role Authorization (RBAC)"]
        TenantFilter["2. Tenant & Farm Isolation Check"]
        TwoStep["3. Two-Step Human Confirmation (Action Token Vault)"]
        Interlock["4. Agronomic & Sensor Safety Interlock (IoTSafetyInterlock)"]
        CmdService["5. DeviceCommandService (Multi-Station Router)"]
    end

    subgraph IoTCloud ["Tầng Trung gian IoT (ThingsBoard Cloud)"]
        TBRPC["ThingsBoard Two-Way RPC Gateway"]
        TBAttr["Device Shared Attributes (relay1_state, pump)"]
        TBTele["Telemetry Timeseries Database"]
    end

    subgraph Edge ["Tầng Phần cứng & Thiết bị Biên (Hardware / STM32)"]
        MCU["STM32F103 MCU Firmware"]
        Relay["Rơ-le Điều khiển Bơm (PA1/PA2)"]
        Button["Nút bấm Vật lý Cục bộ (PB0)"]
        Sensor["Cảm biến Đất & Khí hậu (SHT30, NPK, Soil Moisture)"]
    end

    UI -->|"1. Yêu cầu bật bơm (chưa có token)"| AuthFilter
    AuthFilter --> TenantFilter
    TenantFilter --> TwoStep
    TwoStep -->|"Trả về action_id (pending_confirmation)"| UI

    UI -->|"2. Xác nhận bật bơm (kèm action_id)"| TwoStep
    TwoStep -->|"Token hợp lệ (Single-use consume)"| Interlock
    Interlock -->|"Kiểm tra độ ẩm đất & thời tiết"| CmdService
    CmdService -->|"Phát lệnh RPC (set_coil / setValue)"| TBRPC
    CmdService -->|"Đồng bộ thuộc tính"| TBAttr
    CmdService -.->|"Broadcasting acknowledged state"| WS_Client

    TBRPC -->|"MQTT / CoAP RPC"| MCU
    TBAttr -.->|"10s Shared Attribute Polling"| MCU
    MCU -->|"Kích hoạt chân PA1"| Relay
    Button -->|"Ghi đè thủ công tại chỗ"| MCU
    Sensor -->|"Thu thập dữ liệu"| MCU
    MCU -->|"Gửi Telemetry định kỳ"| TBTele

    TBTele -->|"Đọc Telemetry & LOCF Forward-Fill"| Gateway
    Gateway -->|"Rapid Pump Worker (3s cycle) quan trắc trạng thái rơ-le"| WS_Client
```

### 3.2. Mô hình Đe dọa và Cơ chế Ngăn chặn (Threat Model Mitigation)

1. **Đe dọa Tấn công Phát lại (Replay Attacks & Accidental Double-click):**
   - *Nguy cơ:* Kẻ tấn công hoặc người dùng nhấp đúp có thể gửi cùng một request để bật máy bơm liên tiếp, gây quá tải dòng điện hoặc tràn nước.
   - *Giải pháp:* `action_confirmation.py` sử dụng kho token trong bộ nhớ với khóa `threading.Lock()`. Mỗi token mang chữ ký `param_hash` (SHA256 của các tham số) và có thời gian sống 5 phút. Khi người dùng xác nhận, token được chuyển sang `CONSUMED` ngay lập tức; các request kế tiếp sử dụng lại token này đều bị từ chối với mã lỗi `400 Bad Request`.

2. **Đe dọa Tấn công Trực tiếp Bỏ qua Giao diện (API Parameter Tampering & Role Elevation):**
   - *Nguy cơ:* Người dùng có vai trò `VIEWER` hoặc `FARMER` dùng Postman/cURL trực tiếp gửi request bật thiết bị trái thẩm quyền.
   - *Giải pháp:* `DeviceCommandService` không tin tưởng client. Mọi request đều được kiểm tra độc lập tại server qua `has_permission(current_user.role, "device.control")`. Chỉ tài khoản `ADMIN` hoặc `MANAGER` mới được cấp quyền thực thi.

3. **Đe dọa Xâm nhập Chéo Nông trại (Cross-Tenant Unauthorized Actuation):**
   - *Nguy cơ:* Quản lý trang trại A phát lệnh tắt mở máy bơm tại trang trại B.
   - *Giải pháp:* Truy vấn cơ sở dữ liệu `Device` ánh xạ từ `device_id` hoặc `tb_device_id`. Nếu thiết bị thuộc trang trại có `farm_id` khác với `current_user.farm_id` (trừ Super Admin), hệ thống chặn đứng với mã lỗi `403 Forbidden`.

4. **Đe dọa Thảm họa Nông học (Agronomic Flooding Hazard / Sensor Failure):**
   - *Nguy cơ:* Bơm kích hoạt trong điều kiện đất đã bão hòa nước (> 38% VWC) hoặc trước cơn mưa lớn (> 15mm), dẫn tới thối rễ dứa MD2 (*Phytophthora nicotianae*). Ngoài ra, khi cảm biến đất bị đứt dây/hỏng và trả về `null`/`NaN`, việc cố gắng tưới sẽ gây rủi ro khôn lường.
   - *Giải pháp:* `IoTSafetyInterlock` thực thi triệt để nguyên tắc **Fail-Closed**: nếu `soil_moisture_pct is None` hoặc `NaN`, lệnh bật bơm bị từ chối ngay lập tức. Nếu độ ẩm đất $\ge 38.0\%$, lệnh bị chặn với mã lỗi `409 Conflict` (trừ khi có `manual_override=True` từ Admin có thẩm quyền).

---

## 4. PHÂN TÍCH CHI TIẾT TỪNG THÀNH PHẦN ĐÃ TÍCH HỢP

### 4.1. Core Authentication & Token Caching (`backend/app/core/tb_auth.py`)
- **Vấn đề trên `master`:** Mỗi khi backend cần truy vấn dữ liệu từ ThingsBoard hoặc phát lệnh RPC, backend đều gửi request đăng nhập POST `/api/auth/login` tới ThingsBoard. Điều này gây lãng phí băng thông và làm tăng độ trễ ~150-300ms cho mỗi tác vụ.
- **Giải pháp tích hợp:** Đưa cơ chế lưu trữ JWT Token trong bộ nhớ với thời gian sống 10 phút (ThingsBoard token mặc định có hạn 2.5 giờ). Bổ sung cờ `force_refresh: bool = False` để khi ThingsBoard phản hồi HTTP 401 do token hết hạn đột ngột, backend có thể làm mới token ngay tức thì:
```python
async def get_tb_token(force_refresh: bool = False) -> Optional[str]:
    global _cached_token, _token_expire_time
    now = datetime.now()
    if not force_refresh and _cached_token and _token_expire_time and now < _token_expire_time:
        return _cached_token
    # Đăng nhập và lưu cache 10 phút
    ...
```

### 4.2. Chuẩn hóa Schemas Điều khiển Thiết bị (`backend/app/schemas/device.py`)
Bổ sung các trường dữ liệu phục vụ vận hành đa trạm và theo dõi vòng đời lệnh:
- `tb_device_id: Optional[str]`: Định danh UUID của thiết bị trên ThingsBoard.
- `soil_moisture_pct: Optional[float]`: Độ ẩm đất thời gian thực phục vụ khóa an toàn nông học.
- `manual_override: bool = False`: Cờ ghi đè khẩn cấp cho Quản trị viên.
- **Trường theo dõi vòng đời:**
  - `requested: bool`: Đã phát sinh yêu cầu từ phía người dùng/backend.
  - `acknowledged: bool`: Đã được ThingsBoard transport/gateway tiếp nhận (HTTP 200/202).
  - `observed: Optional[bool]`: Trạng thái vật lý thực tế được xác nhận qua phản hồi telemetry của phần cứng.
  - `execution_state: str`: Trạng thái định lượng (`"pending_confirmation"`, `"acknowledged"`, `"observed"`).

### 4.3. Nâng cấp Dịch vụ Xử lý Dữ liệu Cảm biến (`backend/app/services/telemetry_service.py`)
- **Mở rộng danh mục cảm biến:** Thêm các trường đo `salinity` (độ mặn đất) và `soil_temp` (nhiệt độ đất sâu).
- **Thứ tự ưu tiên Aliases cảm biến:**
  ```python
  SENSOR_ALIASES = {
      "temperature": ["sht_temp", "temperature", "temp", "soil_temperature"],
      "humidity": ["sht_hum", "humidity", "hum"],
      "soil_moisture": ["soil_moisture", "moisture", "soil_hum", "hum_soil"],
      "salinity": ["salinity", "salt", "soil_salinity"],
      "soil_temp": ["soil_temp", "soil_temperature"],
      ...
  }
  ```
  *Ý nghĩa nông học:* Giá trị đo từ cảm biến chuyên dụng vi khí hậu SHT30 (`sht_temp`, `sht_hum`) luôn được ưu tiên xử lý trước cảm biến nhiệt độ môi trường thông thường nhằm hạn chế trường hợp cảm biến phụ gửi 0.0 làm sai lệch số liệu vi khí hậu.
- **Thuật toán Forward-Fill (LOCF - Last Observation Carried Forward):**
  Trong mô hình thời gian thực của ThingsBoard, thiết bị chỉ gửi telemetry của các trường có thay đổi (ví dụ: khi bật bơm, thiết bị chỉ phát `{"pump": 1}`). Nếu hiển thị trực tiếp dữ liệu thô, các biểu đồ cảm biến (độ ẩm, nhiệt độ) sẽ bị gián đoạn hoặc nhận giá trị `null`. Thuật toán LOCF tự động duy trì giá trị đo hợp lệ gần nhất trong suốt chuỗi thời gian, đảm bảo biểu đồ phân tích trên frontend luôn liền mạch.
- **Truy vấn Đa Trạm (Multi-Station Querying):** API `/api/v1/telemetry/hardware/history` được bổ sung các tham số truy vấn `device_id` và `tb_device_id`. Khi người quản lý chọn một trạm đo cụ thể trên Dashboard, backend sẽ lấy đúng chuỗi dữ liệu của trạm đó thay vì chỉ truy vấn trạm mặc định.

### 4.4. Dịch vụ Điều khiển Thiết bị Tập trung (`backend/app/services/device_command_service.py`)
Nâng cấp toàn diện quy trình điều khiển máy bơm:
1. **Phân giải Định danh Thiết bị:** Tiếp nhận `device_id` (PostgreSQL UUID) hoặc `tb_device_id` (ThingsBoard UUID). Nếu đầu vào là UUID hệ thống, backend tự động đối soát metadata của thiết bị để tìm ra ThingsBoard Device ID tương ứng.
2. **Kiểm tra Thẩm quyền và Phạm vi:** Ngăn chặn truy cập chéo giữa các nông trại (`current_user.farm_id != device.farm_id`).
3. **Quy trình Xác nhận Hai Bước:** Lệnh bật bơm lần đầu tạo ra một `action_id` với thời hạn 5 phút. Giao diện người dùng hiển thị thông báo yêu cầu xác nhận. Chỉ khi request gửi kèm `action_id` hợp lệ, token mới được tiêu thụ (atomic consumption) và tiến hành bước tiếp theo.
4. **Kiểm tra Khóa An toàn Nông học:** Đánh giá ngưỡng an toàn độ ẩm đất và dự báo mưa thông qua `IoTSafetyInterlock`.
5. **Gửi lệnh RPC Đa Phương thức (Multi-Signature Dispatch):** Do các phiên bản firmware phần cứng có thể lắng nghe các phương thức RPC khác nhau, backend hỗ trợ phát lệnh đồng thời:
   - Method `set_coil` với params `{"channel": 1, "state": bool}` (chuẩn Modbus/Relay).
   - Method `setValue` với params `bool` (chuẩn ThingsBoard Dashboard Switch).
   - Method `setPump` với params `{"enabled": bool}`.
6. **Đồng bộ Thuộc tính Chia sẻ (Shared Attributes Sync):** Đẩy trạng thái `relay1_state` và `pump` lên Shared Attributes của ThingsBoard để firmware STM32 đồng bộ ngay cả khi bỏ lỡ gói tin RPC tức thời.
7. **Phát tán WebSocket:** Gửi bản tin tới tất cả các client đang theo dõi với `execution_state: "acknowledged"`.

### 4.5. Worker Giám sát Bơm Tốc độ cao (`backend/app/workers/sensor_workers.py`)
- **Nguyên lý hoạt động:** Bổ sung worker `monitor_pump_state_rapidly` chạy lặp liên tục mỗi 3 giây.
- **Bắt nút bấm vật lý tại chỗ:** Khi người vận hành tại vườn bấm nút cơ học nối với chân PB0 trên bo mạch STM32 để bật hoặc tắt bơm thủ công, vi điều khiển sẽ cập nhật telemetry `pump` hoặc `relay1_state` lên ThingsBoard. Worker này lập tức phát hiện sự thay đổi trạng thái, cập nhật lại cơ sở dữ liệu backend, đồng bộ Shared Attributes, và gửi thông báo WebSocket tới frontend với trạng thái:
  $$\text{execution\_state} = \text{"observed"}$$
  giúp màn hình quản trị viên cập nhật trạng thái thời gian thực mà không cần người dùng thao tác refresh.

### 4.6. Nâng cấp Giao diện Quản trị Frontend (`frontend/src/`)
- **Hook Dữ liệu Telemetry (`frontend/src/hooks/useTelemetry.js`):**
  - Tích hợp mô hình lai (Hybrid): Lắng nghe WebSocket thời gian thực kết hợp HTTP Polling dự phòng (15 giây).
  - Bổ sung theo dõi các chỉ số mới: `salinity`, `soil_temp`, `sht_temp`, `sht_hum`.
  - Quản lý trạng thái vòng đời lệnh điều khiển (`acknowledged`, `observed`).
- **Bảng Điều khiển Giám sát (`frontend/src/pages/Dashboard.jsx`):**
  - Bổ sung dải chọn trạm quan trắc (Multi-station strip) hiển thị danh sách các trạm cảm biến, trạng thái online/offline, và độ ẩm đất tức thời.
  - Bộ lọc tìm kiếm trạm và chọn nhanh theo khu vực.
  - Thẻ hiển thị vi khí hậu SHT30 và dinh dưỡng đất NPK (Đạm, Lân, Kali).
  - Nút bật/tắt máy bơm tích hợp xác nhận qua modal và sử dụng thư viện `react-hot-toast` chuyên nghiệp thay vì các hộp thoại `alert()` truyền thống.
- **Quản lý Thiết bị (`frontend/src/pages/DeviceManagement.jsx`):**
  - Cho phép tra cứu thiết bị ThingsBoard trực tiếp qua Admin Token mà không yêu cầu nhập thủ công Device Access Token.
  - Hiển thị trực quan ThingsBoard Device ID dưới dạng thẻ định danh giúp người quản trị dễ dàng cấu hình ghép nối.

---

## 5. VÒNG PHẢN HỒI PHẦN CỨNG - CLOUD - EDGE (HARDWARE-CLOUD-EDGE FEEDBACK LOOP)

### 5.1. Phân biệt Bản chất Ba Trạng thái Điều khiển
Một trong những điểm yếu lớn nhất của các hệ thống IoT thông thường là **đồng nhất việc HTTP 200 từ Cloud với việc máy bơm đã thực sự quay**. Farm AIoT v2.2 thiết lập chuẩn mực khoa học với 3 trạng thái phân tách:

$$\text{REQUESTED} \xrightarrow{\text{Cloud RPC Transport}} \text{ACKNOWLEDGED} \xrightarrow{\text{Physical Feedback}} \text{OBSERVED}$$

1. **`requested` (Trạng thái Yêu cầu):**
   - Lệnh được khởi tạo bởi người dùng hoặc thuật toán Agentic RAG.
   - Trạng thái: Lệnh hợp lệ, đã vượt qua xác thực quyền hạn và đang chờ xác nhận 2 bước hoặc chờ gửi đi.
2. **`acknowledged` (Trạng thái Tiếp nhận Tầng mạng):**
   - Backend phát RPC sang ThingsBoard Gateway và nhận phản hồi `200 OK` hoặc `202 Accepted`.
   - **Lưu ý khoa học:** Ở bước này, rơ-le phần cứng **chưa chắc chắn đã đóng**. Nếu mất điện tại trạm bơm hoặc đứt kết nối RS485/Modbus giữa gateway và rơ-le, nước vẫn chưa chảy.
3. **`observed` (Trạng thái Quan trắc Thực tế):**
   - Phần cứng STM32 thực thi lệnh đóng rơ-le PA1/PA2, đọc phản hồi trạng thái tiếp điểm phụ hoặc đọc biến dòng điện, sau đó gửi gói tin telemetry phản hồi về ThingsBoard.
   - Worker backend thu nhận telemetry này hoặc cảm biến dòng nước/áp lực xác nhận có lưu lượng, khi đó trạng thái mới chính thức chuyển thành `observed: true`.

### 5.2. Hoạt động của Vi điều khiển STM32 (`firmware/stm32/BANCHINH/Core/Src/main.c`)
- **Cấu hình phần cứng:**
  - Chân `PA1`, `PA2`: Điều khiển rơ-le bơm qua Optocoupler cách ly quang.
  - Chân `PB0`: Nút nhấn vật lý ngắt ngoài (External Interrupt) cho phép nông dân bật/tắt khẩn cấp tại ruộng.
  - Giao tiếp UART1: Kết nối module truyền thông (ESP32 / 4G NB-IoT Gateway) để gửi dữ liệu lên ThingsBoard.
- **Cơ chế dự phòng Dual-Transport:**
  1. *RPC tức thời:* Lắng nghe bản tin RPC từ ThingsBoard để tác động rơ-le ngay lập tức (< 500ms).
  2. *Shared Attribute Polling:* Định kỳ 10 giây một lần, firmware gửi yêu cầu đọc thuộc tính `shared/relay1_state`. Nếu đường truyền RPC bị rớt gói, chu kỳ polling này sẽ đồng bộ lại trạng thái mong muốn từ Cloud, ngăn chặn tình trạng bất đồng bộ trạng thái giữa máy chủ và hiện trường.
- **Thời gian trễ an toàn (Safety Debounce & Grace Period):** Khi nông dân bấm nút cơ học tại trạm, vi điều khiển duy trì trạng thái cưỡng bức trong 30 giây để tránh việc Cloud gửi lệnh ghi đè ngay lập tức gây sốc điện cho động cơ bơm.

---

## 6. QUYẾT ĐỊNH XUNG ĐỘT VÀ LÝ DO TÍCH HỢP / LOẠI BỎ (CONFLICT RESOLUTION & MERGING RATIONALE)

Trong quá trình phân tích branch `30-10-thoa-update`, nhiều xung đột kiến trúc nghiêm trọng đã được phát hiện và giải quyết có phương pháp:

| File bị ảnh hưởng | Thay đổi từ `30-10-thoa-update` | Nguy cơ / Rủi ro phát sinh | Quyết định xử lý và Lý do kỹ thuật |
|:---|:---|:---|:---|
| `backend/app/main.py` | Mount thư mục uploads và gộp các router tĩnh mà không qua middleware bảo vệ | Gây lỗi khởi động `Settings object has no attribute 'cors_origins'` và phá vỡ cấu trúc modular của FastAPI | **LOẠI BỎ CÁC DÒNG THỪA**: Giữ nguyên `create_app()` chuẩn mực của `master`, chỉ tích hợp thêm tác vụ nền `monitor_pump_state_rapidly` vào lifespan startup/shutdown. |
| `backend/app/services/device_command_service.py` | Bỏ qua toàn bộ hàm `IoTSafetyInterlock` và `action_confirmation`, gọi thẳng `httpx.post` sang ThingsBoard RPC | Mất kiểm soát an toàn nông học, có thể gây ngập úng vườn dứa; vi phạm tiêu chuẩn bảo mật của đề tài | **GIỮ TOÀN BỘ GUARDRAILS CỦA `master`**: Tích hợp các tham số `tb_device_id` và các method RPC từ nhánh B vào bên trong quy trình kiểm soát an toàn nghiêm ngặt của `master`. |
| `frontend/src/pages/Dashboard.jsx` | Sử dụng `alert("Lỗi khi điều khiển máy bơm")` đồng bộ | Làm đứng luồng render của trình duyệt, trải nghiệm người dùng kém, không phù hợp với chuẩn UI hiện đại | **NÂNG CẤP**: Thay thế toàn bộ bằng `toast.success()` và `toast.error()` từ `react-hot-toast` với thời gian hiển thị và hiệu ứng mượt mà. |
| `firmware/stm32/BANCHINH/Debug/` | Đẩy hàng loạt file nhị phân compiled (`*.elf`, `*.o`, `*.list`, `*.map`) nặng hàng trăm MB | Ô nhiễm lịch sử Git, xung đột nền tảng biên dịch giữa các máy tính khác nhau | **LOẠI BỎ HOÀN TOÀN**: Chỉ tích hợp các file mã nguồn C (`Core/`, `Drivers/`, `.ioc`, `STM32F103C8TX_FLASH.ld`) và đưa thư mục `Debug/` vào diện loại trừ. |
| `docker-compose.yml` | Đổi model Ollama mặc định thành `qwen2.5:7b` | Có thể ảnh hưởng đến tài nguyên máy chủ yếu | **TÍCH HỢP LINH HOẠT**: Cập nhật cấu hình dưới dạng biến môi trường có giá trị mặc định: `OLLAMA_MODEL=${OLLAMA_MODEL:-qwen2.5:7b}`. |

---

## 7. KIỂM THỬ, XÁC MINH VÀ BẰNG CHỨNG THỰC NGHIỆM (VERIFICATION & EMPIRICAL EVIDENCE)

Mọi thay đổi trên nhánh `integration/thingsboard-telemetry-pump` đều trải qua quy trình xác minh thực nghiệm nghiêm ngặt:

### 7.1. Kết quả Kiểm thử Tích hợp Điều khiển Bơm (`test_pump_control_integration.py`)
Kiểm thử trực tiếp trên 3 kịch bản an toàn cốt lõi:
```
backend/tests/integration/test_pump_control_integration.py::test_pump_control_requires_authentication_and_permission PASSED [ 33%]
backend/tests/integration/test_pump_control_integration.py::test_pump_control_two_step_confirmation_lifecycle PASSED [ 66%]
backend/tests/integration/test_pump_control_integration.py::test_pump_control_safety_interlock_blocks_over_irrigation PASSED [100%]
============================== 3 passed in 4.50s ==============================
```
- **Kịch bản 1 (Authentication Check):** Tài khoản không hợp lệ hoặc bị khóa (`is_active=False`) bị từ chối với mã lỗi `401 Unauthorized`.
- **Kịch bản 2 (Two-Step Lifecycle):**
  - Bước 1: Bật bơm khi chưa có token $\to$ Trả về `pending_confirmation`, sinh `action_id`, `requested=True`, `acknowledged=False`, `observed=None`.
  - Bước 2: Xác nhận kèm `action_id` hợp lệ $\to$ Token được tiêu thụ, lệnh RPC chuyển tới ThingsBoard $\to$ Trả về `transport_accepted`, `requested=True`, `acknowledged=True`, `observed=None`.
- **Kịch bản 3 (Agronomic Safety Interlock):** Khi độ ẩm đất hiện tại đang ở mức cao (85.0% $\ge$ ngưỡng 38.0%), lệnh xác nhận bật bơm bị khóa an toàn chặn đứng với mã lỗi `409 Conflict`:
  > *"KHÓA AN TOÀN NÔNG HỌC: Độ ẩm đất hiện tại đang ở mức cao (85.0%). Việc tiếp tục tưới sẽ gây úng nước và thối rễ dứa MD2 (Phytophthora nicotianae). Lệnh bị chặn."*

### 7.2. Toàn bộ Bộ Kiểm thử Đánh giá Hệ thống (`evaluation/tests/`)
Chạy toàn bộ 80 bài kiểm thử tích hợp và kiểm thử khoa học:
```
============================= test session starts =============================
platform win32 -- Python 3.12.3, pytest-8.3.4, pluggy-1.6.0
collected 80 items

evaluation/tests/test_agent_mcp_benchmarks.py ...............            [ 18%]
evaluation/tests/test_aiot_e2e_closed_loop.py ...............            [ 37%]
evaluation/tests/test_evaluation_framework_v2.py ........................ [ 67%]
evaluation/tests/test_held_out_independent.py ............              [ 82%]
evaluation/tests/test_knowledge_base_sync.py .............              [ 96%]
evaluation/tests/test_pump_control_integration.py ...                   [100%]

============================= 80 passed in 17.14s ==============================
```
- **Tỷ lệ vượt qua:** $100\%$ ($80/80$ bài kiểm thử PASS).
- **Tính toàn vẹn của Evaluation Framework v2.2:**
  - Toàn bộ các kiểm thử Held-out Benchmark độc lập không bị ảnh hưởng.
  - BGE-M3 Embedder và Knowledge Base Auto-Sync hoạt động ổn định.
  - Thí nghiệm đối chứng No RAG vs Basic RAG vs Agentic RAG được bảo vệ nguyên vẹn.

### 7.3. Biên dịch Giao diện Frontend (`npm run build`)
Kiểm tra tính tương thích cú pháp, các module React và khả năng đóng gói ứng dụng:
```
vite v6.4.1 building for production...
transforming...
✓ 2781 modules transformed.
rendering chunks...
computing chunk sizes...
dist/index.html                   0.84 kB │ gzip:   0.45 kB
dist/assets/index-D8Y_j9mR.css   67.92 kB │ gzip:  12.31 kB
dist/assets/index-BtG4F5zK.js   938.45 kB │ gzip: 268.12 kB
✓ built in 1.02s
```
- Không có lỗi type, không thiếu import thư viện, các hook và trang Dashboard/DeviceManagement liên kết trơn tru.

---

## 8. AN NINH, AN TOÀN VÀ TUÂN THỦ (SECURITY, SAFETY & COMPLIANCE)

1. **Tuân thủ Quyền riêng tư Dữ liệu và Cách ly Đa Nông trại (Multi-tenancy):**
   Mọi API truy xuất dữ liệu cảm biến và phát lệnh điều khiển đều bắt buộc phải đối soát `farm_id` gắn với định danh người dùng trong JWT token. Người dùng chỉ có thể quan sát và điều khiển các trạm nằm trong ranh giới trang trại của mình.
2. **Khóa An toàn Dự báo Thời tiết (Weather Interlock):**
   Nếu lượng mưa dự báo trong vòng 6 giờ tới vượt quá $15.0\text{ mm}$, hệ thống kích hoạt khóa tưới tự động nhằm tiết kiệm tài nguyên nước và ngăn ngừa úng rễ.
3. **Bảo mật Thông tin Xác thực (Secret Hygiene):**
   - Không hardcode mật khẩu, ThingsBoard Token hay Secret Key trong mã nguồn.
   - Toàn bộ thông tin nhạy cảm được cấu hình thông qua biến môi trường (`.env`) và nạp qua Pydantic `Settings`.
4. **Nhật ký Kiểm toán Bất biến (Immutable Audit Logging):**
   Mọi thao tác điều khiển thiết bị, bất kể thành công hay bị khóa an toàn chặn lại, đều được ghi nhận đầy đủ với định danh người dùng (`user_id`), địa chỉ IP, dấu thời gian chuẩn UTC, định danh thiết bị, và lý do từ chối (nếu có).

---

## 9. HƯỚNG DẪN VẬN HÀNH VÀ TRIỂN KHAI (OPERATIONAL MANUAL)

### 9.1. Yêu cầu Môi trường và Biến Cấu hình (`.env`)
Để hệ thống vận hành đầy đủ các tính năng vừa tích hợp, cần đảm bảo các biến môi trường sau trong file `.env`:
```env
# Cấu hình ThingsBoard
THINGSBOARD_URL=http://your-thingsboard-host:8080
THINGSBOARD_USERNAME=tenant@thingsboard.org
THINGSBOARD_PASSWORD=your_thingsboard_password
THINGSBOARD_DEVICE_ID=f8762500-b6dd-11f0-94e8-f7f5d62590aa

# Cấu hình Mô hình Ngôn ngữ AI
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:7b

# Cấu hình Cơ sở dữ liệu và Bảo mật
DATABASE_URL=postgresql+asyncpg://smartfarm:smartfarm_secret_password@localhost:5432/smartfarm
SECRET_KEY=production-secure-random-token-key-256bit
```

### 9.2. Khởi chạy Hệ thống
1. **Khởi động Cơ sở dữ liệu và Dịch vụ Phụ trợ:**
   ```bash
   docker-compose up -d postgres redis
   ```
2. **Khởi chạy Backend (FastAPI):**
   ```bash
   cd backend
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
3. **Khởi chạy Frontend (React Vite):**
   ```bash
   cd frontend
   npm run dev
   ```

---

## 10. ĐỀ XUẤT VÀ CẢI TIẾN TRONG TƯƠNG LAI (RECOMMENDATIONS)

1. **Triển khai Circuit Breaker cho ThingsBoard RPC:**
   Khi ThingsBoard Gateway gặp sự cố mất mạng kéo dài, việc phát các yêu cầu RPC đồng thời có thể làm tắc nghẽn luồng xử lý của backend. Cần bổ sung mẫu thiết kế Circuit Breaker (ngắt mạch mềm) để tự động dừng gửi lệnh và cảnh báo cho người vận hành.
2. **Xác thực Chứng chỉ Phần cứng (Hardware Mutual TLS):**
   Ở cấp độ vi điều khiển STM32, nghiên cứu nâng cấp giao tiếp lên MQTT qua TLS với chứng chỉ x509 riêng biệt cho từng trạm để chống giả mạo thiết bị tại hiện trường.
3. **Cải tiến Cơ chế Bù dòng Cảm biến:**
   Bổ sung thuật toán hiệu chuẩn tự động (Kalman Filter) tại tầng biên (Edge) để lọc nhiễu cho cảm biến độ ẩm đất và pH trước khi truyền lên ThingsBoard.

---

## 11. PHỤ LỤC: DANH MỤC FILE THAY ĐỔI VÀ TÓM TẮT DIFF (APPENDIX)

### Danh mục File Thay đổi Chính:
1. `backend/app/core/tb_auth.py`: Bổ sung bộ nhớ đệm JWT 10 phút và cờ `force_refresh`.
2. `backend/app/schemas/device.py`: Thêm các trường dữ liệu đa trạm và vòng đời 3 trạng thái.
3. `backend/app/services/telemetry_service.py`: Mở rộng cảm biến SHT30, NPK, độ mặn; thuật toán LOCF forward-fill; hỗ trợ lọc theo `device_id`/`tb_device_id`.
4. `backend/app/services/device_command_service.py`: Tích hợp định tuyến đa trạm, RPC đa phương thức song song với quy trình 2-step token và khóa an toàn nông học.
5. `backend/app/api/v1/telemetry.py`: Bổ sung query params phục vụ dashboard đa trạm.
6. `backend/app/api/v1/device.py`: Nâng cấp tra cứu thiết bị ThingsBoard không cần Access Token.
7. `backend/app/workers/sensor_workers.py`: Bổ sung worker `monitor_pump_state_rapidly` (chu kỳ 3 giây) nhận diện nút nhấn vật lý.
8. `backend/app/main.py`: Tích hợp worker chu kỳ nhanh vào vòng đời FastAPI.
9. `backend/tests/integration/test_pump_control_integration.py`: Bộ kiểm thử an toàn điều khiển bơm mới.
10. `evaluation/tests/test_pump_control_integration.py`: Đưa kiểm thử điều khiển bơm vào bộ test chung của dự án.
11. `frontend/src/hooks/useTelemetry.js`: Nâng cấp hook lắng nghe đa cảm biến và trạng thái vòng đời.
12. `frontend/src/pages/Dashboard.jsx`: Giao diện giám sát đa trạm, biểu đồ vi khí hậu và modal điều khiển bơm dùng `react-hot-toast`.
13. `frontend/src/pages/DeviceManagement.jsx`: Giao diện quản lý thiết bị hiển thị thẻ ThingsBoard ID.
14. `docker-compose.yml`: Cập nhật cấu hình model Ollama linh hoạt.
15. `firmware/stm32/BANCHINH/`: Mã nguồn firmware STM32 (loại bỏ các file nhị phân compiled).

---
*Báo cáo được hoàn thiện và xác minh độc lập trên nhánh `integration/thingsboard-telemetry-pump`.*
