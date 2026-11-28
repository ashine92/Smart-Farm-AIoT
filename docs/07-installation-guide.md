# 07. Hướng dẫn Cài đặt, Triển khai Docker, CIT Voice Studio & Ngrok HTTPS

Tài liệu này hướng dẫn từng bước cách cài đặt, cấu hình biến môi trường, khởi chạy cụm **8 Docker Microservices**, nạp dữ liệu mẫu với **5 tài khoản phân quyền RBAC**, kích hoạt máy chủ giọng nói thần kinh **CIT Voice Studio (`VieNeu-TTS-v3-Nano`)**, nạp firmware **STM32F103C8T6**, và mở đường hầm **Ngrok HTTPS** để demo trực tiếp trên điện thoại di động.

---

## 1. Yêu cầu Hệ thống (Prerequisites)

### 1.1. Phần mềm & Công cụ
- **Hệ điều hành**: Windows 10/11 (WSL2), Ubuntu 22.04+, hoặc macOS.
- **Docker & Docker Compose**: Docker Desktop `>= 4.25` (hỗ trợ Compose v2).
- **Python**: `>= 3.11` (nếu chạy Backend hoặc CIT Voice Studio trực tiếp trên máy host).
- **Node.js**: `>= 20.x` & `npm >= 10.x` (nếu chạy Frontend Vite ở chế độ Local Dev).
- **Ollama** (Tuỳ chọn cho Local LLM): Cài đặt Ollama và tải mô hình nhẹ `ollama pull qwen2.5:1.5b` hoặc `ollama pull qwen2.5:3b`.
- **Ngrok** (Tuỳ chọn để demo qua Internet / Điện thoại): `ngrok >= 3.x`.

### 1.2. Phần cứng IoT (Khi kết nối Node Thực tế)
- Vi điều khiển **STM32F103C8T6**, mạch nạp **ST-Link V2** và phần mềm **STM32CubeIDE**.
- Cảm biến đất **RS485 Modbus RTU 9-in-1** + module chuyển đổi **MAX485**.
- Cảm biến nhiệt ẩm không khí **SHT30 (I2C)**.
- Module **SIM7670C 4G LTE** kèm thẻ SIM có kết nối dữ liệu 4G và nguồn cấp xung `5V-2A`.

---

## 2. Cấu hình Biến Môi trường (`.env`)

Tại thư mục gốc của dự án (`smart-farm-aiot/`), sao chép tệp `.env.example` thành `.env`:

```bash
cp .env.example .env
```

Mở tệp `.env` và kiểm tra/cập nhật các nhóm thông số quan trọng sau:

```dotenv
# ============================================================================
# 1. CƠ SỞ DỮ LIỆU & LƯU TRỮ (POSTGRESQL 16, REDIS 7, QDRANT)
# ============================================================================
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
POSTGRES_DB=smart_farm
DATABASE_URL=postgresql+asyncpg://postgres:postgres@postgres:5432/smart_farm
REDIS_URL=redis://redis:6379/0
QDRANT_HOST=qdrant
QDRANT_PORT=6333

# ============================================================================
# 2. BẢO MẬT & XÁC THỰC JWT (5-ROLE RBAC)
# ============================================================================
SECRET_KEY=smart-farm-aiot-super-secret-jwt-key-2026
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=1440

# ============================================================================
# 3. THINGSBOARD CLOUD & ĐỒNG BỘ IOT 2 CHIỀU
# ============================================================================
THINGSBOARD_URL=https://eu.thingsboard.cloud
THINGSBOARD_USERNAME=your_thingsboard_email@example.com
THINGSBOARD_PASSWORD=your_thingsboard_password
THINGSBOARD_DEVICE_ID=your_device_uuid
THINGSBOARD_DEVICE_TOKEN=h3ps3763222938472285

# ============================================================================
# 4. NỀN TẢNG AI ĐA MÔ HÌNH (GEMINI, OPENAI, OLLAMA) & LLAMACLOUD
# ============================================================================
GEMINI_API_KEY=your_gemini_api_key_here
OPENAI_API_KEY=your_openai_api_key_here
OLLAMA_BASE_URL=http://host.docker.internal:11434
DEFAULT_LLM_PROVIDER=ollama
DEFAULT_LLM_MODEL=qwen2.5:1.5b
LLAMA_CLOUD_API_KEY=llx-your_llamacloud_api_key

# ============================================================================
# 5. GIỌNG NÓI THẦN KINH (CIT VOICE STUDIO - VIENEU-TTS-V3-NANO)
# ============================================================================
CIT_VOICE_STUDIO_URL=http://host.docker.internal:8001
DEFAULT_TTS_VOICE=Binh
```

---

## 3. Khởi chạy Hệ thống bằng Docker Compose (Khuyên dùng)

### Bước 1: Build và Khởi chạy Cụm 8 Containers
```bash
docker compose up -d --build
```

Kiểm tra trạng thái hoạt động của các container:
```bash
docker compose ps
```

| Tên Container | Cổng ánh xạ (Host -> Container) | Vai trò |
| :--- | :---: | :--- |
| **`smart-farm-gateway`** | `80:80` | Cổng vào duy nhất (Nginx Reverse Proxy định tuyến `/`, `/api/`, `/api/v1/voice/ws`) |
| **`smart-farm-frontend`** | `5173:80` (Nội bộ) | Giao diện Web App React 18 + Vite 8 |
| **`smart-farm-backend`** | `8000:8000` | Máy chủ FastAPI, FarmAgent, 31 Internal MCP Tools, IoT Sync Daemon |
| **`smart-farm-postgres`** | `5432:5432` | Cơ sở dữ liệu quan hệ PostgreSQL 16 (28 bảng ORM + `public.telemetry`) |
| **`smart-farm-qdrant`** | `6333:6333` | Cơ sở dữ liệu Vector Qdrant (`BAAI/bge-m3` 1024 chiều) |
| **`smart-farm-redis`** | `6379:6379` | Bộ nhớ đệm Redis 7 |
| **`smart-farm-edge-impulse`**| `1337:1337` | Máy chủ suy luận TinyML chẩn đoán 4 lớp bệnh lá dứa |
| **`smart-farm-cloudflared`** | Nội bộ | Dịch vụ đường hầm Cloudflared (tuỳ chọn) |

### Bước 2: Chạy Migration Alembic & Khởi tạo 5 Tài khoản Phân quyền (Seeding)
Hệ thống tự động thực thi `alembic upgrade head` khi container `backend` khởi động. Để nạp dữ liệu mẫu (bao gồm 5 tài khoản phân quyền RBAC, hồ sơ cây dứa MD2, nhật ký VietGAP mẫu và dữ liệu vi khí hậu ban đầu):

```bash
docker compose exec backend python -m app.db.seed
```

Sau khi seed thành công, bạn có thể đăng nhập tại **[http://localhost/login](http://localhost/login)** với **5 tài khoản phân quyền chuẩn**:

| Vai trò (Role) | Tên đăng nhập (`username`) | Email | Mật khẩu mặc định |
| :--- | :--- | :--- | :--- |
| **`ADMIN`** | `admin` | `admin@smartfarm.vn` | `admin123` |
| **`MANAGER`** | `manager` | `manager@smartfarm.vn` | `manager123` |
| **`EXPERT`** | `expert` | `expert@smartfarm.vn` | `expert123` |
| **`FARMER`** | `farmer` | `farmer@smartfarm.vn` | `farmer123` |
| **`VIEWER`** | `viewer` | `viewer@smartfarm.vn` | `viewer123` |

---

## 4. Khởi chạy Máy chủ Giọng nói Thần kinh `CIT Voice Studio` (`:8001`)

Để sử dụng 11 giọng đọc nhân vật tiếng Việt chất lượng cao (`VieNeu-TTS-v3-Nano` 24kHz) cho tính năng **"Nghe thử"**, **"Đọc to"** và chế độ đàm thoại trực tiếp **Live Voice**, hãy khởi chạy dịch vụ `CIT Voice Studio` trên cổng `8001` của máy host:

```bash
# Kiểm tra dịch vụ CIT Voice Studio đang lắng nghe tại cổng 8001
curl http://localhost:8001/health
```
- Khi `CIT Voice Studio` hoạt động tại `http://localhost:8001`, container `backend` sẽ kết nối qua `http://host.docker.internal:8001` để tổng hợp âm thanh WAV 24,000 Hz cho cả 11 nhân vật (`Binh`, `Tuyen`, `Nguyen`, `Son`, `Vinh`, `Doan`, `Ly`, `Ngoc`, `Huong`, `Dung`, `uyen`).
- Nếu máy chủ `:8001` tạm thời tắt, hệ thống sẽ tự động kích hoạt cơ chế **Fallback** sang `Edge-TTS` (`vi-VN-NamMinhNeural` / `vi-VN-HoaiMyNeural`) để đảm bảo tính năng giọng nói luôn hoạt động liên tục.

---

## 5. Mở Đường hầm Ngrok HTTPS để Demo trên Điện thoại & Live Voice

Trình duyệt trên điện thoại di động (iOS Safari / Android Chrome) bắt buộc trang web phải chạy trên giao thức bảo mật **HTTPS** (Secure Context) mới cấp quyền truy cập **Microphone (`navigator.mediaDevices.getUserMedia`)** cho chế độ **Live Voice** và **Camera** để chụp ảnh bệnh lá dứa.

Do toàn bộ Frontend, REST API (`/api/v1/*`), SSE Streaming và WebSocket (`/api/v1/voice/ws`) đều đã được hợp nhất qua cổng **Nginx Gateway (`Port 80`)**, bạn chỉ cần mở **một đường hầm Ngrok duy nhất** vào cổng `80`:

```bash
ngrok http 80
```

Ngrok sẽ cấp một địa chỉ HTTPS công khai, ví dụ:
```text
Forwarding    https://a1b2-c3d4-e5f6.ngrok-free.app -> http://localhost:80
```
- Mở đường dẫn `https://a1b2-c3d4-e5f6.ngrok-free.app` trên điện thoại hoặc máy tính bảng ở bất kỳ mạng 4G/Wi-Fi nào.
- Mọi kết nối API, luồng SSE Chat và WebSocket Live Voice (`wss://.../api/v1/voice/ws`) sẽ tự động định tuyến qua cùng domain HTTPS mà không cần cấu hình lại CORS hay mở thêm cổng phụ.

---

## 5.5. Hướng dẫn Truy cập & Kiểm tra Cơ sở Dữ liệu Vector Qdrant (`:6333`)

Container **`smartfarm-qdrant`** mở cổng REST API & Web Dashboard tại `6333` và cổng gRPC tại `6334`, lưu trữ 2 Collections tách biệt:

| Tiêu chí | **`smart_farm_knowledge`** (Kho Tri thức Nông học RAG) | **`farm_memories`** (Bộ nhớ Ngữ nghĩa Dài hạn AI Agent) |
| :--- | :--- | :--- |
| **Vai trò** | Lưu trữ các phân đoạn (`chunks`) từ tài liệu kỹ thuật canh tác dứa MD2, tiêu chuẩn VietGAP, danh mục thuốc BVTV dùng chung toàn hệ thống. | Lưu trữ ký ức cá nhân hóa của từng nông dân & từng nông trại (đặc điểm lô đất, lịch sử bón phân/sâu bệnh, thói quen canh tác, bài học phản tư `reflection`). |
| **Thời điểm ghi vào Qdrant** | Chỉ khi Chuyên gia Nông học (`EXPERT`) nhấn **Phê duyệt (`APPROVED`)** tài liệu tại trang `/app/review-queue`. | Tự động trích xuất sau mỗi lượt hội thoại `/app/chat` (Kiến trúc Bộ nhớ 3 tầng) hoặc khi người dùng thêm/sửa trong mục **Bộ nhớ AI**. |
| **Phạm vi cô lập** | **Dùng chung toàn hệ thống (Global)** cho mọi truy vấn kiến thức nông học. | **Cô lập theo từng tài khoản & nông trại** (lọc bắt buộc theo `user_id` và `farm_id`). |
| **Cấu trúc Vector** | Hybrid: `dense` (`1024` chiều `BAAI/bge-m3`, `Cosine`) + `sparse` (BM25). | Hybrid: `dense` (`1024` chiều `BAAI/bge-m3`, `Cosine`) + `sparse` (BM25). |
| **Các trường Payload được đánh chỉ mục** | `doc_id`, `chunk_type`, `crop`, `cultivar`, `growth_stage`, `topic`, `claim_type`, `evidence_level`, `variety_specificity`, `source_type`, `source_organization`, `parent_id`, `language`. | `memory_id`, `user_id`, `farm_id`, `memory_type`, `subject`, `status`. |

### Cách 1: Giao diện Web UI Dashboard
- Truy cập trực tiếp trên trình duyệt: **[http://localhost:6333/dashboard](http://localhost:6333/dashboard)**
- Chọn tab **Collections** -> nhấn vào **`smart_farm_knowledge`** để duyệt từng vector point, kiểm tra nội dung `text`, `heading`, `section_path`, `doc_id`, `trust_tier`.
- Chọn tab **Console (`>_`)** để chạy truy vấn thử nghiệm:
  ```http
  POST collections/smart_farm_knowledge/points/scroll
  {
    "limit": 10,
    "with_payload": true,
    "with_vector": false
  }
  ```

### Cách 2: Truy vấn nhanh qua REST API (`curl`)
```bash
# Liệt kê danh sách các collections
curl http://localhost:6333/collections

# Kiểm tra tổng số vector points & cấu hình của smart_farm_knowledge
curl http://localhost:6333/collections/smart_farm_knowledge
```

---

## 6. Chạy Phát triển Cục bộ (Local Development Mode)

Nếu bạn muốn chỉnh sửa mã nguồn và tận hưởng tính năng Hot-Reload cho từng dịch vụ:

### 6.1. Chỉ bật Hạ tầng Cơ sở dữ liệu trên Docker
```bash
docker compose up -d postgres redis qdrant edge-impulse
```

### 6.2. Chạy Backend FastAPI với Uvicorn Reload
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux / macOS:
# source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
- Tài liệu Swagger UI trực quan: **[http://localhost:8000/docs](http://localhost:8000/docs)**

### 6.3. Chạy Frontend React 18 + Vite 8
```bash
cd frontend
npm install
npm run dev
```
- Truy cập giao diện phát triển tại: **[http://localhost:5173](http://localhost:5173)**

---

## 7. Biên dịch & Nạp Firmware STM32F103C8T6

1. Mở phần mềm **STM32CubeIDE**.
2. Chọn **File -> Open Projects from File System...** và trỏ tới thư mục:
   `firmware/stm32/BANCHINH`
3. Kiểm tra cấu hình Device Access Token của ThingsBoard trong tệp `Core/Src/main.c`:
   ```c
   #define TB_MQTT_BROKER "tcp://eu.thingsboard.cloud:1883"
   #define TB_ACCESS_TOKEN "h3ps3763222938472285"
   ```
4. Nhấn biểu tượng **Build (🔨)** để biên dịch mã nguồn C (HAL Driver).
5. Kết nối mạch nạp **ST-Link V2** vào chân `SWDIO`, `SWCLK`, `GND`, `3.3V` của board STM32F103C8T6 và nhấn **Run (▶️)** để nạp firmware.

---

## 8. Kiểm thử Hệ thống (Running Test Suites)

```bash
# 1. Chạy bộ kiểm thử đơn vị & tích hợp Backend (Pytest)
docker compose exec backend pytest -v

# 2. Kiểm tra trạng thái sức khỏe toàn bộ dịch vụ
curl http://localhost/api/v1/health
```

---

## 9. Tác giả (Author)

* **Họ và tên**: **Nguyễn Ánh** (`ashine92`)
* **Email**: [nguyenatm0902@gmail.com](mailto:nguyenatm0902@gmail.com)
* **GitHub**: [https://github.com/ashine92/Smart-Farm-AIoT](https://github.com/ashine92/Smart-Farm-AIoT)
