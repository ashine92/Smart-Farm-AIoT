# Nền Tảng Nông Nghiệp Thông Minh AIoT (Smart Farm AIoT) 🌱

> Hệ sinh thái nông nghiệp thông minh toàn diện kết hợp **Edge Computing**, **ThingsBoard IoT**, **Hệ thống chuyên gia nông học FAO-56** và **Agentic AI (Multi-Agent & RAG)** chuyên sâu cho canh tác dứa MD2.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.3-61DAFB.svg)](https://reactjs.org/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://www.docker.com/)

🔗 **Bản thử nghiệm trực tuyến (Demo):** [https://smart-farm-aiot.vercel.app/](https://smart-farm-aiot.vercel.app/)

---

## 📑 Mục Lục
- [1. Kiến Trúc Hệ Thống (Architecture)](#1-kiến-trúc-hệ-thống-architecture)
- [2. Yêu Cầu & Cài Đặt (Prerequisites & Installation)](#2-yêu-cầu--cài-đặt-prerequisites--installation)
- [3. Hướng Dẫn Triển Khai (Deployment Guide)](#3-hướng-dẫn-triển-khai-deployment-guide)
  - [Cách 1: Triển khai toàn diện bằng Docker Compose (Khuyên dùng)](#cách-1-triển-khai-toàn-diện-bằng-docker-compose-khuyên-dùng)
  - [Cách 2: Triển khai môi trường phát triển cục bộ (Local Dev)](#cách-2-triển-khai-môi-trường-phát-triển-cục-bộ-local-dev)
  - [Cấu hình biến môi trường cốt lõi (.env)](#cấu-hình-biến-môi-trường-cốt-lõi-env)
- [4. Hướng Dẫn Sử Dụng (Usage Guide)](#4-hướng-dẫn-sử-dụng-usage-guide)
  - [Giao diện Bảng điều khiển & Tài khoản Mẫu](#giao-diện-bảng-điều-khiển--tài-khoản-mẫu)
  - [Tài liệu API tương tác (Swagger / OpenAPI)](#tài-liệu-api-tương-tác-swagger--openapi)
  - [Trợ lý AI Hỗ trợ Quyết định (FarmAgent & FAO-56 DSS)](#trợ-lý-ai-hỗ-trợ-quyết-định-farmagent--fao-56-dss)
  - [Quy trình Nạp Tri thức & RAG Pipeline (Dashboard & CLI)](#quy-trình-nạp-tri-thức--rag-pipeline-dashboard--cli)
  - [Tầng Cận Biên & Dữ liệu Cảm biến (Edge Service)](#tầng-cận-biên--dữ-liệu-cảm-biến-edge-service)
- [5. Kiểm Thử Hệ Thống (Automated Testing)](#5-kiểm-thử-hệ-thống-automated-testing)
- [6. Giấy Phép (License)](#6-giấy-phép-license)

---

## 1. Kiến Trúc Hệ Thống (Architecture)

Hệ thống được thiết kế theo mô hình phân tầng độc lập từ cận biên (Edge) đến đám mây (Cloud) và tầng AI Agent:

```mermaid
graph TD
    subgraph L1 ["Layer 1: Thiết Bị Cận Biên (Edge Farm Layer)"]
        Sensors["Cảm biến Đất & Khí tượng<br/>pH, EC, NPK, Nhiệt/Ẩm"] -->|RS485 / Modbus| EdgeDev["Raspberry Pi / Edge Service"]
        Cam["Camera Vườn Dứa"] -->|Frame Ingestion| YOLO["YOLOv8 ONNX<br/>Nhận diện bệnh héo rũ"]
        YOLO --> EdgeDev
        EdgeDev -->|MQTT Telemetry| TB_Broker["ThingsBoard Cloud / Broker"]
    end

    subgraph L2 ["Layer 2: Nền Tảng Lưu Trữ & IoT (Platform Layer)"]
        TB_Broker --> FastIngest["Snapshot Telemetry"]
        PG[("PostgreSQL 16<br/>Dữ liệu Nông trại, RBAC, Lô dứa")]
        RD[("Redis 7<br/>Cache, PubSub, Task Queue")]
        Qdrant[("Qdrant Vector DB<br/>Hybrid Dense + Sparse BGE-M3")]
    end

    subgraph L3 ["Layer 3: Máy Chủ Trung Tâm (FastAPI Central Backend)"]
        FastIngest --> BackendAPI["FastAPI Backend<br/>REST API & WebSockets"]
        BackendAPI <--> PG
        BackendAPI <--> RD
        BackendAPI <--> Orch["FarmAgent Orchestrator"]
    end

    subgraph L4 ["Layer 4: Trí Tuệ Nhân Tạo (Agentic AI & Skills Layer)"]
        Orch --> Guard["Safety Interlocks & Guardrails<br/>Khóa tưới khi úng/sắp mưa, Chống Hallucination"]
        Orch --> Router["Skill Router<br/>Chuẩn agentskills.io"]
        Router --> S_Irrig["irrigation-advisor<br/>Động cơ FAO-56 Penman-Monteith"]
        Router --> S_Disease["disease-advisor<br/>Chẩn đoán & phòng trừ sâu bệnh"]
        Router --> S_RAG["rag-evidence<br/>Truy xuất tài liệu có trích dẫn"]
        Router --> S_Sensor["sensor-validation<br/>Kiểm định dữ liệu cảm biến"]
        
        S_RAG <--> Qdrant
        Orch <--> LLM["LLM Engine: Local Qwen2.5 / Azure OpenAI GPT-5"]
    end

    subgraph L5 ["Layer 5: Giao Diện Người Dùng (Frontend Application)"]
        UI["React 18 + Vite Dashboard<br/>Bento-grid, Telemetry Charts, AI Chatbot"] <-->|REST / WS| BackendAPI
    end
```

### Các phân hệ cốt lõi:
1. **Edge & Hardware Layer**: STM32 giao tiếp cảm biến qua Modbus RTU/RS485. Raspberry Pi chạy Python asyncio Edge Service tích hợp YOLOv8 nhận diện bệnh tại chỗ và gửi dữ liệu lên ThingsBoard qua MQTT.
2. **Central Server Layer**: FastAPI hiệu năng cao, cơ sở dữ liệu quan hệ PostgreSQL (quản lý người dùng, trang trại, nhật ký, truy xuất nguồn gốc), Redis làm bộ đệm và quản lý hàng đợi.
3. **Agentic AI & Skills Layer**: Kiến trúc Agent điều phối đa kỹ năng (*Progressive Skills* theo chuẩn `agentskills.io`):
   - **Động cơ nông học FAO-56**: Tính toán nhu cầu nước cây trồng ($ET_c$), độ cạn kiệt tầng rễ ($D_r$), tự động khóa kích hoạt nếu độ ẩm $\ge 38\%$ hoặc dự báo mưa $\ge 15\text{mm}$.
   - **Hybrid RAG Pipeline**: Kết hợp Dense Vector và Sparse Lexical BM25 (mô hình `BGE-M3`) lưu trong Qdrant, có tầng kiểm duyệt trích dẫn (*Citation Guardrail*).
   - **Linh hoạt LLM**: Hỗ trợ mô hình chạy cục bộ nhẹ (*SLM Qwen2.5 1.5B qua Ollama*) hoặc Cloud (*Azure OpenAI GPT-5*).
4. **Application Layer**: Giao diện React 18, Vite, Tailwind CSS phong cách Bento-grid hiện đại, biểu đồ Recharts và tương tác đàm thoại với trợ lý ảo theo thời gian thực.

---

## 2. Yêu Cầu & Cài Đặt (Prerequisites & Installation)

### Yêu cầu phần mềm
- **Hệ điều hành**: Linux (Ubuntu 20.04+), macOS hoặc Windows 10/11 (khuyên dùng WSL2).
- **Docker & Docker Compose**: Docker Engine 24+ và Compose v2.
- **Môi trường chạy cục bộ** *(nếu không dùng toàn bộ qua Docker)*:
  - Python 3.10 đến 3.12
  - Node.js 18+ & npm 9+
  - Git

### Cài đặt mã nguồn
```bash
# 1. Clone repository
git clone https://github.com/ashine92/Smart-Farm-AIoT.git
cd Smart-Farm-AIoT

# 2. Khởi tạo tệp cấu hình môi trường
cp .env.example .env
```

---

## 3. Hướng Dẫn Triển Khai (Deployment Guide)

### Cách 1: Triển khai toàn diện bằng Docker Compose (Khuyên dùng)
Toàn bộ hạ tầng (PostgreSQL, Redis, Qdrant, Ollama, Backend FastAPI, Frontend React, Nginx) được khởi chạy tự động chỉ bằng một lệnh:

```bash
# Khởi động toàn bộ cụm dịch vụ ở chế độ chạy nền
docker compose up -d

# Xem log các dịch vụ
docker compose logs -f backend
```

Khi hoàn tất, các cổng dịch vụ sẵn sàng hoạt động:
- **Web Dashboard**: `http://localhost:3000` (hoặc cổng `80` qua Nginx)
- **FastAPI API & Swagger**: `http://localhost:8000/docs`
- **Qdrant Dashboard**: `http://localhost:6333/dashboard`
- **Ollama Engine**: `http://localhost:11434`

---

### Cách 2: Triển khai môi trường phát triển cục bộ (Local Dev)

#### Bước 1: Khởi động các dịch vụ hạ tầng phụ trợ
```bash
docker compose up -d postgres redis qdrant ollama
```

#### Bước 2: Cài đặt và chạy Backend (FastAPI)
```bash
cd backend

# Tạo và kích hoạt môi trường ảo Python
python -m venv venv
# Linux/macOS:
source venv/bin/activate
# Windows:
venv\Scripts\activate

# Cài đặt thư viện phụ thuộc
pip install --upgrade pip
pip install -r requirements.txt

# Chạy migration cơ sở dữ liệu
alembic upgrade head

# (Tùy chọn) Nạp dữ liệu nông trại mẫu và tài khoản người dùng
python seed.py
python scripts/seed_users.py

# Khởi chạy server API chế độ reload
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

#### Bước 3: Cài đặt và chạy Frontend (React + Vite)
Mở một cửa sổ dòng lệnh mới:
```bash
cd frontend

# Cài đặt packages
npm install

# Khởi chạy Vite Dev Server
npm run dev
```
Giao diện phát triển sẽ khả dụng tại: `http://localhost:5173`.

---

### Cấu hình biến môi trường cốt lõi (.env)

Tệp `.env` tại thư mục gốc quản lý toàn bộ tham số hoạt động:

| Biến Môi Trường | Giá Trị Mẫu | Mô Tả |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://smartfarm:secret@localhost:5432/smartfarm` | Kết nối CSDL PostgreSQL bất đồng bộ |
| `REDIS_URL` | `redis://localhost:6379/0` | Bộ nhớ đệm và Pub/Sub |
| `QDRANT_URL` | `http://localhost:6333` | Máy chủ Vector Database Qdrant |
| `DEFAULT_LLM_PROVIDER` | `ollama` hoặc `azure` | Chọn engine LLM mặc định |
| `OLLAMA_HOST` | `http://localhost:11434` | Cổng dịch vụ Ollama cục bộ |
| `AZURE_OPENAI_ENDPOINT` | `https://your-resource.openai.azure.com/` | Endpoint Azure OpenAI (nếu dùng) |
| `AZURE_OPENAI_API_KEY` | `your-azure-key` | Khóa xác thực Azure OpenAI |
| `THINGSBOARD_URL` | `https://eu.thingsboard.cloud` | Địa chỉ máy chủ ThingsBoard |
| `THINGSBOARD_DEVICE_TOKEN` | `your-device-token` | Mã token thiết bị IoT trên ThingsBoard |
| `WEATHER_API_KEY` | `your-openweathermap-key` | Khóa OpenWeatherMap lấy vi khí hậu |

---

## 4. Hướng Dẫn Sử Dụng (Usage Guide)

### Giao diện Bảng điều khiển & Tài khoản Mẫu

1. Truy cập vào ứng dụng tại `http://localhost:3000` (Docker) hoặc `http://localhost:5173` (Local Dev).
2. Hệ thống hỗ trợ phân quyền người dùng (RBAC) chi tiết qua script `backend/scripts/seed_users.py`. Bạn có thể đăng nhập bằng một trong các tài khoản mặc định sau:

| Email Đăng Nhập | Mật Khẩu | Vai Trò (Role) | Chức Năng Chính |
|---|---|---|---|
| `admin@smartfarm.com` | `Password123!` | `ADMIN` | Quản trị toàn hệ thống, cấu hình thiết bị & phân quyền |
| `manager@smartfarm.com` | `Password123!` | `FARM_MANAGER` | Quản lý lô dứa, nhân sự và báo cáo canh tác |
| `farmer@smartfarm.com` | `Password123!` | `FARMER` | Xem vi khí hậu, giám sát tưới tiêu & trò chuyện với AI |
| `expert@smartfarm.com` | `Password123!` | `AGRICULTURAL_EXPERT` | Chuyên gia nông học, kiểm duyệt tri thức tại **Review Queue** |

3. Các tính năng chính trên thanh điều hướng:
   - **Tổng quan (Dashboard)**: Giám sát vi khí hậu thời gian thực, độ ẩm đất, biểu đồ lịch sử từ ThingsBoard.
   - **Trợ lý AI (Farm Chat)**: Hỏi đáp khuyến nghị tưới, chẩn đoán sâu bệnh, kích hoạt lệnh điều khiển có guardrail.
   - **Thiết bị (Devices)**: Theo dõi cảm biến Modbus, máy bơm, van tưới và lịch sử kích hoạt an toàn.
   - **Truy xuất nguồn gốc (Traceability)**: Quản lý vòng đời lô dứa MD2, xuất tem mã QR tiêu chuẩn VietGAP.
   - **Kho tri thức & Kiểm duyệt (Knowledge Base & Review Queue)**: Nạp, rà soát và đồng bộ tài liệu nông học RAG.

### Tài liệu API tương tác (Swagger / OpenAPI)
Hệ thống cung cấp đầy đủ tài liệu API theo chuẩn OpenAPI. Truy cập:
👉 **`http://localhost:8000/docs`**

**Ví dụ: Gọi API trò chuyện với FarmAgent:**
```bash
curl -X POST "http://localhost:8000/api/v1/chat/completions" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -d '{
    "message": "Vườn dứa MD2 có độ ẩm đất 19%, 2 ngày tới trời không mưa thì có nên tưới không?",
    "farm_id": "c1f7a0b5-6807-4e76-8804-b97f0eb9e3b4"
  }'
```

### Trợ lý AI Hỗ trợ Quyết định (FarmAgent & FAO-56 DSS)
FarmAgent tự động thực thi chu trình khép kín:
1. **Định tuyến (Routing)**: Phân tích mục đích của người dùng (`irrigation`, `disease`, `rag`, `sensor`).
2. **Thu thập dữ liệu**: Tự động gọi công cụ đo đạc từ ThingsBoard và dự báo từ OpenWeatherMap.
3. **Tính toán nông học**: Mô hình Penman-Monteith tính $ET_0$, kết hợp hệ số cây dứa MD2 ($K_c = 0.3 \rightarrow 0.5$) để ước tính chính xác lượng nước thiếu hụt.
4. **Kiểm soát an toàn (Safety Interlock)**: Từ chối bật bơm nếu phát hiện độ ẩm quá bão hòa hoặc sắp có mưa lớn hiệu quả.
5. **Tổng hợp phản hồi**: Xuất bảng cân bằng nước chi tiết kèm nguồn tài liệu minh chứng.

### Quy trình Nạp Tri thức & RAG Pipeline (Dashboard & CLI)

Hệ thống cung cấp hai phương thức linh hoạt để nạp tài liệu kỹ thuật canh tác (PDF, DOCX) vào cơ sở tri thức vector Qdrant:

#### Cách 1: Nạp & Kiểm duyệt Trực quan trên Web Dashboard (Khuyên dùng)
Giao diện trực quan phù hợp cho người dùng và chuyên gia nông nghiệp:
1. **Tải lên tài liệu**: Truy cập mục **Cơ sở Tri thức (Knowledge Base)** $\rightarrow$ chọn Chuyên mục nông học $\rightarrow$ bấm nút **"Tải lên tài liệu" (Upload Document)** để nạp file (PDF, DOCX, TXT) và gán nhãn 6D taxonomy.
2. **Đồng bộ kho tệp có sẵn**: Bấm nút **"Đồng bộ tri thức" (Sync Knowledge)** trên giao diện để hệ thống tự động quét và nạp các tệp tài liệu trong thư mục `/knowledge_base`.
3. **Quy trình kiểm duyệt chuyên gia (Review Queue)**:
   - Đăng nhập với tài khoản chuyên gia (`expert@smartfarm.com`).
   - Vào mục **Hàng đợi duyệt (Review Queue)** để xem trước văn bản Markdown đã được bóc tách và chuẩn hóa qua OCR.
   - Chuyên gia có thể trực tiếp chỉnh sửa văn bản nếu có sai lệch và bấm **Phê duyệt (Approve)** hoặc **Từ chối (Reject)** trước khi hệ thống băm đoạn và lưu vào Qdrant.

#### Cách 2: Nạp Tự Động qua Dòng Lệnh CLI (document_pipeline.py)
Phù hợp khi triển khai CI/CD hoặc nạp dữ liệu hàng loạt từ máy chủ:
```bash
# 1. Nạp và tự động gán nhãn theo 6 chiều Taxonomy bằng AI
python backend/document_pipeline.py ingest --input "tai_lieu_md2.pdf" --auto-tag

# 2. Chạy toàn bộ quy trình: Trích xuất -> Chuẩn hóa -> Phê duyệt -> Băm đoạn -> Index vào Qdrant
python backend/document_pipeline.py extract --doc-id all
python backend/document_pipeline.py normalize --doc-id all
python backend/document_pipeline.py curate --doc-id all --approve
python backend/document_pipeline.py chunk --doc-id all
python backend/document_pipeline.py index --doc-id all
```

### Tầng Cận Biên & Dữ liệu Cảm biến (Edge Service)
Nếu chạy mô phỏng hoặc triển khai trên Raspberry Pi tại vườn:
```bash
cd edge_service
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python main.py
```
Dịch vụ sẽ tự động đọc Modbus, chạy suy luận thị giác máy tính và đẩy telemetry về ThingsBoard theo chu kỳ định cấu hình.

---

## 5. Kiểm Thử Hệ Thống (Automated Testing)

Hệ thống tích hợp bộ kiểm thử tự động toàn diện bao quát các tầng Unit, Integration, FAO-56 Engine và Agent Orchestration:

```bash
cd backend

# Chạy toàn bộ 82+ test case
pytest tests/ -v

# Chạy riêng kiểm thử mô hình nông học tưới tiêu FAO-56
pytest tests/test_irrigation.py -v

# Chạy kiểm thử điều phối Agent và Guardrails an toàn
pytest tests/integration/test_orchestration_cases.py -v
```

---

## 6. Giấy Phép (License)

Dự án được phân phối dưới giấy phép **MIT License**. Xem chi tiết tại tệp [LICENSE](LICENSE).
