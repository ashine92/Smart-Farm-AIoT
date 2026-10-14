# Smart Farm AIoT Platform 🌱

> A production-ready, AIoT architecture system that blends Edge Computing, REST API telemetry, and Agentic AI to automate and optimize pineapple farming.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.100+-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.2.0-61DAFB.svg)](https://reactjs.org/)


Link demo: https://smart-farm-aiot.vercel.app/

## Why This Exists

Traditional smart farms collect massive amounts of telemetry data but leave the cognitive load of decision-making entirely on the farmer. This platform solves that by introducing an **Agentic AI layer (FarmAgent)** powered by a custom Model Context Protocol (MCP) tool registry. The AI doesn't just read data—it actively queries sensors, interprets anomalies, references agricultural RAG databases, and grounds its responses in factual agronomic knowledge.

## 🚀 Quick Start

The fastest way to get the Central Backend running locally for development.

**Prerequisites**: Docker Desktop, Python 3.10+, Node.js 18+

```bash
# 1. Clone the repository
git clone https://github.com/yourname/smart-farm-aiot.git
cd smart-farm-aiot

# 2. Start the core infrastructure (PostgreSQL, Redis, Qdrant, Ollama)
docker compose up -d

# 3. Start the FastAPI Backend
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt

alembic upgrade head

# (Optional) Seed the database with dummy data
python seed.py

uvicorn app.main:app --reload --port 8000

# 4. Start the React Frontend
cd ../frontend
npm install
npm run dev
```

Your dashboard will be available at `http://localhost:5173`.

## Hardware Telemetry: Direct ThingsBoard

The hardware telemetry path is:

```text
STM32 -> UART2 -> Edge Service -> ThingsBoard -> Dashboard
```

The edge service connects directly to the configured ThingsBoard Cloud MQTT
endpoint using the device access token and publishes
`v1/devices/me/telemetry`. A payload can contain:

```json
{"timestamp": 1720000000, "temperature": 28.4, "humidity": 73.1, "soil_moisture": 41.2, "ph": 6.4}
```

`timestamp` may be Unix seconds or milliseconds. ThingsBoard is the source of
truth for telemetry; the backend does not receive, relay, or retry telemetry
when ThingsBoard is unavailable.

The backend history endpoint reads ThingsBoard directly:

```text
GET /api/v1/hardware/history?from=<ISO-8601>&to=<ISO-8601>&limit=500
```

The dashboard refreshes its Live history from this endpoint. There is no
PostgreSQL fallback for telemetry.

Every snapshot interval, the backend reads ThingsBoard history and writes a
timestamped JSON document under `knowledge_base/telemetry`, for example:
`telemetry_20261002T051500Z.json`. Each document contains `source`,
`collected_at`, the query window, device ID, and the telemetry records. JSON
files are accepted by the knowledge sync endpoint and can be embedded into
Qdrant for RAG retrieval. The chatbox sensor tool reads the newest snapshot.

Set these values in the environment and never commit real credentials:

```dotenv
THINGSBOARD_URL=https://eu.thingsboard.cloud
THINGSBOARD_HOST=eu.thingsboard.cloud
THINGSBOARD_PORT=1883
THINGSBOARD_USE_TLS=false
THINGSBOARD_USERNAME=<tb-username>
THINGSBOARD_PASSWORD=<tb-password>
THINGSBOARD_DEVICE_TOKEN=<device-token>
THINGSBOARD_DEVICE_ID=ac358130-c3c4-11f1-890c-f73439e59bea
THINGSBOARD_SNAPSHOT_INTERVAL_SECONDS=300
THINGSBOARD_SNAPSHOT_HOURS=24
THINGSBOARD_SNAPSHOT_LIMIT=1000
TELEMETRY_SNAPSHOT_DIR=/knowledge_base/telemetry
```

## 🏗️ Architecture Report

This project implements a streamlined edge-to-server architecture focused on practical deployment.

```mermaid
graph TD
    subgraph User Interface
        UI[React Dashboard]
    end

    subgraph Central Server Layer
        API[FastAPI Backend\nBusiness Logic & Telemetry API]
        PG[(PostgreSQL\nFarm Data)]
        RD[(Redis\nCache/PubSub)]
    end

    subgraph AI Agent Layer
        Agent[Farm AI Agent]
        Ollama[Ollama / Azure OpenAI]
        Qdrant[(Qdrant Vector DB\nAgronomic KB)]
        
        DBTool(Database Tool)
        DiseaseTool(Disease Tool)
        RAGTool(RAG Tool)
    end

    subgraph Edge Farm Layer
        Sensors[Sensors]
        Camera[Camera]
        Modbus[Modbus Interface]
        YOLO[YOLOv8 ONNX\nDisease Detection]
        EdgeService[Python Edge Service]
    end

    %% Edge Flow
    Sensors --> Modbus
    Modbus --> EdgeService
    Camera --> YOLO
    YOLO --> EdgeService
    EdgeService -->|REST HTTP| API

    %% Backend Flow
    UI <-->|REST / WebSockets| API
    API <--> PG
    API <--> RD
    API <--> Agent

    %% Agent Flow
    Agent <--> Ollama
    Agent --> DBTool
    Agent --> DiseaseTool
    Agent --> RAGTool
    
    DBTool --> PG
    RAGTool --> Qdrant
```

### 1. Device & Edge Layer
We use **STM32/Sensors** for deterministic sensor polling (pH, EC, NPK). Edge processing is handled by a Raspberry Pi running a Python `asyncio` Edge Service. 
* **Computer Vision at the Edge**: YOLO models run via `onnxruntime` directly on the Edge, analyzing leaf health (wilt disease) without streaming heavy video payloads to the server.

### 2. Central Server Layer
**FastAPI** handles raw telemetry ingestion, time-series endpoints, and relational business logic (RBAC, Farm metadata) stored in **PostgreSQL**, while **Redis** acts as an infrastructure component for caching and WebSockets.

### 3. Agentic AI Layer (The Brain)
The `FarmAgent` orchestrates user queries via Local LLMs (Ollama) or Cloud APIs (Azure OpenAI).
* **Model Context Protocol (MCP)**: The Agent has access to an extensible registry of tools (Database queries, Weather API). It decides which tools to call based on the user's intent.
* **RAG Pipeline**: PDF manuals for pineapple farming are vectorized into **Qdrant**, allowing the AI to ground its advice in factual context.

### 4. Application Layer
The **React + Vite** frontend uses a modern Bento-grid UI design with dark mode, semantic CSS, and Framer Motion micro-animations.

## 📡 API Reference

The backend provides comprehensive OpenAPI documentation out of the box. Once the backend is running, navigate to:

👉 **[http://localhost:8000/docs](http://localhost:8000/docs)**

### Highlight: Chat Completion Endpoint
```http
POST /api/v1/chat/completions
Content-Type: application/json
Authorization: Bearer <token>

{
  "message": "Cây dứa ở farm 1 đang có triệu chứng héo, tôi nên làm gì?",
  "farm_id": "uuid-1234"
}
```
*The Agent will automatically route this through its workflow: query disease records via `disease_tool`, retrieve agronomic knowledge via `rag_tool`, and synthesize a grounded recommendation via the LLM.*

## 🏷️ Quản lý Tags & 6D Taxonomy (Knowledge Base)

Hệ thống lưu trữ tài liệu RAG sử dụng cấu trúc **7 chiều metadata**, trong đó được chia làm 2 nhóm rõ rệt: **Nhóm Bắt Buộc (Strict Rules)** và **Nhóm Tự Do (Free-form)**.

### 🔴 Nhóm 1: Các chiều BẮT BUỘC tuân thủ Rules (Strict Taxonomy)
6 chiều phân loại này được cấu hình tĩnh trong tệp `knowledge_base/taxonomy/taxonomy.yaml`. Bất kỳ giá trị nào không nằm trong danh sách khai báo này đều sẽ bị coi là *Hallucinations (AI bịa ra)*, hệ thống sẽ tự động loại bỏ và đẩy cảnh báo vào `audit_log`.

**1. `domain` (Lĩnh vực)**
- `agronomy` (Kỹ thuật canh tác)
- `disease_management` (Quản lý bệnh hại)
- `pest_management` (Quản lý sâu hại)
- `fertilizer` (Phân bón)
- `irrigation` (Tưới tiêu)
- `soil` (Đất và giá thể)
- `postharvest` (Sau thu hoạch)
- `regulation` (Quy định và tiêu chuẩn)

**2. `document_type` (Loại tài liệu)**
- `research` (Nghiên cứu)
- `technical_guideline` (Hướng dẫn kỹ thuật)
- `regulation` (Văn bản quy phạm)

**3. `source_type` (Nguồn gốc tài liệu)**
- `academic` (Nghiên cứu / Học thuật)
- `government` (Chính phủ / Cơ quan chức năng)
- `commercial` (Thương mại / Doanh nghiệp)
- `internal` (Lưu hành nội bộ)

**4. `crop` (Cây trồng)**
- `pineapple` (Cây dứa)
- `mango` (Cây xoài)

**5. `disease` (Bệnh hại)**
- `wilt` (Pineapple wilt - Héo rũ)
- `leaf_blight` (Leaf blight - Cháy lá)
- `fusarium` (Fusarium)

**6. `pest` (Sâu / Côn trùng gây hại)**
- `mealybug` (Rệp sáp)
- `spider_mite` (Nhện đỏ)

### 🟢 Nhóm 2: Nhóm KHÔNG cần tuân thủ Rules (Free-form Tags)

**7. `tags` (Từ khóa tự do)**
- **Rules:** Không giới hạn danh sách. Người dùng và AI có thể tự do gán bất kỳ từ khóa nào xuất hiện trong văn bản (Ví dụ: `Phân NPK 20-20-15`, `Tỉnh Tiền Giang`, `Canh tác VietGAP`, v.v.).
- **Canonicalization:** Dù là gán tự do, nhưng hệ thống vẫn có một bộ lọc phụ (qua tệp `knowledge_base/metadata/tags.json` và class `TagCanonicalizer`) dùng để "chuẩn hóa" các cách viết khác nhau về cùng 1 format. 
  - *Ví dụ:* Nếu AI trích xuất thẻ `"MD-2"` hoặc `"dứa md2"`, hệ thống sẽ cho qua nhưng tự động đổi nó thành `"MD2"` chuẩn, nhằm tối ưu hóa việc tìm kiếm sau này.

## 🔄 Quy trình Xử lý Tài liệu (Document Pipeline)

Toàn bộ tài liệu PDF, DOCX khi đưa vào hệ thống sẽ đi qua một luồng xử lý (pipeline) 6 bước nghiêm ngặt thông qua công cụ `document_pipeline.py`.

1. **Ingest (Nạp file)**: Đọc file gốc, kiểm tra trùng lặp qua mã SHA-256, yêu cầu AI phân loại tự động (Auto-Tagging) và lưu siêu dữ liệu vào `documents.jsonl`.
2. **Extract (Bóc tách chữ)**: Dùng AI (RapidOCR) quét toàn bộ PDF để bóc tách văn bản thô (raw text).
3. **Normalize (Chuẩn hóa)**: Xóa bỏ các ký tự rác, sửa lỗi gõ sai, sửa định dạng bảng biểu để đảm bảo chữ sạch nhất.
4. **Curate (Kiểm duyệt)**: Cho phép con người (Admin) vào đọc lại văn bản chuẩn hóa một lần cuối và phê duyệt.
5. **Chunk (Băm nhỏ)**: Băm văn bản dài thành các đoạn nhỏ (chunk) phù hợp với độ dài ngữ cảnh của LLM.
6. **Index (Lưu vào Vector DB)**: Dịch các đoạn chunk này thành Vector thông qua mô hình `BAAI/BGE-M3` và đẩy thẳng vào Qdrant để AI truy vấn.

### Hướng dẫn Nạp tài liệu & Gán Tags

Bạn sử dụng công cụ CLI `document_pipeline.py` để nạp tài liệu (PDF, DOCX) vào hệ thống. Bạn có thể để AI tự động phân tích toàn bộ 6 chiều + tags, hoặc chỉ định thủ công.

#### Cách 1: Nạp Tự Động bằng AI (Khuyên Dùng)

> [!WARNING]
> **Yêu cầu cấu hình phần cứng**: Chế độ này sử dụng LLM (như Qwen2.5 hoặc Llama 3) và mô hình trích xuất (RapidOCR) chạy cục bộ để đọc văn bản và phân loại. Nó đòi hỏi máy tính có GPU mạnh (VRAM từ 8GB trở lên) và dung lượng RAM lớn (16GB+). Nếu cấu hình máy của bạn thấp hoặc không có GPU rời, tiến trình này sẽ chạy rất chậm hoặc gây treo máy. Khi đó, hãy chuyển sang Cách 2 (Nạp thủ công).

Chỉ cần dùng cờ `--auto-tag`. AI sẽ đọc nội dung tài liệu, trích xuất 6 chiều taxonomy và tags tự do, sau đó tự loại bỏ các path không tồn tại trong file YAML (hallucinations) và hiển thị kết quả để bạn review:
```bash
python .\backend\document_pipeline.py ingest --input "path/to/document.pdf" --auto-tag
```
Trong chế độ tương tác (Interactive Mode), màn hình sẽ hiện:
```
AI Classification Suggestions:
Domain: ['agronomy']
Crop: ['pineapple']
Disease: []
Pest: []
Document Type: ['technical_guideline']
Source Type: ['government']
Tags: ['MD2', 'NPK']
Confidence: 0.95

Accept these suggestions? [Y/n/edit]:
```
Nếu gõ `e` hoặc `edit`, bạn có thể sửa thủ công từng mảng theo format dip bằng dấu phẩy (VD: `agronomy, disease_management`).

#### Cách 2: Nạp Thủ Công qua Cờ (Flags)
Nếu bạn đã biết rõ phân loại của file, hãy nạp trực tiếp qua các flag. Các cờ này nhận giá trị cách nhau bằng dấu phẩy:
```bash
python .\backend\document_pipeline.py ingest --input "path/to/document.pdf" \
  --domain "agronomy,disease_management" \
  --crop "pineapple" \
  --disease "wilt" \
  --doc-type "research" \
  --source-type "academic" \
  --tags "Phân bón NPK,Đất xám"
```
*Lưu ý: Bạn có thể kết hợp cả 2 cách. Nếu bạn cấp sẵn flag (VD: `--crop pineapple`) và bật `--auto-tag`, AI sẽ kế thừa `pineapple` và tự suy luận các trục còn thiếu.*

#### Chạy các bước tiếp theo của Pipeline
Sau khi Ingest thành công, bạn chỉ cần chạy lần lượt các lệnh sau cho toàn bộ tài liệu (`--doc-id all`):

```bash
python .\backend\document_pipeline.py extract --doc-id all
python .\backend\document_pipeline.py normalize --doc-id all
python .\backend\document_pipeline.py curate --doc-id all --approve
python .\backend\document_pipeline.py chunk --doc-id all
python .\backend\document_pipeline.py index --doc-id all
```
*Lưu ý: Bạn có thể thay `all` bằng một mã cụ thể như `DOC-001`.*

## 🆕 Recent Updates (v2.0)

- **Multi-Agent Architecture**: Decoupled the central intelligence into a Planner (GPT-5) for intent routing and tool execution, and a Generator (Qwen2.5 1.5B) for high-speed, localized response generation.
- **RAG Evaluation Framework**: Introduced a comprehensive suite (`rag_eval`) to measure retrieval precision, context relevance, and answer faithfulness against specialized agricultural datasets.
- **Tactical Redesign (Frontend)**: Completely overhauled the React frontend with an industrial/tactical UI aesthetic (RT Robotics inspired), featuring mission-control grids, radar overlays, and monospace telemetry components for a professional Agritech feel.

## 🤝 Contributing

We welcome contributions! Please follow our standard process:
1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
