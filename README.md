# Nền Tảng Nông Nghiệp Thông Minh AIoT (Smart Farm AIoT)

### Đề tài: NGHIÊN CỨU VÀ PHÁT TRIỂN HỆ THỐNG AIoT TÍCH HỢP AI AGENT HỖ TRỢ RA QUYẾT ĐỊNH TRONG QUẢN LÝ CANH TÁC
**MD2 Pineapple Precision Agriculture & Decision Support System**

> Hệ sinh thái nông nghiệp thông minh tích hợp **STM32F103 + SIM7670C IoT Firmware**, **ThingsBoard Cloud**, **Mô hình Cân bằng nước FAO-56 (`pyfao56`) & Khí tượng Open-Meteo**, **Hybrid Agentic RAG (Qdrant BGE-M3 + BM25)**, **Document Intelligence**, **Chẩn đoán bệnh lá dứa (Edge Impulse)**, **Hồ sơ VietGAP (TCVN 11892-1:2026)** và **Kiến trúc Hybrid Model Context Protocol (MCP)**.

[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115.6-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.3.1-61DAFB.svg)](https://reactjs.org/)
[![Vite](https://img.shields.io/badge/Vite-8.1.5-purple.svg)](https://vitejs.dev/)
[![MCP SDK](https://img.shields.io/badge/MCP%20SDK-1.29.1-orange.svg)](https://modelcontextprotocol.io/)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose%20Ready-2496ED.svg)](docker-compose.yml)

---

## Mục Lục
1. [Tổng Quan Hệ Thống](#1-tổng-quan-hệ-thống)
2. [Kiến Trúc Kỹ Thuật](#2-kiến-trúc-kỹ-thuật)
   - [2.1 Sơ đồ Kiến trúc Tổng thể](#21-sơ-đồ-kiến-trúc-tổng-thể)
   - [2.2 Kiến trúc Hybrid AI & MCP](#22-kiến-trúc-hybrid-ai--mcp)
3. [Cấu Trúc Thư Mục Mã Nguồn](#3-cấu-trúc-thư-mục-mã-nguồn)
4. [Các Phân Hệ Chức Năng Cốt Lõi](#4-các-phân-hệ-chức-năng-cốt-lõi)
   - [4.1 Firmware Nhúng & ThingsBoard IoT](#41-firmware-nhúng--thingsboard-iot)
   - [4.2 AI Agent, Skills & Bộ nhớ](#42-ai-agent-skills--bộ-nhớ)
   - [4.3 Mô hình Nông học FAO-56 & Thời tiết Open-Meteo](#43-mô-hình-nông-học-fao-56--thời-tiết-open-meteo)
   - [4.4 IoT Safety Interlock & Điều khiển Máy bơm](#44-iot-safety-interlock--điều-khiển-máy-bơm)
   - [4.5 RAG Đa phương thức & Document Intelligence](#45-rag-đa-phương-thức--document-intelligence)
   - [4.6 Không gian Quản lý MCP & Tích hợp Ngoài](#46-không-gian-quản-lý-mcp--tích-hợp-ngoài)
   - [4.7 Chẩn đoán Bệnh Dứa, VietGAP, Truy xuất QR & Giọng nói](#47-chẩn-đoán-bệnh-dứa-vietgap-truy-xuất-qr--giọng-nói)
5. [Danh Mục REST API (`/api/v1`) & Giao Diện Web](#5-danh-mục-rest-api-apiv1--giao-diện-web)
6. [Hướng Dẫn Cài Đặt & Triển Khai](#6-hướng-dẫn-cài-đặt--triển-khai)
   - [Cách 1: Khởi chạy bằng Docker Compose](#cách-1-khởi-chạy-bằng-docker-compose)
   - [Cách 2: Môi trường Phát triển Cục bộ (Local Dev)](#cách-2-môi-trường-phát-triển-cục-bộ-local-dev)
   - [Tài khoản Mẫu & Phân quyền RBAC](#tài-khoản-mẫu--phân-quyền-rbac)
7. [Kiểm Thử & Bộ Đánh Giá Khoa Học (`evaluation/`)](#7-kiểm-thử--bộ-đánh-giá-khoa-học-evaluation)

---

## 1. Tổng Quan Hệ Thống

Hệ thống **Smart Farm AIoT** phục vụ giám sát vi khí hậu, thổ nhưỡng và hỗ trợ ra quyết định tưới tiêu, phòng trừ sâu bệnh cho vùng trồng **Dứa MD2** (*Ananas comosus* cv. 'MD2') — giống cây có cơ chế quang hợp **CAM**, bộ rễ nông và rất nhạy cảm với tình trạng úng nước gây bệnh thối nõn/thối rễ (*Phytophthora*).

Các năng lực chính được triển khai trong mã nguồn hiện tại:
1. **Quan trắc & Điều khiển IoT thời gian thực**: Thu thập 9 thông số đất (độ ẩm, nhiệt độ đất, EC, pH, N, P, K, độ mặn, TDS), nhiệt độ/độ ẩm không khí (`SHT30`) và trạng thái máy bơm qua ThingsBoard Cloud; hỗ trợ điều khiển máy bơm thủ công trên Dashboard hoặc qua AI Agent.
2. **Động cơ Tưới tiêu Khoa học FAO-56**: Tính $ET_0$, $ET_c$, $ET_a$ và cân bằng nước vùng rễ bằng thư viện `pyfao56` kết hợp dữ liệu thời tiết & dự báo mưa từ Open-Meteo API.
3. **AI Agent Đa kỹ năng (Semantic Kernel)**: Định tuyến ý định theo độ phức tạp (`IntentRouter` / `SkillRouter`), hỗ trợ cả **Azure OpenAI (GPT-5)** và **Ollama (Qwen2.5)**, kèm bộ nhớ dài hạn và trích dẫn nguồn xác thực.
4. **Cơ chế An toàn Phần cứng (Zero-Trust Safety Interlock)**: Bắt buộc kiểm tra quyền `device.control`, xác nhận 2 bước (`action_id` dùng một lần), khóa liên động nông học/thời tiết cho lệnh tự động và phân biệt 3 trạng thái `requested` / `acknowledged` / `observed`.
5. **Hybrid RAG & Document Intelligence**: Bóc tách PDF đa tầng (bảng biểu đa trang, sơ đồ/hình ảnh, mục lục), phê duyệt tri thức bởi chuyên gia nông học trước khi lập chỉ mục Hybrid (`BAAI/bge-m3` Dense + BM25 Sparse) trên Qdrant.
6. **Chuẩn hóa VietGAP & Truy xuất nguồn gốc**: Quản lý biểu mẫu VietGAP Phụ lục C (TCVN 11892-1:2026: C.1, C.2, C.3, C.4), xuất PDF/Excel, quản lý lô thu hoạch và trang quét mã QR công khai (`/traceability`).

---

## 2. Kiến Trúc Kỹ Thuật

### 2.1 Sơ đồ Kiến trúc Tổng thể

```mermaid
graph TD
    subgraph EdgeLayer ["Tầng Phần cứng & Truyền thông (Edge & IoT)"]
        Sensors["Cảm biến đất 9 thông số (Modbus RTU RS485)<br/>+ SHT30 (I2C) + Relay Máy bơm + Nút nhấn PA0"] --> STM32["STM32F103 (HAL C)<br/>firmware/stm32/BANCHINH"]
        STM32 -->|UART3 AT Commands / SIM7670C 4G| TB["ThingsBoard Cloud<br/>MQTT Telemetry, Shared Attributes & RPC"]
    end

    subgraph StorageLayer ["Tầng Lưu trữ & Hạ tầng Dữ liệu"]
        PG[("PostgreSQL 16<br/>Users, Farms, Devices, VietGAP, Memory, MCP")]
        RD[("Redis 7<br/>Cache, Task Queue")]
        QD[("Qdrant Vector DB<br/>Dense BGE-M3 + Sparse BM25")]
    end

    subgraph BackendLayer ["Tầng Máy chủ Trung tâm (FastAPI - Port 8000)"]
        API["FastAPI REST / SSE / WebSocket<br/>27 Routers (/api/v1)"]
        Workers["Background Workers<br/>ThingsBoard Snapshot & 3s Rapid Pump Monitor"]
        Services["Domain Services<br/>FAO-56 (pyfao56), Open-Meteo, DeviceCommandService,<br/>RAG Pipeline, VietGAP, Reports, Speech"]
        Interlock["Guardrails & Safety Interlock<br/>Action Confirmation + RBAC + Prompt Injection Filter"]
        API <--> PG
        API <--> RD
        API <--> Services
        Services <--> Interlock
        Workers <--> TB
        Services <--> TB
        Services <--> QD
    end

    subgraph AILayer ["Tầng AI Agent, MCP & Chẩn đoán Hình ảnh"]
        Agent["FarmAgent (Semantic Kernel)<br/>IntentRouter, SkillRegistry (13 Skills), Memory"]
        LLM["Azure OpenAI (GPT-5) / Ollama (Qwen2.5)"]
        EI["Edge Impulse Inference Container (Port 1337)<br/>Phân loại 4 trạng thái lá dứa"]
        MCP["MCP Server (smartfarm-mcp / STDIO)<br/>+ Notion MCP & Google Drive MCP Clients"]
        API <--> Agent
        Agent <--> LLM
        Agent <--> Services
        Agent <--> MCP
        Services <--> EI
    end

    subgraph ClientLayer ["Giao diện Người dùng (React 18 + Vite)"]
        Web["React SaaS Web App (Port 3000 / Nginx Port 80)<br/>Dashboard, Bản đồ Leaflet, Chat SSE, MCP Workspace"] <-->|HTTP / SSE| API
    end
```

### 2.2 Kiến trúc Hybrid AI & MCP

Hệ thống kết hợp 2 đường thực thi công cụ dùng chung tầng Domain Services và `tool_registry`:
- **Đường nội bộ (In-Memory Agent Execution)**: Trợ lý AI trên Web (`FarmAgent` qua Semantic Kernel Plugin và các deterministic handlers) gọi trực tiếp các công cụ đã đăng ký trong `tool_registry` kèm `ToolExecutionContext` (ràng buộc `user_id`, `role`, `farm_id`).
- **Đường giao thức chuẩn MCP (`smartfarm-mcp`)**: `backend/app/mcp/main.py` khởi chạy MCP Server sử dụng SDK `mcp==1.29.1` qua STDIO transport để các MCP client bên ngoài kết nối vào cùng tập công cụ của hệ thống.
- **Kết nối MCP bên ngoài**: Hỗ trợ đồng bộ & gọi công cụ từ **Notion MCP** (`https://mcp.notion.com/mcp` qua OAuth 2.0 PKCE) và **Google Workspace** (**Google Drive MCP** tại `https://drivemcp.googleapis.com/mcp/v1` cùng **Gmail REST API**).

---

## 3. Cấu Trúc Thư Mục Mã Nguồn

```text
smart-farm-aiot/
├── .env.example                           # Mẫu cấu hình biến môi trường hệ thống
├── .github/workflows/                     # CI/CD workflows (ci.yml, cd.yml)
├── docker-compose.yml                     # Điều phối 8 container dịch vụ
├── docker/nginx/nginx.conf                # Cấu hình Nginx reverse proxy (cổng 80)
├── pytest.ini                             # Cấu hình pytest gốc
│
├── backend/                               # Máy chủ FastAPI (Python 3.11+)
│   ├── Dockerfile
│   ├── requirements.txt
│   ├── alembic/versions/                  # 14 migration scripts (schema, VietGAP, MCP, memory, telemetry)
│   ├── cli_chat.py                        # Giao diện CLI trò chuyện trực tiếp với FarmAgent
│   ├── document_pipeline.py               # CLI pipeline nạp tài liệu vào kho tri thức
│   ├── init_db.py & seed.py               # Khởi tạo CSDL & dữ liệu mẫu
│   ├── scripts/                           # Scripts tiện ích (seed_users.py, seed_farms.py, reindex_approved_docs.py, ...)
│   ├── app/
│   │   ├── main.py                        # Entrypoint FastAPI, lifespan (MCP sync, KB auto-sync, BGE-M3 warmup, workers)
│   │   ├── agents/                        # FarmAgent (Semantic Kernel), IntentRouter, Orchestrator, SkillRouter/Registry, CapabilityRegistry
│   │   ├── api/v1/                        # 27 API routers (auth, chat, device, telemetry/hardware, irrigation, disease, vietgap, mcp, ...)
│   │   ├── core/                          # Config, DB async, Security JWT, RBAC Permissions, ActionConfirmation, TB Auth, Observability
│   │   ├── guardrails/                    # IoTSafetyInterlock, GuardrailsEngine, CitationGuardrail, SensorGuardrail
│   │   ├── mcp/                           # MCP Server (core/server.py), ToolRegistry, 18 tool modules, Notion & Google Drive clients, Tool Search
│   │   ├── memory/                        # Agent Memory (Chat Summary, User Profile, Procedural Memory)
│   │   ├── models/                        # SQLAlchemy 2.0 ORM models (28 modules)
│   │   ├── rag/                           # Document Intelligence (PDF/table/figure/TOC), BGE-M3 embeddings, Qdrant hybrid store, reranker
│   │   ├── repositories/                  # Async repositories truy xuất PostgreSQL
│   │   ├── schemas/                       # Pydantic v2 schemas
│   │   ├── services/                      # Domain services (FAO-56 irrigation, Open-Meteo weather, telemetry, device command, Edge Impulse, VietGAP, reports, speech, OAuth)
│   │   ├── skills/                        # 13 Agent Skills chuẩn SKILL.md (irrigation-advisor, iot-control-safety, pineapple-md2-expert, ...)
│   │   ├── tools/                         # Standardized tools cho AgentOrchestrator (fao56, iot_control, rag, sensor, table, weather)
│   │   ├── websocket/                     # WebSocket manager & handlers
│   │   └── workers/                       # sensor_workers.py (sync telemetry 30s + rapid pump monitor 3s), recommendation_worker.py
│   └── tests/                             # Bộ kiểm thử pytest (unit, api, integration, knowledge, rag, rag_eval, document_intelligence, remediation, security, speech_eval)
│
├── frontend/                              # Ứng dụng Web React 18 + Vite
│   ├── Dockerfile
│   ├── package.json
│   ├── vite.config.js & tailwind.config.js
│   └── src/
│       ├── App.jsx                        # Định tuyến React Router v6 (/ , /login, /traceability, /app/*)
│       ├── components/                    # Layout, FarmMonitoringDashboard, FarmLocationMap, Irrigation3DSimulator, ToolGuide, Notion/Google guides, ...
│       ├── hooks/useTelemetry.js          # HTTP polling đồng bộ trạng thái telemetry mới nhất
│       ├── lib/                           # api.js (Axios + auto-refresh JWT), toolDocs.js, reportCatalog.js, mcpToolLocalization.js
│       ├── pages/                         # Dashboard, Chat, DeviceManagement, CultivationRecords, KnowledgeBase, ReviewQueue, McpWorkspace, Administration, Documentation, ...
│       └── store/useStore.js              # Zustand global state
│
├── firmware/stm32/BANCHINH/               # Firmware STM32F103 (STM32CubeIDE / HAL C)
│   ├── BANCHINH.ioc
│   └── Core/Src/main.c                    # Đọc Modbus RS485 + SHT30, SIM7670C MQTT 2 chiều ThingsBoard, điều khiển relay bơm & nút PA0
│
├── knowledge_base/                        # Tài liệu nông học nền & manifests
│   ├── fao56_md2_pineapple_irrigation_guide.md
│   ├── manifests/ & metadata/ & taxonomy/
│
├── evaluation/                            # Scientific Evaluation Framework v2.0
│   ├── cli.py                             # CLI kiểm định dataset, benchmark & offline replay
│   ├── datasets/                          # Gold datasets & Chat Benchmark v1 (JSONL + JSON Schema)
│   ├── metrics/                           # Agent, retrieval, numerical, semantic, RAGAS evaluators
│   ├── runners/                           # Runners (chat_benchmark, fao56, retrieval, safety, aiot_e2e, controlled_experiments)
│   ├── tests/                             # Audit runner (run_agent_audit.py) & pytest suite kiểm thử evaluation
│   └── results/                           # Lưu vết kết quả & báo cáo kiểm chứng thực nghiệm
│
└── models/                                # Thư mục gắn volume model Edge Impulse (.eim)
```

---

## 4. Các Phân Hệ Chức Năng Cốt Lõi

### 4.1 Firmware Nhúng & ThingsBoard IoT
- **Vi điều khiển & Ngoại vi** (`firmware/stm32/BANCHINH/Core/Src/main.c`):
  - Giao tiếp **Modbus RTU (RS485)** đọc 9 thông số đất (`moisture`, `temperature`, `conductivity`, `pH`, `nitrogen`, `phosphorus`, `potassium`, `salinity`, `TDS`).
  - Giao tiếp **I2C** đọc cảm biến nhiệt độ, độ ẩm không khí `SHT30` (`sht_temp`, `sht_hum`).
  - Giao tiếp mô-đun 4G **SIM7670C** qua UART3 để kết nối MQTT với `eu.thingsboard.cloud:1883`:
    - Publish telemetry lên `v1/devices/me/telemetry`.
    - Subscribe nhận lệnh từ `v1/devices/me/attributes` và `v1/devices/me/rpc/request/+`, đồng thời poll chủ động `v1/devices/me/attributes/request/1` (`sharedKeys: "pump"`).
    - Hỗ trợ nút bấm phần cứng trên chân `PA0` kèm cơ chế grace period đồng bộ trạng thái 2 chiều với Dashboard.
- **Đồng bộ phía Backend**:
  - `telemetry_service.py` truy vấn lịch sử telemetry từ ThingsBoard theo khoảng thời gian (có fallback lấy bản ghi gần nhất khi cửa sổ rỗng), chuẩn hóa alias các trường cảm biến, áp dụng Forward-Fill (LOCF) và tính tỷ lệ thời gian bơm chạy (`compute_pump_runtime_analytics`) dựa trên tích phân khoảng thời gian timestamp.
  - `sensor_workers.py` chạy tác vụ ngầm polling định kỳ và theo dõi nhanh trạng thái bơm (`monitor_pump_state_rapidly` chu kỳ 3 giây).

### 4.2 AI Agent, Skills & Bộ nhớ
- **Kiến trúc `FarmAgent`** (`backend/app/agents/farm_agent.py`): Xây dựng trên **Microsoft Semantic Kernel**, hỗ trợ **Azure OpenAI (`gpt-5`)** và **Ollama (`qwen2.5:1.5b` / `qwen2.5:7b`)**, cho phép chuyển đổi provider lúc runtime qua `/api/v1/llm/switch`.
- **Định tuyến đa làn & Capability Registry**:
  - `IntentRouter` phân loại truy vấn vào các làn `simple` (gọi tool -> template trả lời nhanh), `knowledge` (RAG + tổng hợp), `complex` (vòng lặp ReAct tool calling), hoặc `chat`.
  - `CapabilityRegistry` làm nguồn chuẩn về danh mục tính năng khả dụng, ngăn mô hình suy diễn tính năng không có thật.
- **13 Agent Skills** (`backend/app/skills/`): Định nghĩa theo chuẩn `SKILL.md` YAML frontmatter và nạp qua `SkillRegistry` + `SkillRouter` (`disease-advisor`, `farm-controlled-actions`, `farm-data-acquisition`, `farm-report-automation`, `farm-research`, `farm-scientific-advisor`, `iot-control-safety`, `irrigation-advisor`, `pineapple-disease-diagnosis`, `pineapple-md2-expert`, `rag-evidence`, `sensor-validation`, `weather-analysis`).
- **Agent Memory** (`backend/app/memory/`): Lưu trữ và truy xuất tóm tắt hội thoại, hồ sơ nông dân/nông trại và bộ nhớ quy trình, có cài đặt bật/tắt riêng tư tại `/api/v1/memory`.

### 4.3 Mô hình Nông học FAO-56 & Thời tiết Open-Meteo
- **Động cơ tính toán độc lập** (`backend/app/services/irrigation/fao56_service.py`): Bọc thư viện `pyfao56` (`1.4.3`) để tính $ET_0$, $ET_c$, $ET_a$ và cập nhật độ cạn kiệt ẩm vùng rễ $D_r$ hoàn toàn xác định (không phụ thuộc LLM).
- **Tham số Dứa MD2** (`backend/app/services/irrigation/crop_parameters.py`): Thiết lập theo chuẩn FAO-56 Bảng 12 ($K_{cm,\text{ini}} = 0.50$, $K_{cm,\text{mid}} = 0.30$, $K_{cm,\text{end}} = 0.30$) kèm gắn nhãn nguồn gốc dữ liệu (`CalibrationStatus` & `DataSourceType`).
- **Dữ liệu Khí tượng** (`backend/app/services/weather/open_meteo.py`, `service.py`): Lấy quan trắc hiện tại, chuỗi quá khứ và dự báo 7 ngày từ Open-Meteo (kèm cache 15 phút trong bảng `weather_cache`) phục vụ cân bằng nước trên Dashboard và khóa an toàn mưa lớn.

### 4.4 IoT Safety Interlock & Điều khiển Máy bơm
- **Pipeline Zero-Trust** (`backend/app/services/device_command_service.py` & `backend/app/guardrails/iot_safety_interlock.py`):
  1. Kiểm tra xác thực người dùng & quyền `device.control` (`ADMIN`, `FARM_MANAGER`, `FARMER`).
  2. Kiểm tra phạm vi sở hữu nông trại (`require_farm_access`, hỗ trợ manager nhiều farm qua `FarmAssignmentRepository`).
  3. **Xác nhận 2 bước** (`action_confirmation.py`): Lệnh bật bơm khi chưa có `action_id` sẽ trả về `pending_confirmation` kèm token một lần (TTL 5 phút, gắn chặt `user_id`, `farm_id`, `device_id`, `action` và hash tham số chống replay).
  4. **Khóa liên động an toàn (`IoTSafetyInterlock`)**: Với các lệnh điều khiển tự động (`manual_override=False`), chặn bật bơm nếu thiếu dữ liệu độ ẩm đất (fail-closed), độ ẩm đất `>= 38.0%` (`HIGH_SOIL_MOISTURE_LOCKOUT`), hoặc dự báo mưa `>= 15.0 mm` (`FORECAST_RAIN_LOCKOUT`).
  5. **Điều khiển thủ công trên Dashboard**: `FarmMonitoringDashboard.jsx` hỗ trợ chọn đúng trạm đang hoạt động/có bơm, truyền `manual_override: true` và cung cấp 2 nút **BẬT MÁY BƠM** / **TẮT MÁY BƠM** độc lập (vẫn hiển thị cảnh báo độ ẩm cao nhưng không khóa thao tác thủ công của người vận hành).
  6. **Gửi lệnh & Phản hồi**: Cập nhật đồng thời ThingsBoard `timeseries/ANY`, `SHARED_SCOPE` attributes và gửi RPC `oneway` (`set_coil`, `setValue`, `setPump`), trả về lỗi `502` nếu thiết bị ThingsBoard từ chối toàn bộ kênh truyền.

### 4.5 RAG Đa phương thức & Document Intelligence
- **Pipeline Xử lý PDF** (`backend/app/rag/document_intelligence/`): Bóc tách cấu trúc tài liệu chuẩn (Trang bìa, Mục lục, Danh sách đánh số, Đoạn văn, Bảng biểu đa trang `table_stitching.py`, Hình ảnh/Sơ đồ `figure_extractor.py`) và động cơ truy vấn bảng xác định `table_qa_engine.py`.
- **Hàng đợi Phê duyệt Chuyên gia**: Tài liệu tải lên được chuẩn hóa và giữ ở trạng thái chờ duyệt tại `/app/review-queue`; chỉ `AGRICULTURAL_EXPERT` có quyền phê duyệt (`kb.approve`, `kb.review_content`) trước khi đưa vào chỉ mục vector.
- **Hybrid Retrieval** (`backend/app/rag/`): Kết hợp tìm kiếm ngữ nghĩa Dense (`BAAI/bge-m3`) và từ khóa Sparse (BM25) trên Qdrant, có chuẩn hóa tiếng Việt (`vietnamese_normalizer.py`), reranker và guardrail kiểm chứng trích dẫn (`citation_guardrail.py`).

### 4.6 Không gian Quản lý MCP & Tích hợp Ngoài
- **MCP Management Workspace** (`/app/mcp-workspace`): Quản trị tập trung danh sách MCP Server, danh mục Tool kèm phân loại rủi ro, bảng điều khiển chạy thử công cụ (Execution Console) và lịch sử thực thi (`mcp.audit`).
- **Tích hợp Notion & Google Workspace**:
  - **Notion MCP**: Kết nối Streamable HTTP tới `https://mcp.notion.com/mcp` qua OAuth 2.0 PKCE.
  - **Google Drive MCP & Gmail API**: Kết nối Google Cloud OAuth 2.0 để tìm kiếm/đọc/tạo tệp trên Drive và gửi email cảnh báo ngưỡng cảm biến theo quy tắc (`gmail_notifications.py`).

### 4.7 Chẩn đoán Bệnh Dứa, VietGAP, Truy xuất QR & Giọng nói
- **Chẩn đoán Bệnh Dứa** (`backend/app/services/edge_impulse_client.py`, `api/v1/disease.py`): Gửi ảnh lá dứa tới container `pineapple-disease-inference` (cổng `1337`) để phân loại 4 lớp: `Fusarium`, `Healthy`, `Leaf Blight`, `Mealybug Wilt` kèm đánh giá ngưỡng độ tin cậy.
- **Hồ sơ VietGAP & Báo cáo** (`api/v1/vietgap.py`, `reports.py`, `farm_log.py`, `batch.py`): Quản lý 4 biểu mẫu Phụ lục C (`C.1` đến `C.4` theo TCVN 11892-1:2026), kiểm tra tính đầy đủ hồ sơ, lên lịch xuất báo cáo định kỳ, tạo lô nông sản và cấp mã QR truy xuất nguồn gốc công khai tại `/traceability`.
- **Tương tác Giọng nói** (`api/v1/speech.py`): Hỗ trợ STT/TTS tiếng Việt (`vi-VN`) với các provider `browser`, `azure`, `local`.

---

## 5. Danh Mục REST API (`/api/v1`) & Giao Diện Web

### Backend API Routers (`backend/app/api/v1/router.py`)
| Nhóm Chức năng | Prefix / Router | Mô tả |
|---|---|---|
| Xác thực & Người dùng | `/auth`, `/users` | Đăng nhập JWT, refresh token, quản lý tài khoản & phân quyền |
| Trò chuyện & AI Runtime | `/chat`, `/llm`, `/memory`, `/observability`, `/evaluation` | Chat SSE streaming, chuyển đổi Ollama/Azure, bộ nhớ Agent, theo dõi latency & đánh giá |
| Nông trại & Thiết bị IoT | `/farms`, `/devices`, `/telemetry`, `/hardware`, `/alarms` | Quản lý trang trại/tọa độ GPS, thiết bị ThingsBoard, điều khiển bơm `/devices/pump`, lịch sử `/hardware/history` |
| Tưới tiêu & Phân tích | `/irrigation`, `/analytics`, `/recommendation`, `/pricing` | Tính toán FAO-56, cân bằng nước, thống kê chu kỳ bơm, khuyến cáo & bảng giá |
| Bệnh hại & Giọng nói | `/disease`, `/speech` | Chẩn đoán ảnh lá dứa (Edge Impulse), cấu hình & tổng hợp STT/TTS |
| Tri thức & VietGAP | `/knowledge`, `/vietgap`, `/farm-logs`, `/batches`, `/reports` | Kho tri thức Qdrant, duyệt tài liệu, biểu mẫu VietGAP C.1–C.4, QR lô hàng, xuất PDF/Excel |
| MCP & Thông báo | `/mcp`, `/google-drive-mcp`, `/gmail-notifications`, `/notifications` | Quản trị MCP Servers/Tools/Executions, OAuth Notion/Google Drive, cảnh báo in-app & email |

### Giao diện Web Frontend (`frontend/src/App.jsx`)
- **Trang công khai**: `/` (Landing), `/login` (Đăng nhập), `/traceability` (Tra cứu QR truy xuất nguồn gốc).
- **Trang bảo vệ (`/app/*`)**:
  - `/app/chat`: Trợ lý AI (hỗ trợ SSE streaming, thu gọn sidebar `Ctrl+B`, giọng nói).
  - `/app/dashboard`: Bảng điều khiển giám sát vi khí hậu, biểu đồ cảm biến & chu kỳ bơm, điều khiển bơm thủ công, cân bằng nước FAO-56, bản đồ vị trí Leaflet (`?tab=devices` cho Quản lý thiết bị).
  - `/app/cultivation-records`: Hồ sơ canh tác VietGAP Phụ lục C & Báo cáo (`?tab=vietgap`, `?tab=reports`).
  - `/app/knowledge` & `/app/review-queue`: Quản lý tài liệu tri thức & Hàng đợi duyệt của chuyên gia.
  - `/app/resources`: Quản lý người dùng, nhân công và trang trại (`?tab=users`, `?tab=staff`, `?tab=farms`).
  - `/app/mcp-workspace`: Không gian Quản lý MCP, Notion/Google Drive OAuth & Execution Console.
  - `/app/notifications`: Thông báo hệ thống & Quy tắc cảnh báo Email (`?tab=email`).
  - `/app/docs`: Trung tâm tài liệu, thông số Dứa MD2, AI Tools, Observability & Evaluation.

---

## 6. Hướng Dẫn Cài Đặt & Triển Khai

### Cách 1: Khởi chạy bằng Docker Compose

Sao chép file cấu hình mẫu `.env.example` thành `.env` và điền các khóa API cần thiết (`THINGSBOARD_*`, `AZURE_OPENAI_*` hoặc Ollama, `EDGE_IMPULSE_API_KEY`, v.v.):

```bash
cp .env.example .env
docker compose up -d
docker compose ps
```

Các dịch vụ trong `docker-compose.yml`:
- `postgres` (`5432`), `redis` (`6379`), `qdrant` (`6333`/`6334`), `ollama` (`11434`)
- `pineapple-disease-inference` (`1337` nội bộ)
- `backend` (`8000` — Swagger UI tại `http://localhost:8000/docs` khi `DEBUG=true`)
- `frontend` (`3000` — Giao diện chính tại `http://localhost:3000`)
- `nginx` (`80` — Reverse proxy)

### Cách 2: Môi trường Phát triển Cục bộ (Local Dev)

1. **Khởi động các dịch vụ nền**:
   ```bash
   docker compose up -d postgres redis qdrant ollama
   ```
2. **Cài đặt và chạy Backend (FastAPI)**:
   ```bash
   cd backend
   python -m venv venv
   # Windows: venv\Scripts\activate
   # Linux/macOS: source venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   alembic upgrade head
   python scripts/seed_users.py
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```
3. **Cài đặt và chạy Frontend (React + Vite)**:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   *(Khởi chạy MCP Server STDIO độc lập khi cần kết nối với client ngoài: `cd backend && python -m app.mcp.main`)*

### Tài khoản Mẫu & Phân quyền RBAC

Hệ thống định nghĩa 5 vai trò trong `backend/app/core/permissions.py`: `ADMIN`, `FARM_MANAGER`, `FARMER`, `AGRICULTURAL_EXPERT`, `VIEWER`.

Script `backend/scripts/seed_users.py` khởi tạo sẵn 4 tài khoản mẫu (mật khẩu chung: `Password123!`):

| Username | Email | Mật khẩu | Vai trò (`UserRole`) |
|---|---|---|---|
| `admin` | `admin@smartfarm.com` | `Password123!` | `ADMIN` |
| `manager` | `manager@smartfarm.com` | `Password123!` | `FARM_MANAGER` |
| `farmer` | `farmer@smartfarm.com` | `Password123!` | `FARMER` |
| `expert` | `expert@smartfarm.com` | `Password123!` | `AGRICULTURAL_EXPERT` |

---

## 7. Kiểm Thử & Bộ Đánh Giá Khoa Học (`evaluation/`)

### 1. Kiểm thử Backend bằng Pytest
```bash
# Chạy trong container backend:
docker exec smartfarm-backend pytest tests/integration/test_pump_control_integration.py tests/remediation/test_p0_security.py -v
docker exec smartfarm-backend pytest tests/document_intelligence/ -v
docker exec smartfarm-backend pytest tests/test_tool_security.py tests/rag/test_rag_config_audit.py -v
```

### 2. Kiểm tra Biên dịch Frontend
```bash
cd frontend
npm run build
```

### 3. Bộ Khung Đánh Giá Khoa Học (`evaluation/cli.py` & `evaluation/tests/run_agent_audit.py`)
```bash
# Kiểm tra toàn vẹn Gold Datasets & chống rò rỉ dữ liệu (Data Leakage)
python evaluation/cli.py list-datasets
python evaluation/cli.py validate-datasets

# Chạy các benchmark chuyên biệt (FAO-56, Safety, Retrieval, Controlled Experiments)
python evaluation/cli.py run-fao56
python evaluation/cli.py run-safety
python evaluation/cli.py run-retrieval

# Chạy bộ kiểm toán Agent Runtime (T01 - T16)
python evaluation/tests/run_agent_audit.py
```

---
*Smart Farm AIoT — Hệ thống Giám sát Nông nghiệp Thông minh & Hỗ trợ Ra quyết định Canh tác Dứa MD2.*
