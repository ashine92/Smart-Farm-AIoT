# 01. Kiến Trúc Tổng Thể & Hạ Tầng Triển Khai (System Architecture & Infrastructure)

## 1. Project Description & Nguyên Tắc Thiết Kế Tổng Thể

Hệ thống **Smart Farm AIoT** được kiến trúc theo mô hình **5 tầng phân tách trách nhiệm (5-Tier Layered Architecture)** kết hợp **Cụm 8 Microservices đóng gói Docker**, đảm bảo:
1. **Tính tin cậy thời gian thực (Real-time Reliability)**: Dữ liệu vi khí hậu từ biên IoT (`STM32F103 + SIM7670C`) được đồng bộ liên tục qua ThingsBoard Cloud và sao lưu bền vững xuống PostgreSQL (`public.telemetry`), có cơ chế tự động chuyển đổi dự phòng (`Offline Fallback`) khi mất kết nối mạng.
2. **Phân tách Nguồn Sự thật (Source-of-Truth Separation)**: Các mô hình ngôn ngữ lớn (LLM) chỉ đóng vai trò điều phối công cụ và tổng hợp ngôn ngữ tự nhiên; mọi phép tính cân bằng nước FAO-56, đọc cảm biến, trích xuất bảng biểu định lượng và kiểm tra an toàn phần cứng đều do các module Python xác định (deterministic) thực thi.
3. **An toàn Phần cứng Tuyệt đối (Zero-Trust Hardware Safety)**: Mọi lệnh điều khiển máy bơm đều bị kiểm soát bởi 4 vai trò phân quyền RBAC, khóa liên động nông học (`IoTSafetyInterlock`: khóa khi ẩm đất $\ge 38\%$ hoặc mưa dự báo $\ge 15\text{ mm}$) và xác nhận 2 bước (`Human-in-the-Loop`).

---

## 2. Sơ Đồ Kiến Trúc 5 Tầng (5-Tier Architecture Diagram)

```mermaid
graph TD
    subgraph T1 ["1. Tầng Thiết bị Cận biên (Edge Hardware & Firmware)"]
        S1["Cảm biến đất 9-in-1 (Modbus RTU RS485 - Slave 0x02)"] --> MCU["STM32F103C8T6 (HAL C)<br/>firmware/stm32/BANCHINH"]
        S2["Cảm biến SHT30 (I2C1 - 0x44)"] --> MCU
        BTN["Nút nhấn cơ học PA0 & Relay Bơm PA1/PA2"] <--> MCU
        MCU -->|UART3 AT Commands / SIM7670C 4G LTE| TB["ThingsBoard Cloud<br/>eu.thingsboard.cloud:1883"]
    end

    subgraph T2 ["2. Tầng Hạ tầng Dữ liệu & Lưu trữ Đa mô hình"]
        PG[("PostgreSQL 16 (:5432)<br/>18 Bảng Nghiệp vụ, 4-Role RBAC, VietGAP, Telemetry Replica")]
        RD[("Redis 7.2 (:6379)<br/>Cache, OTP & Action Confirmation Tokens")]
        QD[("Qdrant Vector DB (:6333/:6334)<br/>smart_farm_knowledge & farm_memories")]
        OL["Ollama (:11434)<br/>Local SLM (qwen2.5:1.5b)"]
    end

    subgraph T3 ["3. Tầng Máy chủ Nghiệp vụ Trung tâm (FastAPI :8000)"]
        API["FastAPI App (app/main.py)<br/>27 API Routers (/api/v1) + SSE + WebSocket (/voice/ws)"]
        WRK["Async Background Workers<br/>30s Telemetry Sync & 3s Rapid Pump Monitor"]
        DOM["Domain Services<br/>FAO-56 (pyfao56), Open-Meteo, Telemetry Replica Sync,<br/>DeviceCommand, VietGAP C1-C4, Reports, Speech"]
        GRD["Guardrails & Zero-Trust Safety<br/>4-Role RBAC, ActionConfirmation, IoTSafetyInterlock"]
        API <--> PG & RD & DOM
        DOM <--> GRD & TB & QD
        WRK <--> TB & PG
    end

    subgraph T4 ["4. Tầng Nền tảng AI Agent, MCP, TinyML & Giọng nói"]
        AG["FarmAgent (Microsoft Semantic Kernel)<br/>IntentRouter + SkillRouter (13 Skills) + 3-Stage Memory"]
        AZ["Azure OpenAI (GPT-5)"]
        TTS["CIT Voice Studio (:8001)<br/>VieNeu-TTS-v3-Nano 24kHz (11 Nhân vật Giọng đọc)"]
        EI["Edge Impulse Container (:1337)<br/>4-Class Pineapple Disease TinyML"]
        MCP["Hybrid MCP Server (31 Internal Tools)<br/>+ Google Drive MCP & Notion MCP (72 External Tools)"]
        API <--> AG & TTS
        AG <--> OL & AZ & DOM & MCP
        DOM <--> EI
    end

    subgraph T5 ["5. Tầng Giao diện Người dùng & Cổng Truy cập"]
        FE["React 18 + Vite 8 + TailwindCSS (:3000)<br/>15 Giao diện Quản trị, Bảng Log Vi khí hậu B7, Live Voice"]
        NGX["Nginx Reverse Proxy (:80) + Ngrok HTTPS Tunnel"]
        NGX -->|/api/, /docs, /health| API
        NGX -->|/| FE
    end
```

---

## 3. Kiến Trúc Cụm 8 Dịch Vụ Docker (`docker-compose.yml`) & Dịch Vụ Host

Hệ thống được điều phối qua 8 container trên mạng cầu nối `smartfarm` kết hợp dịch vụ Neural TTS trên cổng `8001`:

| STT | Dịch vụ | Container Name | Image / Build Context | Cổng (Port) | Vai trò Kỹ thuật trong Hệ thống |
| :---: | :--- | :--- | :--- | :---: | :--- |
| 1 | `postgres` | `smartfarm-postgres` | `postgres:16-alpine` | `5432` | CSDL quan hệ chính (18 bảng nghiệp vụ, `asyncpg`, lưu trữ bản sao chuỗi vi khí hậu `public.telemetry`) |
| 2 | `redis` | `smartfarm-redis` | `redis:7-alpine` | `6379` | Bộ nhớ đệm tốc độ cao, quản lý mã OTP quên mật khẩu và hàng đợi tác vụ |
| 3 | `qdrant` | `smartfarm-qdrant` | `qdrant/qdrant:latest` | `6333`, `6334` | Cơ sở dữ liệu Vector Hybrid (Dense 1024-dim `BAAI/bge-m3` + Sparse BM25) cho RAG & Semantic Memory |
| 4 | `ollama` | `smartfarm-ollama` | `ollama/ollama:latest` | `11434` | Động cơ suy luận LLM cục bộ (`qwen2.5:1.5b` ghim cố định trên RAM với `OLLAMA_KEEP_ALIVE=-1`) |
| 5 | `pineapple-disease-inference` | `smartfarm-disease-inference` | Edge Impulse Linux Runner | `1337` (nội bộ) | Container suy luận TinyML độc lập phân loại 4 nhãn bệnh lá dứa từ model `.eim` |
| 6 | `backend` | `smartfarm-backend` | `./backend/Dockerfile` | `8000` | Máy chủ FastAPI cung cấp 231 routes (`/api/v1/*`), SSE Chat Stream, WebSocket Live Voice & Background Workers |
| 7 | `frontend` | `smartfarm-frontend` | `./frontend/Dockerfile` | `3000` | Ứng dụng Web SaaS React 18 + Vite 8 + TailwindCSS |
| 8 | `nginx` | `smartfarm-nginx` | `nginx:alpine` | `80` | Cổng Reverse Proxy hợp nhất giao diện Web, REST API, SSE và WebSocket; điểm cuối cho Ngrok HTTPS Tunnel |
| 9 | `cit-voice-studio` *(Host/Docker)* | `CIT-Voice-Studio` | `VieNeu-TTS-v3-Nano (ONNX)` | `8001` | Máy chủ tổng hợp giọng nói Neural tiếng Việt 24kHz thời gian thực (11 nhân vật giọng đọc Bắc – Nam) |

---

## 4. Cấu Hình Cổng Reverse Proxy Nginx (`docker/nginx/nginx.conf`)

- **Hợp nhất Giao thức trên Cổng 80**: Sử dụng Docker DNS resolver nội bộ (`127.0.0.11 valid=10s`) để tự động cập nhật địa chỉ IP khi container khởi động lại.
- **Hỗ trợ Tải Tệp Lớn & Luồng Thời Gian Thực**:
  - `client_max_body_size 500M` và `proxy_read_timeout 300s` phục vụ tải lên giáo trình/tài liệu PDF nông học dung lượng lớn.
  - Cấu hình `Connection "upgrade"` và tắt bộ đệm (`proxy_buffering off`, `X-Accel-Buffering: no`) cho các luồng **Server-Sent Events (`/api/v1/chat/stream`)**, **Streaming TTS (`/api/v1/speech/stream`)** và **Full-Duplex Voice WebSocket (`/api/v1/voice/ws`)**.

---

## 5. Vòng Đời Khởi Động Máy Chủ Backend (`backend/app/main.py`)

Hàm quản lý vòng đời `lifespan(app)` thực hiện tuần tự 7 bước khởi tạo an toàn:
1. **Structured Logging**: Khởi tạo hệ thống ghi log định dạng JSON/Console phục vụ Observability.
2. **MCP Tool Registration**: Gọi `register_all_tools()` nạp toàn bộ 31 công cụ nội bộ vào `tool_registry`.
3. **Database Initialization**: Kiểm tra kết nối bất đồng bộ tới PostgreSQL 16 (`init_db()`).
4. **Database MCP Catalog Sync**: Đồng bộ metadata của 31 công cụ nội bộ và 72 công cụ ngoài (Google Drive, Notion) vào bảng `mcp_tools`.
5. **Knowledge Base Auto-Sync**: Quét thư mục `knowledge_base/` và đồng bộ các tài liệu chuẩn hóa đã duyệt vào Qdrant collection `smart_farm_knowledge`.
6. **BGE-M3 Background Warm-up**: Khởi chạy tác vụ nền nạp trước mô hình embedding `BAAI/bge-m3` lên RAM để loại bỏ độ trễ cold-start ở truy vấn đầu tiên.
7. **Real-Time IoT Workers**:
   - `recommendation_worker.start()`: Phân tích tự động khuyến nghị canh tác.
   - `thingsboard_snapshot_service.start()`: Lưu snapshot telemetry định kỳ.
   - `fetch_and_broadcast_live_data()`: Đồng bộ telemetry ThingsBoard mỗi **30 giây** và ghi log vào bảng `public.telemetry`.
   - `monitor_pump_state_rapidly()`: Giám sát trạng thái đóng/mở máy bơm chu kỳ nhanh **3 giây** để phát hiện tức thì thao tác bấm nút cơ học tại ruộng.
