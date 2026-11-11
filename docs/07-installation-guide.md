# 07. Hướng Dẫn Cài Đặt & Triển Khai Hệ Thống Từ A–Z

Tài liệu này hướng dẫn từng bước cài đặt, cấu hình, khởi chạy và kiểm tra toàn bộ hệ thống **Smart Farm AIoT** trên môi trường **Docker Compose** (khuyên dùng) và **Local Development**.

---

## Mục Lục
1. [Yêu cầu Hệ thống & Công cụ](#1-yêu-cầu-hệ-thống--công-cụ)
2. [Tải Mã Nguồn & Cấu Hình `.env`](#2-tải-mã-nguồn--cấu-hình-env)
3. [Chuẩn Bị Model AI & Script Khởi Chạy](#3-chuẩn-bị-model-ai--script-khởi-chạy)
4. [Cách 1: Triển Khai Toàn Bộ Bằng Docker Compose (Khuyên Dùng)](#4-cách-1-triển-khai-toàn-bộ-bằng-docker-compose-khuyên-dùng)
5. [Cách 2: Cài Đặt Môi Trường Phát Triển Cục Bộ (Local Dev)](#5-cách-2-cài-đặt-môi-trường-phát-triển-cục-bộ-local-dev)
6. [Khởi Tạo Cơ Sở Dữ Liệu & Tài Khoản Mẫu](#6-khởi-tạo-cơ-sở-dữ-liệu--tài-khoản-mẫu)
7. [Cấu Hình Ollama, ThingsBoard & Firmware STM32](#7-cấu-hình-ollama-thingsboard--firmware-stm32)
8. [Cấu Hình Tích Hợp Ngoài (Notion MCP, Google Drive, Gmail)](#8-cấu-hình-tích-hợp-ngoài-notion-mcp-google-drive-gmail)
9. [Kiểm Tra Sau Cài Đặt & Xử Lý Sự Cố Thường Gặp](#9-kiểm-tra-sau-cài-đặt--xử-lý-sự-cố-thường-gặp)

---

## 1. Yêu cầu Hệ thống & Công cụ

### Phần cứng tối thiểu khuyến nghị
- **RAM**: Tối thiểu `8 GB` (khuyên dùng `16 GB` để chạy đồng thời `BGE-M3` embedding trên CPU + `Ollama Qwen2.5` + PostgreSQL + Qdrant).
- **Ổ cứng trống**: `15–20 GB` (cho Docker images, model `BAAI/bge-m3` và model Ollama).

### Phần mềm cần cài đặt
- **Git**
- **Docker Desktop** (Windows/macOS) hoặc **Docker Engine + Docker Compose v2** (Linux)
- *(Nếu chạy Local Dev ngoài Docker)*:
  - **Python `3.11+`**
  - **Node.js `20.x`** & `npm`
- *(Nếu biên dịch và nạp firmware STM32)*: **STM32CubeIDE**

---

## 2. Tải Mã Nguồn & Cấu Hình `.env`

### Bước 2.1: Clone repository
```bash
git clone https://github.com/ashine92/Smart-Farm-AIoT.git
cd Smart-Farm-AIoT
```

### Bước 2.2: Tạo tệp `.env` từ `.env.example`
- **Linux / macOS**:
  ```bash
  cp .env.example .env
  ```
- **Windows (PowerShell)**:
  ```powershell
  Copy-Item .env.example .env
  ```

### Bước 2.3: Cấu hình các nhóm biến quan trọng trong `.env`

1. **Bảo mật & JWT**:
   ```env
   SECRET_KEY=<chuỗi_bí_mật_ngẫu_nhiên_dài>
   JWT_SECRET_KEY=${SECRET_KEY}
   ```
2. **Nhà cung cấp LLM (`azure` hoặc `ollama`)**:
   - Dùng **Local SLM (Ollama)**:
     ```env
     DEFAULT_LLM_PROVIDER=ollama
     OLLAMA_HOST=http://ollama:11434
     OLLAMA_MODEL=qwen2.5:1.5b
     ```
   - Hoặc dùng **Azure OpenAI (GPT-5)**:
     ```env
     DEFAULT_LLM_PROVIDER=azure
     AZURE_OPENAI_ENDPOINT=https://<ten-resource>.openai.azure.com/
     AZURE_OPENAI_API_KEY=<api_key>
     AZURE_OPENAI_MODEL=gpt-5
     AZURE_OPENAI_API_VERSION=2024-12-01-preview
     ```
3. **ThingsBoard Cloud (IoT Telemetry & Điều khiển Bơm)**:
   ```env
   THINGSBOARD_URL=https://eu.thingsboard.cloud
   THINGSBOARD_USERNAME=<email_tai_khoan_thingsboard>
   THINGSBOARD_PASSWORD=<mat_khau_thingsboard>
   THINGSBOARD_DEVICE_ID=<device_uuid_mac_dinh>
   ```
4. **Chẩn đoán bệnh dứa (Edge Impulse)**:
   - Nếu có sẵn file `./models/pineapple_disease.eim` thì container chạy offline không cần key.
   - Nếu tải model trực tiếp từ Edge Impulse Studio:
     ```env
     EDGE_IMPULSE_API_KEY=ei_xxxxxxxxxxxxxxxx
     ```
5. **Email thông báo (SMTP hoặc Google OAuth)**:
   ```env
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USERNAME=<email_cua_ban>@gmail.com
   SMTP_PASSWORD=<google_app_password_16_ky_tu>
   SMTP_FROM_EMAIL=<email_cua_ban>@gmail.com
   ```

---

## 3. Chuẩn Bị Model AI & Script Khởi Chạy

1. **Kiểm tra Model Edge Impulse**:
   Đảm bảo file `./models/pineapple_disease.eim` tồn tại (nếu chạy chế độ offline) hoặc đã điền `EDGE_IMPULSE_API_KEY` trong `.env`.
2. **Kiểm tra file `scripts/inference_entrypoint.sh` (đặc biệt trên Windows)**:
   File này được bind-mount trực tiếp vào container `pineapple-disease-inference` (`docker-compose.yml`). Hãy đảm bảo:
   - Đường dẫn `scripts/inference_entrypoint.sh` là **file** (không phải thư mục rỗng).
   - Định dạng xuống dòng là **LF (`\n`)**, không phải CRLF (`\r\n`). Có thể kiểm tra/chuẩn hóa nhanh bằng Python:
     ```bash
     python -c "from pathlib import Path; p=Path('scripts/inference_entrypoint.sh'); p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n'))"
     ```

---

## 4. Cách 1: Triển Khai Toàn Bộ Bằng Docker Compose (Khuyên Dùng)

### Bước 4.1: Build và khởi chạy 8 services
```bash
docker compose up -d --build
```

Kiểm tra trạng thái toàn bộ container:
```bash
docker compose ps
```
Các container hoạt động gồm:
- `smartfarm-postgres` (`5432`)
- `smartfarm-redis` (`6379`)
- `smartfarm-qdrant` (`6333`, `6334`)
- `smartfarm-ollama` (`11434`)
- `smartfarm-disease-inference` (`1337` nội bộ)
- `smartfarm-backend` (`8000`)
- `smartfarm-frontend` (`3000`)
- `smartfarm-nginx` (`80`)

### Bước 4.2: Kéo model Ollama cục bộ (nếu dùng Ollama)
```bash
docker exec smartfarm-ollama ollama pull qwen2.5:1.5b
# Hoặc bản 7B nếu RAM/VRAM cho phép:
# docker exec smartfarm-ollama ollama pull qwen2.5:7b
```

### Bước 4.3: Chạy Migration & Seed dữ liệu ban đầu
Xem chi tiết ở [Mục 6](#6-khởi-tạo-cơ-sở-dữ-liệu--tài-khoản-mẫu).

### Bước 4.4: Truy cập các cổng dịch vụ
| Dịch vụ | Địa chỉ |
|---|---|
| Giao diện Web (trực tiếp Vite) | `http://localhost:3000` |
| Giao diện Web qua Nginx Reverse Proxy | `http://localhost` (cổng `80`) |
| Backend API & Swagger UI | `http://localhost:8000/docs` |
| Backend Healthcheck | `http://localhost:8000/health` |
| Qdrant Dashboard | `http://localhost:6333/dashboard` |

---

## 5. Cách 2: Cài Đặt Môi Trường Phát Triển Cục Bộ (Local Dev)

Nếu muốn chạy `backend` và `frontend` trực tiếp trên máy host để debug nhanh:

### Bước 5.1: Khởi chạy hạ tầng nền bằng Docker
```bash
docker compose up -d postgres redis qdrant ollama
```
Khi chạy backend trực tiếp trên host, chỉnh trong `.env` (hoặc export biến môi trường):
```env
POSTGRES_HOST=localhost
REDIS_HOST=localhost
QDRANT_URL=http://localhost:6333
OLLAMA_HOST=http://localhost:11434
TELEMETRY_SNAPSHOT_DIR=./knowledge_base/telemetry
```

### Bước 5.2: Cài đặt & chạy Backend (FastAPI)
```bash
cd backend
python -m venv venv

# Windows:
venv\Scripts\activate
# Linux / macOS:
# source venv/bin/activate

pip install --upgrade pip
pip install -r requirements.txt

# Chạy migration CSDL
alembic upgrade head

# Khởi động API server
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

### Bước 5.3: Cài đặt & chạy Frontend (React 18 + Vite)
Mở terminal mới:
```bash
cd frontend
npm install --legacy-peer-deps
npm run dev
```
Theo `frontend/vite.config.js`, dev server chạy tại **`http://localhost:3000`** và tự động proxy `/api` và `/ws` về `http://127.0.0.1:8000`.

### Bước 5.4: (Tùy chọn) Chạy MCP Server STDIO hoặc CLI Chat
```bash
# Chạy MCP Server cho Claude Desktop / Cursor IDE:
cd backend
python -m app.mcp.main

# Hoặc test hội thoại trực tiếp trên terminal:
python cli_chat.py
```

---

## 6. Khởi Tạo Cơ Sở Dữ Liệu & Tài Khoản Mẫu

### Bước 6.1: Chạy Alembic Migration (14 phiên bản schema)
- Với Docker:
  ```bash
  docker exec smartfarm-backend alembic upgrade head
  ```
- Với Local Dev (trong thư mục `backend/`):
  ```bash
  alembic upgrade head
  ```

### Bước 6.2: Tạo 4 tài khoản mẫu (RBAC)
Chạy script `backend/scripts/seed_users.py`:
```bash
docker exec smartfarm-backend python scripts/seed_users.py
```
Danh sách tài khoản được tạo sẵn (mật khẩu chung: **`Password123!`**):

| Username | Email | Mật khẩu | Vai trò (`UserRole`) | Quyền chính |
|---|---|---|---|---|
| `admin` | `admin@smartfarm.com` | `Password123!` | `ADMIN` | Toàn quyền quản trị hệ thống, thiết bị, MCP |
| `manager` | `manager@smartfarm.com` | `Password123!` | `FARM_MANAGER` | Quản lý trang trại được gán, thiết bị, nhân công, báo cáo |
| `farmer` | `farmer@smartfarm.com` | `Password123!` | `FARMER` | Giám sát cảm biến, điều khiển bơm, ghi nhật ký, Trợ lý AI |
| `expert` | `expert@smartfarm.com` | `Password123!` | `AGRICULTURAL_EXPERT` | Kiểm duyệt và phê duyệt tài liệu tri thức (`kb.approve`) |

### Bước 6.3: (Tùy chọn — Chỉ dùng cho DB trống) Nạp dữ liệu trang trại & telemetry mẫu
> **Cảnh báo**: Hai script `seed.py` và `scripts/seed_farms.py` sẽ **xóa toàn bộ** bản ghi `Farm`/`Device`/`Telemetry` hiện có trước khi tạo dữ liệu mẫu mới. Chỉ chạy khi khởi tạo môi trường demo mới hoàn toàn.
```bash
docker exec smartfarm-backend python seed.py
# Hoặc tạo 3 trang trại mẫu (Tiền Giang, Đắk Lắk, Đồng Nai):
# docker exec smartfarm-backend python scripts/seed_farms.py
```

---

## 7. Cấu Hình Ollama, ThingsBoard & Firmware STM32

### 7.1 Đồng bộ Tri thức RAG mặc định
Khi backend khởi động (`app/main.py`), hệ thống tự động:
1. Quét thư mục `knowledge_base/` và index vào Qdrant collection `smart_farm_knowledge`.
2. Warm-up mô hình `BAAI/bge-m3` trong background (~40s trên CPU ở lần tải đầu tiên).
3. Nếu cần nạp/reindex lại toàn bộ tài liệu đã duyệt:
   ```bash
   docker exec smartfarm-backend python scripts/reindex_approved_docs.py
   ```

### 7.2 Kết nối Phần cứng STM32 & ThingsBoard Cloud
1. Mở project `firmware/stm32/BANCHINH/` trong **STM32CubeIDE**.
2. Kiểm tra thông số trong `firmware/stm32/BANCHINH/Core/Src/main.c`:
   - `mqtt_server`: `"tcp://eu.thingsboard.cloud:1883"`
   - `tb_token`: Access Token của thiết bị trên ThingsBoard Cloud.
3. Build & nạp firmware vào vi điều khiển STM32F103 (kết nối SIM7670C qua `UART3`, cảm biến đất RS485 slave `0x02`, SHT30 qua `I2C1`, relay bơm & nút nhấn `PA0`).
4. Đăng nhập Web App (`http://localhost:3000`) -> vào **Bảng điều khiển** -> tab **Quản lý thiết bị** -> thêm thiết bị với **ThingsBoard Device ID** và **Access Token** để Dashboard đồng bộ telemetry và điều khiển máy bơm qua RPC/Shared Attributes.
5. Vào **Chỉnh sửa vị trí** trên Dashboard để gắn tọa độ GPS (`latitude`, `longitude`) cho trang trại nhằm đồng bộ dữ liệu thời tiết Open-Meteo & cân bằng nước FAO-56.

---

## 8. Cấu Hình Tích Hợp Ngoài (Notion MCP, Google Drive, Gmail)

### 8.1 Notion MCP (Official Hosted Streamable HTTP)
- Hệ thống hỗ trợ kết nối `https://mcp.notion.com/mcp` bằng **OAuth 2.0 + PKCE** và Dynamic Client Registration.
- Không cần tạo Client ID thủ công trong `.env`; chỉ cần vào `/app/mcp-workspace` trên giao diện web và bấm **Connect Notion** (hoặc điền `NOTION_API_TOKEN` nếu dùng token tĩnh).

### 8.2 Google Drive MCP & Gmail REST API
1. Tạo OAuth 2.0 Client ID (Web Application) trên [Google Cloud Console](https://console.cloud.google.com/), bật **Gmail API** và **Google Drive API** (cùng quyền Drive MCP nếu sử dụng).
2. Thêm Redirect URI khớp với cấu hình backend/frontend của bạn.
3. Điền `GOOGLE_CLIENT_ID` và `GOOGLE_CLIENT_SECRET` vào `.env`, khởi động lại backend (`docker compose up -d backend`), sau đó kết nối tại `/app/mcp-workspace`.

---

## 9. Kiểm Tra Sau Cài Đặt & Xử Lý Sự Cố Thường Gặp

### Checklist kiểm tra nhanh
```bash
# 1. Kiểm tra API backend
curl http://localhost:8000/health

# 2. Kiểm tra dịch vụ nhận diện bệnh dứa Edge Impulse
docker exec smartfarm-backend python -c "import httpx; r=httpx.get('http://pineapple-disease-inference:1337/api/info'); print(r.status_code)"

# 3. Kiểm tra model Ollama đã sẵn sàng
docker exec smartfarm-ollama ollama list

# 4. Chạy bộ test backend cốt lõi
docker exec smartfarm-backend pytest tests/integration/test_pump_control_integration.py tests/remediation/test_p0_security.py -v

# 5. Kiểm tra build frontend
docker exec smartfarm-frontend npm run build
```

### Xử lý một số lỗi thường gặp
- **Lỗi `not a directory` khi mount `scripts/inference_entrypoint.sh`**:
  - Nguyên nhân: file bị xóa hoặc bị Docker tạo thành thư mục rỗng, hoặc file dùng CRLF trên Windows dẫn đến `Exited (127)`.
  - Khắc phục: xóa thư mục rỗng nếu có, đảm bảo file tồn tại với line-ending **LF**, rồi chạy:
    ```bash
    docker compose up -d --force-recreate pineapple-disease-inference
    ```
- **Truy vấn RAG đầu tiên bị chậm (~30–40s)**:
  - Do mô hình `BAAI/bge-m3` đang tải/warm-up vào RAM lúc backend mới khởi động. Kiểm tra tiến độ qua `docker logs smartfarm-backend --tail 50`.
- **Không thấy dữ liệu thời tiết / FAO-56 trên Dashboard**:
  - Kiểm tra trang trại đã được cấu hình `latitude` và `longitude` hợp lệ chưa (dùng nút **Chỉnh sửa vị trí** trên Dashboard).
- **Lỗi `401` hoặc không gửi được lệnh máy bơm ThingsBoard**:
  - Kiểm tra lại `THINGSBOARD_USERNAME`, `THINGSBOARD_PASSWORD` trong `.env` và kiểm tra trạm đã khai báo đúng `thingsboard_id` trong tab **Quản lý thiết bị**.

