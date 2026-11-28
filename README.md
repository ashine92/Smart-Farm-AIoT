

# Đồ án Tốt nghiệp: 
### **NGHIÊN CỨU VÀ PHÁT TRIỂN HỆ THỐNG AIoT TÍCH HỢP AI AGENT HỖ TRỢ RA QUYẾT ĐỊNH TRONG QUẢN LÝ CANH TÁC**
*(Research and Development of an AIoT System Integrated with an AI Agent for Decision Support in Crop Cultivation Management)*

[![Python 3.11+](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.6-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React 18](https://img.shields.io/badge/React-18.3.1-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![Vite 8](https://img.shields.io/badge/Vite-8.1.5-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![STM32 HAL](https://img.shields.io/badge/Firmware-STM32F103%20HAL%20C-03234B?logo=stmicroelectronics&logoColor=white)](firmware/stm32/BANCHINH)
[![MCP SDK](https://img.shields.io/badge/MCP%20SDK-1.29.1-FF6F00)](https://modelcontextprotocol.io/)
[![Qdrant](https://img.shields.io/badge/Vector%20DB-Qdrant%20Hybrid-DC244C)](https://qdrant.tech/)
[![Docker Compose](https://img.shields.io/badge/Docker-8%20Microservices-2496ED?logo=docker&logoColor=white)](docker-compose.yml)

---

## 📑 Mục Lục (Table of Contents)

1. [Project Description (Mô tả Dự án & Bối cảnh Khoa học)](#1-project-description-mô-tả-dự-án--bối-cảnh-khoa-học)
2. [Key Features (Các Tính năng Trọng tâm & Đột phá)](#2-key-features-các-tính-năng-trọng-tâm--đột-phá)
3. [Hardware (Kiến trúc Phần cứng Trạm Quan trắc & Chấp hành IoT)](#3-hardware-kiến-trúc-phần-cứng-trạm-quan-trắc--chấp-hành-iot)
4. [Firmware (Kiến trúc Phần mềm Nhúng STM32F103 & Giao thức MQTT 4G)](#4-firmware-kiến-trúc-phần-mềm-nhúng-stm32f103--giao-thức-mqtt-4g)
5. [Software (Kiến trúc Phần mềm Backend, Cơ sở dữ liệu & Web App)](#5-software-kiến-trúc-phần-mềm-backend-cơ-sở-dữ-liệu--web-app)
6. [AI Platform (Nền tảng AI Agent, Hybrid RAG, MCP, TinyML & Live Voice)](#6-ai-platform-nền-tảng-ai-agent-hybrid-rag-mcp-tinyml--live-voice)
7. [File Structure (Cấu trúc Thư mục Mã nguồn)](#7-file-structure-cấu-trúc-thư-mục-mã-nguồn)
8. [Setup & Deployment (Hướng dẫn Cài đặt, Triển khai & Kiểm thử)](#8-setup--deployment-hướng-dẫn-cài-đặt-triển-khai--kiểm-thử)
9. [Author (Tác giả & Thông tin Liên hệ)](#9-author-tác-giả--thông-tin-liên-hệ)

---

## 1. Project Description (Mô tả Dự án & Bối cảnh Khoa học)

**Smart Farm AIoT** là nền tảng nông nghiệp thông minh hợp nhất giữa **Internet vạn vật nông nghiệp (Agricultural IoT)**, **Mô hình toán học nông học chuẩn FAO-56**, **Thị giác máy tính tại biên (TinyML Edge Vision)** và **Hệ thống AI Agent tự chủ đa công cụ (Multi-Skill Agentic RAG & Model Context Protocol - MCP)**.

Hệ thống được thiết kế chuyên biệt cho canh tác **Dứa MD2 thương phẩm xuất khẩu** (*Ananas comosus* cv. 'MD2') — một đối tượng cây trồng có cơ chế quang hợp **CAM (Crassulacean Acid Metabolism)** đặc thù:
- Khí khổng đóng vào ban ngày và mở vào ban đêm để cố định $\text{CO}_2$, giúp hệ số cây trồng thấp ($K_{cm,\text{mid}} = 0.30$), chịu hạn tốt nhưng **cực kỳ nhạy cảm với hiện tượng ngập úng vùng rễ**.
- Khi độ ẩm đất vượt ngưỡng bão hòa ($\ge 38\%\text{ VWC}$), nấm *Phytophthora nicotianae* / *Fusarium* phát triển mạnh gây bệnh thối nõn (Heart Rot) và thối rễ hàng loạt.

Để giải quyết bài toán trên, **Smart Farm AIoT** thiết lập nguyên tắc **"Phân tách Nguồn Sự thật (Source-of-Truth Separation)"**:
- **Số liệu thời gian thực (Live Telemetry)** lấy từ trạm cảm biến STM32 $\leftrightarrow$ ThingsBoard Cloud $\leftrightarrow$ PostgreSQL Replica.
- **Tính toán nhu cầu tưới ($ET_0, ET_c, TAW, RAW, D_r$)** do động cơ khoa học xác định `pyfao56` đảm nhiệm, tuyệt đối không để LLM tính nhẩm.
- **Tri thức quy trình canh tác, phân bón & thuốc BVTV** được truy xuất từ kho tài liệu chuẩn hóa qua **Qdrant Hybrid RAG (`BAAI/bge-m3` Dense + BM25 Sparse)** đã được **Chuyên gia Nông học (`EXPERT`)** kiểm duyệt.
- **Điều khiển thiết bị vật lý (Máy bơm)** bắt buộc đi qua màng chắn **Zero-Trust Hardware Safety Interlock** và quy trình xác nhận **Human-in-the-Loop (HITL) 2 bước**.

---

## 2. Key Features (Các Tính năng Trọng tâm & Đột phá)

| Phân hệ | Tính năng nổi bật | Công nghệ cốt lõi |
| :--- | :--- | :--- |
| **1. Giám sát Vi khí hậu & Ghi Log Đa trạm** | Thu thập trực tiếp 11 thông số vi khí hậu & dinh dưỡng đất; đồng bộ 2 chiều ThingsBoard Cloud $\leftrightarrow$ PostgreSQL `public.telemetry`; hiển thị thẻ Cue Cards động, biểu đồ xu hướng Dual-Axis và **Bảng Nhật ký Ghi Log Vi khí hậu (Mục B7)** hỗ trợ lọc trạng thái & xuất CSV. | STM32F103, ThingsBoard MQTT/REST, PostgreSQL 16, Forward-Fill (LOCF), Recharts |
| **2. Điều khiển Máy bơm An toàn (Zero-Trust HITL)** | Tự động khóa lệnh bơm khi độ ẩm đất $\ge 38.0\%$ (`HIGH_SOIL_MOISTURE_LOCKOUT`) hoặc dự báo mưa $\ge 15.0\text{ mm}$ (`FORECAST_RAIN_LOCKOUT`); xác nhận 2 bước chống phát lại (Anti-replay `action_id` TTL 5 phút); hỗ trợ Manual Override trên Dashboard và nút bấm cơ học tại tủ điện (`PA0`). | `DeviceCommandService`, `IoTSafetyInterlock`, `action_confirmation.py`, ThingsBoard RPC |
| **3. Mô hình Cân bằng Nước Khoa học FAO-56** | Tính bốc thoát hơi nước tham chiếu Penman-Monteith ($ET_0$), nhu cầu nước dứa MD2 ($ET_c = K_c \times ET_0$), độ thiếu hụt vùng rễ ($D_r$), hệ số stress ($K_s$), đối chiếu chéo với cảm biến VWC và lập bảng khuyến nghị tưới 7 ngày tới. | `pyfao56==1.4.3`, Open-Meteo API, `weather_cache`, `FAO56IrrigationService` |
| **4. AI Agent Đa kỹ năng & Hybrid MCP (103 Tools)** | Định tuyến thông minh kết hợp `IntentRouter`, `SkillRouter` (13 Agent Skills) và `Dynamic BM25 Tool Shortlist`; hỗ trợ chuyển đổi nóng giữa **Ollama (`qwen2.5:1.5b`)** và **Azure OpenAI (`gpt-5`)**; tích hợp **31 MCP Internal Tools** và **72 External Tools** (Google Drive MCP & Notion MCP qua OAuth 2.0 PKCE). | Microsoft Semantic Kernel, MCP SDK `1.29.1`, `ToolShortlistBuilder` |
| **5. Kiến trúc Bộ nhớ AI 3 Tầng (3-Stage Memory)** | **Stage 1**: Quản lý ngân sách token cứng (`tiktoken` Working Memory Pruning); **Stage 2**: Phản tư kinh nghiệm quá khứ (`EpisodicReflectionEngine` Few-Shot Replay); **Stage 3**: Bộ nhớ sự thật ngữ nghĩa (`FarmMemoryVectorStore` BGE-M3) có giao diện Xem/Thêm/Sửa/Xóa trực tiếp trên Web. | `TokenBudgetManager`, `EpisodicReflectionEngine`, Qdrant `farm_memories` |
| **6. Hybrid RAG & Document Intelligence** | Bóc tách PDF phức tạp (ghép bảng đa trang `Table Stitching`, trích xuất hình ảnh/sơ đồ `Figure Extractor`, mục lục `TOC`, `LlamaCloud v2` quota tracker); quy trình phê duyệt 2 bước bởi `AGRICULTURAL_EXPERT`; tìm kiếm lai Dense + Sparse kèm `CitationGuardrail`. | `PyMuPDF`, `pdfplumber`, `BAAI/bge-m3`, Qdrant `smart_farm_knowledge` |
| **7. Đàm thoại Giọng nói Thời gian thực (Live Voice)** | Hội thoại giọng nói song công (Full-Duplex WebSocket `/api/v1/voice/ws`) với VAD thích ứng, chống tự ngắt lời do tiếng vọng loa, pipelining TTS theo ranh giới câu và **11 nhân vật giọng đọc Neural 24kHz** (*Minh Quân, Ái Hân, Adam, Mỹ Duyên, Đức Trí...*). | CIT Voice Studio (`VieNeu-TTS-v3-Nano` ONNX), Web Audio API, Web Speech API |
| **8. TinyML Chẩn đoán Bệnh Lá Dứa** | Nhận diện 4 lớp trạng thái/bệnh lá dứa (`Fusarium`, `Healthy`, `Leaf Blight`, `Mealybug Wilt`) qua container suy luận độc lập kèm cảnh báo độ bất định (`is_uncertain`) và tra cứu phác đồ điều trị. | Edge Impulse Standalone Runner (`:1337`), `.eim` model |
| **9. Sổ tay VietGAP & Truy xuất Nguồn gốc QR** | Quản lý đầy đủ 4 biểu mẫu Phụ lục C (TCVN 11892-1:2026: C.1, C.2, C.3, C.4), chấm điểm hoàn thiện hồ sơ, xuất báo cáo PDF/Excel định kỳ và cấp mã QR công khai tại `/traceability`. | `reportlab`, `openpyxl`, `qrcode[pil]`, `PublicTraceability.jsx` |

---

## 3. Hardware (Kiến trúc Phần cứng Trạm Quan trắc & Chấp hành IoT)

### 3.1. Thành phần Phần cứng Trạm Thực địa
1. **Vi điều khiển trung tâm**: **STM32F103C8T6** (ARM Cortex-M3, xung nhịp 72 MHz, 64 KB Flash, 20 KB SRAM).
2. **Cảm biến đất công nghiệp 9-in-1 (RS485 Modbus RTU)**:
   - Giao tiếp qua module chuyển đổi **MAX485 / Auto-Direction RS485-to-TTL** ở tốc độ `9600 bps, 8N1`, địa chỉ Slave ID `0x02`.
   - Đo đồng thời 9 thanh ghi: Độ ẩm đất (`Moisture %`), Nhiệt độ đất (`Soil Temp °C`), Độ dẫn điện (`EC µS/cm`), Độ pH (`pH`), Đạm (`Nitrogen mg/kg`), Lân (`Phosphorus mg/kg`), Kali (`Potassium mg/kg`), Độ mặn (`Salinity mg/L`), và Tổng chất rắn hòa tan (`TDS mg/L`).
3. **Cảm biến vi khí hậu không khí `SHT30` (I2C)**:
   - Giao tiếp chuẩn I2C1 ở địa chỉ `0x44` (`0x44 << 1 = 0x88`), đo chính xác Nhiệt độ không khí (`sht_temp °C`) và Độ ẩm tương đối không khí (`sht_hum %RH`).
4. **Mô-đun truyền thông di động 4G LTE `SIM7670C`**:
   - Giao tiếp UART3 (`115200 bps`), tích hợp ngăn xếp TCP/IP và MQTT nội bộ (`AT+CMQTT*`), cho phép trạm hoạt động độc lập tại vùng đồi trồng dứa không có Wi-Fi.
5. **Khối Chấp hành & Tương tác Tại chỗ**:
   - **Mạch Relay Cách ly Quang (Opto-isolated Relay)**: Kích hoạt máy bơm tưới qua 2 chân điều khiển song song `PA1` và `PA2`.
   - **Nút nhấn cơ học tại tủ điện (`PA0`)**: Cấu hình `GPIO_MODE_INPUT` (`GPIO_PULLUP`, tích cực mức thấp `LOW` khi nhấn) cho phép nông dân bật/tắt bơm trực tiếp tại ruộng và đồng bộ ngược trạng thái lên ThingsBoard & Web Dashboard.

### 3.2. Sơ đồ Đấu nối Chân Vi điều khiển (STM32F103C8T6 Pinout Mapping)

| Ngoại vi / Giao thức | Chân STM32F103 | Chân Thiết bị Ngoại vi | Thông số Cấu hình & Chức năng |
| :--- | :---: | :--- | :--- |
| **USART1 (Modbus RS485)** | `PA9` (`TX1`) | `DI / TX` (Module RS485) | `9600 bps, 8N1` — Truyền khung hỏi Modbus RTU `0x02 0x03 ...` |
| **USART1 (Modbus RS485)** | `PA10` (`RX1`) | `RO / RX` (Module RS485) | `9600 bps, 8N1` — Nhận 23 bytes phản hồi 9 thanh ghi cảm biến đất |
| **USART3 (4G SIM7670C)** | `PB10` (`TX3`) | `RXD` (Module SIM7670C) | `115200 bps, 8N1` — Gửi tập lệnh AT điều khiển mạng 4G & MQTT |
| **USART3 (4G SIM7670C)** | `PB11` (`RX3`) | `TXD` (Module SIM7670C) | `115200 bps, 8N1` — Nhận phản hồi AT & bản tin Downlink RPC/Attributes |
| **I2C1 (SHT30 Sensor)** | `PB6` (`SCL1`) | `SCL` (Cảm biến SHT30) | `100 kHz Standard I2C` — Xung đồng hồ đọc cảm biến nhiệt ẩm không khí |
| **I2C1 (SHT30 Sensor)** | `PB7` (`SDA1`) | `SDA` (Cảm biến SHT30) | `100 kHz Standard I2C` — Đường dữ liệu I2C (Địa chỉ `0x44 << 1`) |
| **GPIO Input (Button)** | `PA0` | Nút nhấn cơ học (Nối GND) | `Internal Pull-Up` — Nhấn mức `0` để đảo trạng thái máy bơm tại chỗ |
| **GPIO Output (Relay 1)** | `PA1` | `IN1` (Mạch Relay Bơm) | `Push-Pull Output` — Kích mức `HIGH` đóng tiếp điểm khởi động từ máy bơm |
| **GPIO Output (Relay 2)** | `PA2` | `IN2` (Mạch Relay Dự phòng/Van) | `Push-Pull Output` — Đồng bộ trạng thái đóng/ngắt cùng `PA1` |

---

## 4. Firmware (Kiến trúc Phần mềm Nhúng STM32F103 & Giao thức MQTT 4G)

Mã nguồn firmware đặt tại [`firmware/stm32/BANCHINH/Core/Src/main.c`](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/firmware/stm32/BANCHINH/Core/Src/main.c), được phát triển bằng **STM32CubeIDE (HAL Library)** với cơ chế chống treo và đồng bộ 2 chiều:

```mermaid
sequenceDiagram
    participant Sensors as Cảm biến Đất (RS485) & SHT30 (I2C)
    participant BTN as Nút nhấn PA0 & Relay PA1/PA2
    participant MCU as STM32F103C8T6 (main.c)
    participant SIM as Module 4G SIM7670C (UART3)
    participant TB as ThingsBoard Cloud (MQTT :1883)

    loop Chu kỳ Vòng lặp Chính (Smart_Delay quét liên tục mỗi 1ms)
        BTN->>MCU: Nhấn nút PA0 (Debounce 25ms)
        MCU->>BTN: Đảo trạng thái Relay PA1/PA2 tức thì
        MCU->>MCU: Kích hoạt btn_override_until = HAL_GetTick() + 30000ms
        MCU->>SIM: AT+CMQTTTOPIC / AT+CMQTTPAYLOAD {"pump": 1|0}
        SIM->>TB: Publish v1/devices/me/telemetry

        Sensors->>MCU: Read_Soil_Sensor() (9 thanh ghi) & Read_SHT30() (0x2C 0x06)
        MCU->>SIM: Đóng gói JSON 12 thông số
        SIM->>TB: Publish v1/devices/me/telemetry

        TB-->>SIM: Downlink RPC (v1/devices/me/rpc/request/+) hoặc Shared Attributes
        SIM-->>MCU: Check_SIM_Incoming() -> Process_Downlink_Payload()
        MCU->>BTN: Cập nhật Relay PA1/PA2 & gửi ACK xác nhận ngược lên Telemetry
    end
```

### Các kỹ thuật xử lý trọng tâm trong Firmware:
1. **Đọc & Kiểm tra CRC-16 Modbus RTU (`Read_Soil_Sensor`)**:
   - Phát lệnh `{0x02, 0x03, 0x00, 0x00, 0x00, 0x09, 0x85, 0xF9}` đọc 9 thanh ghi liên tiếp từ địa chỉ `0x0000`.
   - Tính và kiểm tra mã **CRC-16 (`Modbus_CRC16`)** trên 21 bytes đầu trước khi giải mã số thực (`moisture / 10.0f`, `soil_temp / 10.0f` có xét số âm bù 2, `pH / 100.0f`, `EC, N, P, K, Salinity, TDS`).
2. **Giao tiếp I2C SHT30 Độ chính xác cao (`Read_SHT30`)**:
   - Gửi lệnh đo High Repeatability `{0x2C, 0x06}` tới địa chỉ `0x44 << 1`, đọc 6 bytes và quy đổi theo công thức chuẩn nhà sản xuất Sensirion:
     $$T\ (^\circ\text{C}) = -45.0 + 175.0 \times \frac{\text{rawTemp}}{65535.0}, \qquad RH\ (\%) = 100.0 \times \frac{\text{rawHum}}{65535.0}$$
3. **Đồng bộ Bơm 2 Chiều & Cơ chế `Smart_Delay` + `Grace Period 30s`**:
   - Trong suốt thời gian `Smart_Delay(ms)`, vi điều khiển quét chân `PA0` và bộ đệm `UART3` mỗi `1 ms` để bắt tức thì thao tác bấm nút của nông dân cũng như bản tin `+CMQTTRXSTART` từ ThingsBoard.
   - Sau khi bấm nút phần cứng tại ruộng, biến `btn_override_until = HAL_GetTick() + 30000` khóa tạm thời việc poll attribute cũ trong 30 giây nhằm tránh hiện tượng trạng thái cũ trên mây ghi đè ngược lại nút bấm vừa thao tác.

---

## 5. Software (Kiến trúc Phần mềm Backend, Cơ sở dữ liệu & Web App)

### 5.1. Sơ đồ Kiến trúc 5 Tầng & Cụm 8 Docker Microservices

```mermaid
graph TD
    subgraph T1 ["Tầng 1: Thiết bị Biên & Cổng IoT (Edge & IoT Cloud)"]
        HW["STM32F103 + RS485 9-in-1 + SHT30 + Relay Bơm"] -->|4G SIM7670C MQTT| TB["ThingsBoard Cloud (:1883 / HTTPS)"]
    end

    subgraph T2 ["Tầng 2: Cơ sở Dữ liệu & Lưu trữ Đa mô hình"]
        PG[("PostgreSQL 16 (:5432)<br/>18 Bảng Nghiệp vụ & Telemetry Replica")]
        RD[("Redis 7.2 (:6379)<br/>Cache, OTP & Action Tokens")]
        QD[("Qdrant Vector DB (:6333)<br/>smart_farm_knowledge & farm_memories")]
    end

    subgraph T3 ["Tầng 3: Máy chủ Nghiệp vụ FastAPI (:8000)"]
        API["FastAPI ASGI Server<br/>27 API Routers (/api/v1) + SSE + WebSocket (/voice/ws)"]
        WRK["Background Workers<br/>30s Telemetry Sync & 3s Rapid Pump Monitor"]
        SVC["Domain Services<br/>FAO-56 (pyfao56), Open-Meteo, DeviceCommandService,<br/>VietGAP C1-C4, Reports, Telemetry Replica Sync"]
        SEC["Zero-Trust Security & Guardrails<br/>5-Role RBAC + IoTSafetyInterlock + ActionConfirmation"]
        API <--> PG & RD & SVC
        SVC <--> SEC & TB & QD
        WRK <--> TB & PG
    end

    subgraph T4 ["Tầng 4: Nền tảng AI Agent, MCP, TinyML & Giọng nói"]
        AG["FarmAgent (Semantic Kernel)<br/>IntentRouter + SkillRouter (13 Skills) + 3-Stage Memory"]
        LLM["Ollama (:11434 Qwen2.5) / Azure OpenAI (GPT-5)"]
        TTS["CIT Voice Studio (:8001)<br/>VieNeu-TTS-v3-Nano 24kHz (11 Giọng đọc)"]
        EI["Edge Impulse Runner (:1337)<br/>4-Class Pineapple Disease TinyML"]
        MCP["Hybrid MCP Server (31 Internal Tools)<br/>+ Google Drive MCP & Notion MCP (72 External Tools)"]
        API <--> AG & TTS
        AG <--> LLM & MCP & SVC
        SVC <--> EI
    end

    subgraph T5 ["Tầng 5: Giao diện Người dùng & Cổng Truy cập"]
        FE["React 18 + Vite 8 + TailwindCSS (:3000)<br/>15 Giao diện Quản trị, Chat AI, Live Voice & 3D Simulator"]
        NGX["Nginx Reverse Proxy (:80) + Ngrok HTTPS Tunnel"]
        NGX -->|/api, /docs, /health| API
        NGX -->|/| FE
    end
```

### 5.2. Hệ thống 5 Phân quyền Người dùng (5-Role RBAC & Separation of Duties)

Hệ thống thực thi kiểm soát truy cập dựa trên vai trò (`backend/app/core/permissions.py`) đọc trực tiếp từ PostgreSQL theo từng request và cô lập chặt chẽ phạm vi nông trại (`require_farm_access` / `_enforce_farm_scope`):

| Vai trò (`UserRole`) | Phạm vi Dữ liệu (Scope) | Quyền hạn Nghiệp vụ & Nguyên tắc Phân tách Trách nhiệm (SoD) |
| :--- | :--- | :--- |
| **1. `ADMIN`** | Toàn hệ thống | Quản trị người dùng (`user.manage`), cấu hình & kiểm toán MCP (`mcp.manage`, `mcp.audit`), toàn quyền nông trại & thiết bị. **Lưu ý SoD**: `ADMIN` **không** có quyền `kb.approve` để bảo đảm tính độc lập học thuật của kho tri thức. |
| **2. `MANAGER`** (`FARM_MANAGER`) | Các nông trại được phân công (`UserFarmAssignment`) | Quản lý thông tin nông trại (`farm.manage`), thiết bị (`device.manage`), điều khiển máy bơm (`device.control`), xử lý cảnh báo (`alarm.manage`) và lập hồ sơ VietGAP C1–C4 (`vietgap.manage`). |
| **3. `EXPERT`** (`AGRICULTURAL_EXPERT`) | Kho tri thức Nông học & VietGAP | **Vai trò duy nhất** có thẩm quyền đối chiếu bản gốc/chuẩn hóa (`kb.review_content`) và phê duyệt xuất bản tài liệu kỹ thuật vào Qdrant RAG (`kb.approve`). |
| **4. `FARMER`** | Nông trại trực thuộc (`user.farm_id`) | Giám sát vi khí hậu (`telemetry.view`), điều khiển máy bơm qua xác nhận 2 bước (`device.control`), ghi nhật ký canh tác & VietGAP (`farm_log.create`, `vietgap.create`), sử dụng Trợ lý AI & Live Voice. |
| **5. `VIEWER`** | Nông trại được cấp quyền xem | Quyền **chỉ đọc (Read-only)** trên toàn bộ bảng điều khiển vi khí hậu, biểu đồ, nhật ký log, cảnh báo và tra cứu VietGAP. Bị chặn mọi thao tác ghi hoặc điều khiển phần cứng. |

### 5.3. Ghi Log Dữ liệu Vi Khí Hậu & 15 Phân hệ Giao diện Web App (`frontend/src/`)

- **Ghi Log Đồng bộ 2 Chiều & Hiển thị Nhật ký Vi Khí Hậu**:
  - Mọi điểm dữ liệu từ ThingsBoard Cloud được dịch vụ `telemetry_service.py` chuẩn hóa, bù khuyết chuỗi thời gian bằng thuật toán **Forward-Fill (LOCF)** và tự động lưu bản sao bền vững vào bảng `public.telemetry` của PostgreSQL (kèm cơ chế **PostgreSQL Offline Fallback** khi mất kết nối đám mây).
  - Trên giao diện **`/app/dashboard` (`FarmMonitoringDashboard.jsx`)**, ngoài các thẻ Cue Cards động và biểu đồ xu hướng đa trục, phân mục **B7: Nhật ký Ghi Log Dữ liệu Vi khí hậu & Quan trắc IoT** hiển thị bảng log chi tiết từng bản ghi theo thời gian thực (`dd-MM-yyyy HH:mm:ss`), trạm đo, đủ 10 chỉ số môi trường – đất – NPK – máy bơm, tự động gắn nhãn đánh giá ngưỡng sinh học dứa MD2 (*`Tối ưu (MD2)`*, *`Khóa an toàn (Ẩm ≥38%)`*, *`Cảnh báo ngưỡng`*, *`Bình thường`*) và cho phép **Xuất tệp CSV (UTF-8 BOM)**.
- **Danh mục 15 Giao diện & Tab Ứng dụng**:
  1. `/`: Landing Page giới thiệu giải pháp Smart Farm AIoT.
  2. `/login`: Compact Login Modal (Hỗ trợ Demo One-Click 5 vai trò, Google SSO, Quên mật khẩu OTP).
  3. `/app/dashboard`: Bảng điều khiển vi khí hậu thời gian thực, điều khiển bơm, bản đồ Leaflet, cân bằng nước FAO-56 & Bảng Nhật ký Log Vi khí hậu (B7).
  4. `/app/dashboard?tab=devices`: Quản lý trạm quan trắc IoT & thiết bị chấp hành ThingsBoard.
  5. `/app/dashboard?tab=analytics`: Phân tích xu hướng đa trục & thống kê tỷ lệ vận hành bơm (*Runtime Ratio %*).
  6. `/app/chat`: Không gian hội thoại AI Agent, Artifact Panel cho bảng biểu lớn, Cài đặt Trợ lý (Semantic Memory CRUD, Guardrails, 11 Giọng đọc TTS) & **Live Voice Modal**.
  7. `/app/knowledge`: Quản lý dự án & tài liệu tri thức, theo dõi hạn mức LlamaCloud Parser.
  8. `/app/review-queue`: Hàng đợi thẩm định & phê duyệt tài liệu 2 bước dành cho `AGRICULTURAL_EXPERT`.
  9. `/app/cultivation-records?tab=vietgap`: Sổ tay điện tử VietGAP Phụ lục C1 – C4 (TCVN 11892-1:2026).
  10. `/app/cultivation-records?tab=reports`: Lập lịch và kết xuất báo cáo định kỳ PDF / Excel.
  11. `/app/mcp-workspace`: Không gian quản trị 103 MCP Tools (31 Internal + 72 External), kết nối OAuth Notion/Google Drive & Execution Console.
  12. `/app/notifications`: Trung tâm cảnh báo hệ thống & quy tắc gửi cảnh báo tự động qua Gmail/SMTP.
  13. `/app/resources`: Quản trị nguồn lực trang trại, nhân sự và phân quyền 5 vai trò RBAC.
  14. `/app/docs`: Trung tâm tài liệu kỹ thuật, AI Observability (Waterfall Latency) & Bảng điều khiển Đánh giá Khoa học (`EvaluationDashboard`).
  15. `/traceability`: Cổng tra cứu truy xuất nguồn gốc nông sản công khai qua mã QR.

---

## 6. AI Platform (Nền tảng AI Agent, Hybrid RAG, MCP, TinyML & Live Voice)

### 6.1. Điều phối `FarmAgent`, 13 Agent Skills & Định tuyến Công cụ Tốc độ cao
- **Dual-LLM Runtime (`backend/app/agents/farm_agent.py`)**: Xây dựng trên **Microsoft Semantic Kernel**, hỗ trợ chuyển đổi tức thì giữa **Ollama Local SLM (`qwen2.5:1.5b` / `qwen2.5:3b`)** và **Azure OpenAI (`gpt-5`)**.
- **Kết hợp Fast-Path Deterministic Router & Dynamic BM25 Shortlist**:
  - `IntentRouter` + `SkillRouter` phân loại truy vấn vào 13 kỹ năng chuyên sâu (`backend/app/skills/*/SKILL.md`: `pineapple-md2-expert`, `irrigation-advisor`, `iot-control-safety`, `pineapple-disease-diagnosis`, `farm-data-acquisition`, `vietgap-traceability`, v.v.).
  - `ToolShortlistBuilder` sử dụng thuật toán **BM25 + Từ đồng nghĩa Nông học + Bộ lọc quyền RBAC** để rút gọn 103 công cụ xuống Top-K công cụ phù hợp nhất, tiết kiệm >80% token schema.
  - Hàm `_format_tool_evidence_for_qwen()` nén gọn kết quả JSON thô từ cảm biến thành bản tóm tắt tiếng Việt giàu tín hiệu (~120 tokens), giúp mô hình nhẹ `qwen2.5:1.5b` trên CPU phản hồi nhanh và chính xác 100% số liệu.

### 6.2. Kiến trúc Bộ nhớ 3 Tầng (3-Stage Agent Memory Architecture)
1. **Stage 1 — Hard Token-Budget Working Memory (`backend/app/memory/token_budget.py`)**: Dùng bộ mã hóa BPE `tiktoken` tính chính xác ngân sách token:
   $$\text{Available Budget} = \text{Context Window Max} - (\text{System} + \text{Skills} + \text{Tools} + \text{Memory Facts} + \text{Safety Buffer})$$
   Tự động cắt tỉa các đoạn RAG phụ và lịch sử hội thoại cũ để không bao giờ tràn cửa sổ ngữ cảnh.
2. **Stage 2 — Episodic Reflection Engine (`backend/app/memory/reflection_engine.py`)**: Tự động phản tư sau mỗi lượt thực thi công cụ theo bộ 4 `<Goal, Plan, Error/Outcome, Lesson Learned>`, lưu vào bảng `agent_reflections` và nạp làm mẫu **Few-Shot In-Context Learning** cho các truy vấn tương tự về sau.
3. **Stage 3 — Hybrid Vector Semantic Fact Memory (`backend/app/memory/vector_store.py`)**: Lưu trữ sự thật dài hạn về nông trại trong PostgreSQL `agent_memories` đồng bộ với Qdrant collection `farm_memories` (`BAAI/bge-m3`), cho phép người dùng **Xem / Thêm / Sửa / Xóa** từng dòng trực tiếp trong modal *Cài đặt Trợ lý*.

### 6.3. Danh mục 31 MCP Internal Tools & 72 External Tools
- **31 MCP Internal Tools (`backend/app/mcp/tools/`)**: Bao phủ 9 nhóm nghiệp vụ (*IoT & Telemetry*, *Phân tích thống kê & phát hiện dị biệt cảm biến*, *Thời tiết Open-Meteo*, *Cân bằng nước FAO-56*, *Chẩn đoán bệnh lá dứa TinyML*, *Hybrid RAG & Truy vấn bảng biểu/mục lục*, *VietGAP C1–C4 & QR Code*, *Quản trị người dùng*, *Điều khiển máy bơm HITL & Dừng khẩn cấp*).
- **72 MCP External Tools (`backend/app/mcp/client/`)**:
  - **9 Google Drive MCP Tools**: Tìm kiếm, đọc tài liệu, tạo thư mục, tải tệp và cập nhật phiên bản tài liệu nông trại.
  - **63 Notion MCP Tools**: Đồng bộ cơ sở dữ liệu Notion, trang nhật ký mùa vụ và báo cáo nhóm.

### 6.4. Đàm thoại Giọng nói Song công Thời gian thực (Live Voice & VieNeu-TTS 24kHz)
- **WebSocket Pipeline (`/api/v1/voice/ws` — `voice_stream.py`)**:
  - Nhận diện giọng nói liên tục với **Adaptive Silence VAD** (tự động chốt câu sau 750ms ngừng nói), chống tự ngắt lời do tiếng vọng loa.
  - **Sentence-Boundary TTS Pipelining**: Tách câu thông minh ngay khi LLM đang stream (bảo toàn số thập phân như `23.5%`) để tổng hợp âm thanh song song, đưa độ trễ câu nói đầu tiên xuống mức tối thiểu.
  - Tích hợp **CIT Voice Studio (`VieNeu-TTS-v3-Nano` 24kHz ONNX trên cổng `8001`)** với **11 nhân vật giọng đọc Bắc – Nam** (*Minh Quân, Ái Hân, Adam, Mỹ Duyên, Đức Trí, Hữu Quân, Xuân Tiên, Mai Anh, Trúc Ly, Anh Khôi, Mạnh Dũng*), hỗ trợ nghe thử trực tiếp và tự động fallback sang Web Speech API khi chạy ngoại tuyến.

---

## 7. File Structure (Cấu trúc Thư mục Mã nguồn)

```text
smart-farm-aiot/
├── .env.example                           # Mẫu cấu hình biến môi trường toàn hệ thống
├── docker-compose.yml                     # Điều phối 8 container microservices
├── docker/nginx/nginx.conf                # Cấu hình Nginx Reverse Proxy (Port 80, SSE & WebSocket)
├── PRE_BENCHMARK_SYSTEM_VALIDATION.md     # Báo cáo kiểm thử toàn diện hệ thống trước đánh giá RAGAS
├── README.md                              # Tài liệu tổng quan dự án (File hiện tại)
│
├── firmware/stm32/BANCHINH/               # Firmware Vi điều khiển STM32F103C8T6 (STM32CubeIDE / HAL C)
│   ├── BANCHINH.ioc                       # Cấu hình chân ngoại vi STM32CubeMX (UART1, UART3, I2C1, GPIO)
│   └── Core/Src/main.c                    # Đọc Modbus RS485 9-in-1 + SHT30, SIM7670C 4G MQTT, Relay & Nút PA0
│
├── backend/                               # Máy chủ Backend FastAPI (Python 3.11+)
│   ├── Dockerfile & requirements.txt
│   ├── alembic/versions/                  # 14 phiên bản Migration CSDL PostgreSQL
│   ├── scripts/                           # Scripts khởi tạo (seed_users.py, seed_farms.py, reindex_approved_docs.py)
│   ├── app/
│   │   ├── main.py                        # FastAPI Entrypoint & Lifespan (MCP sync, KB sync, BGE-M3 warmup, workers)
│   │   ├── agents/                        # FarmAgent, IntentRouter, SkillRouter, SkillRegistry, Handlers, Prompts
│   │   ├── api/v1/                        # 27 REST/SSE/WebSocket Routers (chat, voice_stream, speech, memory, ...)
│   │   ├── core/                          # Config, Async DB, Security JWT, 5-Role RBAC Permissions, ActionConfirmation
│   │   ├── guardrails/                    # IoTSafetyInterlock, GuardrailsEngine, CitationGuardrail, SensorGuardrail
│   │   ├── mcp/                           # MCP Server STDIO, ToolRegistry, BM25 Tool Search, 18 Tool Modules, OAuth Clients
│   │   ├── memory/                        # 3-Stage Memory (TokenBudgetManager, EpisodicReflectionEngine, VectorStore)
│   │   ├── models/                        # 28 SQLAlchemy 2.0 Async ORM Models
│   │   ├── rag/                           # Document Intelligence (Table Stitching, Figure, TOC), BGE-M3, Qdrant Hybrid Store
│   │   ├── services/                      # Domain Services (FAO-56 pyfao56, Open-Meteo, Telemetry Sync, DeviceCommand, VietGAP, Speech)
│   │   ├── skills/                        # 13 Agent Skills chuẩn SKILL.md
│   │   └── workers/                       # sensor_workers.py (30s Telemetry Sync & 3s Rapid Pump Monitor)
│   └── tests/                             # Bộ kiểm thử tự động Pytest (Unit, Integration, Security, RAG, Speech)
│
├── frontend/                              # Ứng dụng Web SaaS (React 18 + Vite 8 + TailwindCSS)
│   ├── Dockerfile & package.json
│   └── src/
│       ├── App.jsx                        # Định tuyến 15 trang công khai & bảo vệ (/app/*)
│       ├── components/                    # FarmMonitoringDashboard (B1-B7), VoiceConversationModal, FarmLocationMap, ...
│       ├── hooks/                         # useRealtimeVoice.js (Full-Duplex Live Voice), useTelemetry.js
│       ├── lib/                           # api.js (Axios JWT Refresh), toolDocs.js, mcpToolLocalization.js
│       ├── pages/                         # Dashboard, Chat, DeviceManagement, CultivationRecords, KnowledgeBase, ReviewQueue, ...
│       └── store/useStore.js              # Zustand Global State Management
│
├── docs/                                  # Bộ Tài liệu Kiến trúc Chuyên sâu (01 -> 08)
│   ├── README.md                          # Chỉ mục tài liệu kỹ thuật
│   ├── 01-system-architecture.md          # Kiến trúc 5 tầng & Hạ tầng Docker
│   ├── 02-iot-firmware-and-control.md     # Phần cứng, Firmware STM32 & Điều khiển Bơm Zero-Trust
│   ├── 03-ai-agent-and-mcp.md             # AI Agent, 13 Skills, 3-Stage Memory & Hybrid MCP
│   ├── 04-rag-and-document-intelligence.md# Hybrid RAG, Document Intelligence & Kiểm duyệt Chuyên gia
│   ├── 05-agronomy-disease-and-vietgap.md # Nông học FAO-56, Chẩn đoán bệnh Edge Impulse, VietGAP & Live Voice
│   ├── 06-database-security-and-frontend.md# CSDL PostgreSQL, 5-Role RBAC, REST API & React Frontend
│   ├── 07-installation-guide.md           # Hướng dẫn cài đặt, triển khai Docker/Local/Ngrok từ A-Z
│   └── 08-fao56-calculation.md            # Cơ sở toán học & Mô hình tính cân bằng nước FAO-56 Dứa MD2
│
├── knowledge_base/                        # Kho tài liệu nông học chuẩn hóa Dứa MD2 & Telemetry Snapshots
├── evaluation/                            # Khung Đánh giá Khoa học v2.0 (Gold Datasets, RAGAS, FAO-56 & Safety Benchmarks)
└── models/                                # Chứa file model TinyML Edge Impulse (pineapple_disease.eim)
```

---

## 8. Setup & Deployment (Hướng dẫn Cài đặt, Triển khai & Kiểm thử)

### 8.1. Yêu cầu Hệ thống
- **Hệ điều hành**: Windows 10/11 (WSL2), Linux (Ubuntu 22.04+) hoặc macOS.
- **Phần cứng**: CPU tối thiểu 4 luồng, RAM tối thiểu `8 GB` (khuyên dùng `12 GB – 16 GB`), ổ cứng trống `15 GB`.
- **Phần mềm**: Docker Desktop & Docker Compose v2; Python `3.11+` và Node.js `20.x` (nếu chạy Local Dev); STM32CubeIDE (nếu nạp firmware).

### 8.2. Triển khai Nhanh bằng Docker Compose (Khuyên dùng)

```bash
# 1. Sao chép file cấu hình môi trường
cp .env.example .env

# 2. Khởi chạy toàn bộ cụm 8 container dịch vụ
docker compose up -d --build

# 3. Tải mô hình ngôn ngữ cục bộ Qwen2.5:1.5b vào container Ollama
docker exec smartfarm-ollama ollama pull qwen2.5:1.5b

# 4. Chạy миграции CSDL Alembic & Khởi tạo tài khoản mẫu 5 phân quyền
docker exec smartfarm-backend alembic upgrade head
docker exec smartfarm-backend python scripts/seed_users.py
```

**Địa chỉ truy cập sau khi khởi chạy:**
- **Web App (Cổng chính qua Nginx Reverse Proxy)**: `http://localhost` (Port `80`)
- **Web App (Trực tiếp Vite Dev Server)**: `http://localhost:3000`
- **Backend OpenAPI / Swagger UI**: `http://localhost:8000/docs`
- **Qdrant Vector DB Dashboard**: `http://localhost:6333/dashboard`

### 8.3. Cấu hình Máy chủ Giọng nói Neural (`CIT Voice Studio` - VieNeu-TTS)
Để sử dụng 11 nhân vật giọng đọc Neural 24kHz trong **Live Voice** và nút **Nghe thử / Đọc to**:
1. Mở ứng dụng **CIT Voice Studio (v1.0.6+)** trên máy chủ host (mặc định lắng nghe tại `http://127.0.0.1:8001` với engine `VieNeu-TTS-v3-Nano`).
2. Container `smartfarm-backend` sẽ tự động nhận diện máy chủ qua `http://host.docker.internal:8001` (kiểm tra tại `GET http://localhost:8000/api/v1/speech/config`). Nếu CIT Voice Studio tắt, hệ thống tự động chuyển về giọng đọc Web Speech API của trình duyệt.

### 8.4. Public Ứng dụng ra Internet bằng Ngrok (Phục vụ Demo Di động, Quét QR & Live Voice HTTPS)

```powershell
# 1. Đăng ký Authtoken (chỉ cần chạy 1 lần đầu tiên)
.\ngrok.exe config add-authtoken <YOUR_NGROK_AUTHTOKEN>

# 2. Mở HTTPS Tunnel trỏ thẳng vào cổng 80 của Nginx Reverse Proxy
.\ngrok.exe http 80
```
> **Lưu ý**: Luôn trỏ ngrok vào **cổng 80 (Nginx)** để hợp nhất cả Frontend, REST API `/api/v1/*` và luồng WebSocket `/api/v1/voice/ws` trên cùng một tên miền HTTPS (`https://<subdomain>.ngrok-free.app`), giúp trình duyệt trên điện thoại cấp quyền Microphone cho Live Voice và Camera cho quét mã QR.

### 8.5. Hướng dẫn Truy cập & Quản trị Cơ sở Dữ liệu Vector Qdrant

Hệ thống chạy container **`smartfarm-qdrant`** mở cổng REST API / Web UI tại **`6333`** và cổng gRPC tại **`6334`**, quản lý 2 Collections tách biệt hoàn toàn về mục đích nghiệp vụ và phạm vi cô lập dữ liệu:

#### Bảng So sánh Chi tiết 2 Collections trong Qdrant (`smart_farm_knowledge` vs. `farm_memories`)

| Tiêu chí So sánh | **`smart_farm_knowledge`** (Kho Tri thức Nông học RAG) | **`farm_memories`** (Bộ nhớ Ngữ nghĩa Dài hạn của AI Agent) |
| :--- | :--- | :--- |
| **1. Mục đích cốt lõi** | Lưu trữ **tri thức khoa học, quy chuẩn kỹ thuật & pháp lý dùng chung** (Quy trình canh tác dứa MD2, tiêu chuẩn VietGAP TCVN 11892-1:2026, danh mục thuốc BVTV, bảng liều lượng phân bón) để phục vụ truy hồi **Hybrid RAG** và chống ảo giác (`CitationGuardrail`). | Lưu trữ **ký ức cá nhân hóa & ngữ cảnh thực tế của từng nông dân / từng nông trại** (đặc điểm thổ nhưỡng lô đất, ngày xuống giống, tiền sử sâu bệnh, thói quen canh tác và bài học tự phản tư `ReflectionEngine`). |
| **2. Nguồn dữ liệu đầu vào** | Các tài liệu PDF / DOCX / Markdown được tải lên tại trang **Kho Tri Thức (`/app/knowledge`)** và đã được Chuyên gia Nông học (`EXPERT`) thẩm định & nhấn **Phê duyệt (`APPROVED`)** tại trang `/app/review-queue`. | Tự động trích xuất ngầm sau mỗi cuộc hội thoại tại `/app/chat` (Stage 1 Extractor -> Stage 2 Consolidator -> Stage 3 Reflection) hoặc người dùng thêm/sửa trực tiếp trong hộp thoại **Bộ nhớ AI**. |
| **3. Phạm vi truy cập (Scope)** | **Toàn hệ thống (Global Shared Knowledge)**: Mọi người dùng và AI Agent đều tra cứu chung nguồn tri thức chuẩn đã được kiểm duyệt. | **Cô lập tuyệt đối theo Người dùng & Nông trại (Multi-Tenant Isolation)**: Bắt buộc lọc cứng theo `user_id` và `farm_id` (chống rò rỉ ký ức giữa các nông trại). |
| **4. Cấu hình Vector** | **Hybrid Vector**: Dense `dense` (`BAAI/bge-m3`, `1024` chiều, `Cosine`) + Sparse `sparse` (BM25 từ khóa kỹ thuật). | **Hybrid Vector**: Dense `dense` (`BAAI/bge-m3`, `1024` chiều, `Cosine`) + Sparse `sparse` (BM25 thực thể nông trại). |
| **5. Lược đồ Payload (Payload Schema)** | `doc_id`, `chunk_type`, `crop`, `cultivar`, `growth_stage`, `topic`, `claim_type`, `evidence_level`, `variety_specificity`, `source_type`, `source_organization`, `parent_id`, `language`. | `memory_id`, `user_id`, `farm_id`, `memory_type` (`fact`, `episodic`, `preference`, `reflection`), `subject`, `status` (`active`, `superseded`, `archived`). |
| **6. Module & MCP Tool sử dụng** | `KnowledgeRetriever` (`backend/app/rag/retrieval/retriever.py`), công cụ MCP `knowledge.search_kb`, `document.get_with_chunks`. | `MemoryVectorStore` & `MemoryRetriever` (`backend/app/memory/vector_store.py`, `retriever.py`), bơm ngữ cảnh vào System Prompt của `FarmAgent`. |
| **7. Bảng PostgreSQL song hành** | Đồng bộ 1-1 với bảng `knowledge_documents` & `knowledge_chunks` (qua trường `qdrant_point_id`). | Đồng bộ 1-1 với bảng `user_memories` & `agent_reflections`. |

#### Cách 1: Truy cập Giao diện Đồ họa Qdrant Web UI Dashboard (Khuyên dùng)
1. Mở trình duyệt và truy cập: **[http://localhost:6333/dashboard](http://localhost:6333/dashboard)**
2. Tại mục **Collections** (thanh menu bên trái):
   - Nhấn vào **`smart_farm_knowledge`** hoặc **`farm_memories`** để xem danh sách toàn bộ các **Points (Vectors)**, cấu hình chiều vector (`1024`, khoảng cách `Cosine`) và toàn bộ trường **Payload Metadata** (`doc_id`, `title`, `heading`, `section_path`, `text`, `chunk_type`, `trust_tier`, `approval_status`).
3. Tại mục **Console** (biểu tượng `>_` bên trái trên Qdrant Dashboard): Bạn có thể chạy trực tiếp các truy vấn REST để lọc hoặc kiểm tra chunks theo tài liệu:
   ```http
   POST collections/smart_farm_knowledge/points/scroll
   {
     "limit": 10,
     "with_payload": true,
     "with_vector": false
   }
   ```
4. Tại mục **Visualize**: Trực quan hóa phân bố không gian vector 2D/3D theo `document_type` hoặc `heading`.

#### Cách 2: Truy cập qua REST API (PowerShell / Terminal / Postman)
```bash
# 1. Liệt kê danh sách tất cả Collections đang có trong Qdrant
curl http://localhost:6333/collections

# 2. Xem chi tiết cấu hình Vector, số lượng Points & trạng thái Index của kho tri thức
curl http://localhost:6333/collections/smart_farm_knowledge

# 3. Xem chi tiết Collection bộ nhớ dài hạn của AI Agent
curl http://localhost:6333/collections/farm_memories

# 4. Lấy thử 5 phân đoạn (chunks) kèm toàn bộ metadata từ smart_farm_knowledge
curl -X POST http://localhost:6333/collections/smart_farm_knowledge/points/scroll \
  -H "Content-Type: application/json" \
  -d "{\"limit\": 5, \"with_payload\": true, \"with_vector\": false}"
```

#### Cách 3: Truy cập bằng Python (`qdrant-client`) từ Backend / Script
```python
from qdrant_client import QdrantClient

# Kết nối từ máy Host (localhost:6333) hoặc từ trong Docker (http://qdrant:6333)
client = QdrantClient(url="http://localhost:6333")

# Kiểm tra danh sách collections và tổng số chunks đã vector hóa
collections = client.get_collections()
print("Collections:", [c.name for c in collections.collections])

kb_info = client.get_collection("smart_farm_knowledge")
print("Tổng số vector chunks trong smart_farm_knowledge:", kb_info.points_count)
```

### 8.6. Tài khoản Mẫu & 5 Phân quyền RBAC

| Vai trò (`UserRole`) | Email Đăng nhập | Mật khẩu Mẫu | Phạm vi Quyền hạn |
| :--- | :--- | :--- | :--- |
| **`ADMIN`** | `admin@smartfarm.com` *(hoặc `admin@gmail.com`)* | `Password123!` | Quản trị toàn hệ thống, người dùng, MCP Workspace, tất cả nông trại |
| **`MANAGER`** | `manager@smartfarm.com` | `Password123!` | Quản lý nông trại được giao, thiết bị IoT, điều khiển bơm, VietGAP |
| **`EXPERT`** | `expert@smartfarm.com` | `Password123!` | Chuyên gia nông học: Thẩm định & phê duyệt tài liệu tri thức (`kb.approve`) |
| **`FARMER`** | `farmer@smartfarm.com` | `Password123!` | Vận hành nông trại, theo dõi cảm biến, bật/tắt bơm, ghi sổ VietGAP |
| **`VIEWER`** | `viewer@smartfarm.com` | `Password123!` | Tài khoản quan sát chỉ đọc (Read-only) |

### 8.7. Kiểm thử Tự động & Đánh giá Khoa học (`evaluation/`)

```bash
# Chạy bộ kiểm thử tích hợp Điều khiển Bơm, Bảo mật P0 & Document Intelligence
docker exec smartfarm-backend pytest tests/integration/test_pump_control_integration.py tests/remediation/test_p0_security.py -v
docker exec smartfarm-backend pytest tests/document_intelligence/ tests/test_agent_fixes.py -v

# Chạy bộ Khung Đánh giá Khoa học v2.0 (FAO-56, Safety Interlock, Hybrid Retrieval & Agent Audit)
python evaluation/cli.py validate-datasets
python evaluation/cli.py run-fao56
python evaluation/cli.py run-safety
python evaluation/cli.py run-retrieval
python evaluation/tests/run_agent_audit.py
```

---

## 9. Author (Tác giả & Thông tin Liên hệ)

- **Tác giả thực hiện**: **Nguyễn Ánh** (`ashine92`)
- **Email**: `nguyenatm0902@gmail.com`
- **GitHub Repository**: [https://github.com/ashine92/Smart-Farm-AIoT](https://github.com/ashine92/Smart-Farm-AIoT)
- **Đề tài**: *Nghiên cứu và Phát triển Hệ thống AIoT Tích hợp AI Agent Hỗ trợ Ra quyết định trong Quản lý Canh tác (Ứng dụng cho Vùng trồng Dứa MD2)*
- **Năm hoàn thành**: 2026

---
*© 2026 Smart Farm AIoT Project. All Rights Reserved.*
