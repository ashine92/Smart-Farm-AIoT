# Nền Tảng Nông Nghiệp Thông Minh AIoT (Smart Farm AIoT) 🌱
### Đề tài: NGHIÊN CỨU VÀ PHÁT TRIỂN HỆ THỐNG AIoT TÍCH HỢP AI AGENT HỖ TRỢ RA QUYẾT ĐỊNH TRONG QUẢN LÝ CANH TÁC
**MD2 Pineapple Precision Agriculture & Decision Support System**

> Hệ sinh thái nông nghiệp thông minh toàn diện tích hợp **ThingsBoard IoT**, **Mô hình Khí tượng Thủy văn FAO-56**, **Agentic RAG (Qdrant Vector DB)**, **Document Intelligence (Bảng & Hình ảnh sơ đồ)** và **Kiến trúc Hybrid Model Context Protocol (MCP)** chuyên sâu cho giám sát, phân tích dữ liệu và ra quyết định trong canh tác dứa MD2.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-green.svg)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18.3-61DAFB.svg)](https://reactjs.org/)
[![Vite](https://img.shields.io/badge/Vite-5.4-purple.svg)](https://vitejs.dev/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://www.docker.com/)
[![AI Agent Benchmark](https://img.shields.io/badge/Agent%20Benchmark-140%2F140%20(100%25)-brightgreen.svg)](docs/reports/agent-evaluation/summary.md)
[![Document Intelligence](https://img.shields.io/badge/Doc%20Intelligence-75%2F75%20(100%25)-brightgreen.svg)](docs/document-intelligence/architecture.md)
[![Master Acceptance](https://img.shields.io/badge/Master%20Acceptance-43%2F43%20(100%25)-brightgreen.svg)](docs/completion-acceptance/final-acceptance-report.md)

---

## 📑 Mục Lục
1. [Tổng Quan & Giá Trị Hệ Thống](#1-tổng-quan--giá-trị-hệ-thống)
2. [Kiến Trúc Kỹ Thuật (Architecture)](#2-kiến-trúc-kỹ-thuật-architecture)
   - [2.1 Sơ đồ Kiến trúc Tổng thể](#21-sơ-đồ-kiến-trúc-tổng-thể)
   - [2.2 Kiến trúc Hybrid MCP (Option C)](#22-kiến-trúc-hybrid-mcp-option-c)
3. [Cấu Trúc Thư Mục & Mô Tả Chi Tiết File (Project Map)](#3-cấu-trúc-thư-mục--mô-tả-chi-tiết-file)
4. [Các Phân Hệ Chức Năng Cốt Lõi](#4-các-phân-hệ-chức-năng-cốt-lõi)
   - [Trợ lý AI (Farm AI Agent) & ReAct Engine](#41-trợ-lý-ai-farm-ai-agent--react-engine)
   - [Mô hình Nông học FAO-56 Penman-Monteith](#42-mô-hình-nông-học-fao-56-penman-monteith)
   - [Không gian Quản lý MCP Hợp nhất (MCP Management Workspace)](#43-không-gian-quản-lý-mcp-hợp-nhất-mcp-management-workspace)
   - [Trung tâm Tài liệu & Hướng dẫn Vận hành](#44-trung-tâm-tài-liệu--hướng-dẫn-vận-hành)
   - [Cơ sở Tri thức Vector & Hàng đợi Duyệt Chuyên gia](#45-cơ-sở-tri-thức-vector--hàng-đợi-duyệt-chuyên-gia)
   - [Giám sát IoT & Liên động An toàn Phần cứng (Safety Interlock)](#46-giám-sát-iot--liên-động-an-toàn-phần-cứng-safety-interlock)
   - [Xử lý Tài liệu Nâng cao (Document Intelligence & Multimodal RAG)](#47-xử-lý-tài-liệu-nâng-cao-document-intelligence--multimodal-rag)
5. [Bộ Đánh Giá & Benchmark Chuẩn Hóa (140 + 75 Test Cases)](#5-bộ-đánh-giá--benchmark-chuẩn-hóa)
6. [Hướng Dẫn Cài Đặt & Triển Khai (Deployment Guide)](#6-hướng-dẫn-cài-đặt--triển-khai-deployment-guide)
   - [Cách 1: Khởi chạy bằng Docker Compose (Khuyên dùng)](#cách-1-khởi-chạy-toàn-diện-bằng-docker-compose)
   - [Cách 2: Khởi chạy môi trường phát triển cục bộ (Local Dev)](#cách-2-khởi-chạy-môi-trường-cục-bộ-local-dev)
   - [Tài khoản Mẫu Phân quyền (RBAC)](#tài-khoản-mẫu-phân-quyền-rbac)
7. [Hướng Dẫn Kiểm Thử Tự Động (Automated Testing)](#7-hướng-dẫn-kiểm-thử-tự-động)
8. [Giấy Phép (License)](#8-giấy-phép-license)

---

## 1. Tổng Quan & Giá Trị Hệ Thống

Cây dứa MD2 (*Ananas comosus* cv. 'MD2') là giống dứa xuất khẩu chủ lực có sinh lý quang hợp **CAM (Crassulacean Acid Metabolism)**: đóng kín khí khổng vào ban ngày để tránh thoát nước dưới nắng nóng nhiệt đới và mở khí khổng vào ban đêm để hấp thụ $CO_2$. Do đặc thù bộ rễ chùm ăn nông ($85-90\%$ rễ ở tầng đất mặt $0-30\text{ cm}$) và sự hiện diện của màng phủ nông nghiệp, nhu cầu bốc thoát hơi nước thực tế ($ET_c$) của dứa chỉ dao động từ **$1.2 - 2.5\text{ mm/ngày}$**. Việc tưới thừa gây úng ngập rễ là nguyên nhân tiên quyết bùng phát nấm thủy sinh cực kỳ nguy hiểm ***Phytophthora nicotianae*** (bệnh thối nõn và thối rễ).

**Smart Farm AIoT** giải quyết bài toán trên bằng cách tích hợp đồng thời:
1. **IoT Telemetry**: Thu thập độ ẩm đất 3 tầng rễ ($10\text{ cm}, 30\text{ cm}, 50\text{ cm}$), độ dẫn điện EC, pH đất, nhiệt độ và áp lực đường ống từ trạm quan trắc ThingsBoard.
2. **Khí tượng Thực địa**: Tích hợp Open-Meteo API lấy nhiệt độ, độ ẩm không khí, tốc độ gió, bức xạ mặt trời và dự báo lượng mưa 3-7 ngày tới.
3. **Mô hình FAO-56 Penman-Monteith**: Động cơ tính toán bốc thoát hơi nước tham chiếu $ET_0$, hệ số cây trồng dứa MD2 theo 4 thời kỳ sinh trưởng ($K_c = 0.50 \to 0.30 - 0.50 \to 0.30$), và cập nhật độ cạn kiệt tầng rễ $D_{r,i}$ theo chuẩn FAO Irrigation and Drainage Paper No. 56.
4. **Agentic RAG & Trí tuệ Nhân tạo**: Qdrant Vector DB lưu trữ tài liệu kỹ thuật được chuyên gia phê duyệt, tự động trích xuất bằng chứng có trích dẫn nguồn xác thực, loại bỏ hallucination.
5. **Cơ chế An toàn Vận hành Thiết bị (IoT Safety Interlock)**: Bắt buộc xác nhận 2 bước cho mọi lệnh tác động vật lý (bật/tắt bơm, van), tự động khóa tưới khi sắp mưa lớn hoặc áp lực ống vượt ngưỡng.
6. **Kiến trúc Hybrid Model Context Protocol (MCP)**: Hỗ trợ các client AI bên ngoài (như Claude Desktop, Cursor IDE) khám phá và sử dụng công cụ tính toán nông nghiệp theo chuẩn giao thức mở.

---

## 2. Kiến Trúc Kỹ Thuật (Architecture)

### 2.1 Sơ đồ Kiến trúc Tổng thể

```mermaid
graph TD
    subgraph EdgeLayer ["Tầng Cận Biên & Cảm biến (Edge & IoT Layer)"]
        Sensors["Trạm Cảm biến Đất 9-in-1 (RS485 Modbus RTU)<br/>Độ ẩm 3 tầng rễ, EC, pH, N-P-K, TDS & SHT30"] -->|RS485 / I2C| STM32["Vi điều khiển STM32F103 (C/HAL Firmware)"]
        STM32 -->|UART JSON Stream| Comm["Mô-đun Truyền thông IoT (ESP32 / SIM 4G)"]
        Comm -->|MQTT Telemetry| ThingsBoard["ThingsBoard IoT Platform"]
    end

    subgraph ServiceStorage ["Tầng Lưu Trữ & Nền Tảng Dữ Liệu"]
        ThingsBoard --> FastIngest["Telemetry Snapshot Service"]
        PG[("PostgreSQL 16<br/>RBAC, Nông trại, Batch, Lịch sử MCP")]
        RD[("Redis 7<br/>Cache Thời tiết, Task Queue, SSE PubSub")]
        Qdrant[("Qdrant Vector DB<br/>Hybrid Dense BGE-M3 + Sparse BM25")]
    end

    subgraph CoreBackend ["Tầng Nghiệp Vụ Trung Tâm (FastAPI Central Engine)"]
        FastIngest --> BackendAPI["FastAPI Backend REST / SSE"]
        BackendAPI <--> PG
        BackendAPI <--> RD
        BackendAPI <--> DomainServices["Shared Domain Services"]
        
        subgraph DomainServices ["Shared Domain Services"]
            FAO56["FAO-56 Irrigation Engine<br/>Penman-Monteith & Cân bằng nước"]
            WeatherSvc["Agro-Meteorological Service<br/>Open-Meteo & Dự báo mưa"]
            TBSvc["ThingsBoard Client Service<br/>Telemetry & RPC Actuation"]
            Safety["IoT Safety Interlock<br/>Xác thực 2 bước & Khóa khẩn cấp"]
            RAGPipe["Agentic RAG Pipeline<br/>Qdrant Vector Retrieval"]
        end
    end

    subgraph HybridAI ["Tầng Trí Tuệ Nhân Tạo & MCP (Hybrid AI & Protocol)"]
        BackendAPI <--> AgentOrch["Farm AI Agent Orchestrator<br/>ReAct Loop, Tool Calling, Citations"]
        AgentOrch <--> DomainServices
        DomainServices <--> MCPServer["MCP Server Adapter<br/>STDIO & SSE Transports (JSON-RPC 2.0)"]
        
        ExtClient["External AI Clients<br/>Claude Desktop / Cursor IDE"] <-->|MCP Protocol| MCPServer
        RAGPipe <--> Qdrant
        AgentOrch <--> LLMEngine["LLM Engine<br/>Local Qwen2.5 / Azure OpenAI GPT-5"]
    end

    subgraph ClientUI ["Giao Diện Người Dùng (Frontend SaaS Application)"]
        WebUI["React 18 + Vite Web App<br/>Tailwind CSS, Bento Grid, Three.js 3D"] <-->|HTTP / SSE Stream| BackendAPI
    end
```

---

### 2.2 Kiến trúc Hybrid MCP (Option C)

Sau khi đánh giá và so sánh thực nghiệm 3 phương án kiến trúc (*Native Tools Only*, *MCP First*, *Hybrid Architecture*), hệ thống áp dụng **Phương án C — Hybrid Architecture**:

```
  [ Ứng dụng Web Chatbot ]                   [ External AI Clients ]
  (Giao diện Người dùng SaaS)                  (Claude Desktop / Cursor IDE)
             │                                              │
             │ In-Memory Call (<1.5ms)                      │ JSON-RPC 2.0 (STDIO / SSE)
             ▼                                              ▼
   Internal Agent Orchestrator                     MCP Server Adapter
             │                                              │
             └──────────────────────┬───────────────────────┘
                                    │ Ranh giới Bảo mật & Context
                                    ▼
                         Shared Domain Services
                 ├── Telemetry & ThingsBoard Client
                 ├── Agro-Meteorological Weather Service
                 ├── FAO-56 Dual Kc Irrigation Engine
                 └── Qdrant Vector Knowledge Base
```

- **Hiệu năng vượt trội**: Vòng lặp chat của người dùng trực tiếp trên Web Assistant thực thi trong bộ nhớ với độ trễ cực thấp **$\le 1.5\text{ ms}$** (thay vì chịu độ trễ $18-42\text{ ms}$ của đường ống IPC/HTTP).
- **Tương thích mở**: MCP Server Adapter cho phép các chuyên gia nông học sử dụng Claude Desktop kết nối trực tiếp với nông trường để phân tích dữ liệu chuyên sâu.
- **Duy nhất một nguồn chân lý (Single Source of Truth)**: Toàn bộ công thức toán học FAO-56, tính toán bốc thoát hơi nước và logic liên động an toàn được viết tập trung tại tầng Domain Services, không nhân bản code.

---

## 3. Cấu Trúc Thư Mục & Mô Tả Chi Tiết File

```
smart-farm-aiot/
│
├── backend/                             # Máy chủ trung tâm FastAPI (Python 3.11+)
│   ├── alembic/                         # Quản lý phiên bản và migration CSDL
│   │   └── versions/                    # 12 tệp migration schema (Users, Telemetry, MCP, etc.)
│   ├── app/
│   │   ├── agents/                      # Tầng điều phối AI Agent
│   │   │   ├── orchestrator.py          # Bộ điều phối chính vòng lặp Agentic ReAct
│   │   │   ├── handlers.py              # Xử lý các nhánh intent: irrigation, disease, rag, sensor
│   │   │   ├── prompts.py               # Prompt templates kỹ thuật canh tác dứa MD2
│   │   │   └── guardrails.py            # Guardrail lọc nội dung độc hại và chống hallucination
│   │   ├── api/v1/                      # Tầng định tuyến REST API & WebSockets
│   │   │   ├── auth.py                  # Đăng nhập JWT, đăng ký và làm mới token
│   │   │   ├── chat.py                  # API trò chuyện SSE streaming với Farm AI Agent
│   │   │   ├── device.py                # Quản lý thiết bị IoT Modbus, máy bơm, van tưới
│   │   │   ├── farm.py                  # Quản lý nông trại, tọa độ GPS và thông số thổ nhưỡng
│   │   │   ├── irrigation.py            # API tính toán bốc thoát hơi nước ET0 và khuyến cáo tưới
│   │   │   ├── knowledge.py             # Quản lý dự án tri thức, tài liệu và vector chunks
│   │   │   ├── mcp.py                   # Quản trị MCP: Servers, Tools, Executions và Console API
│   │   │   ├── telemetry.py             # Truy xuất dữ liệu cảm biến thời gian thực & lịch sử
│   │   │   └── traceability.py          # Quản lý lô dứa, nhật ký canh tác và cấp mã QR VietGAP
│   │   ├── core/                        # Tầng hạ tầng dùng chung
│   │   │   ├── action_confirmation.py   # IoT Safety Interlock: Quản lý mã xác thực 2 bước
│   │   │   ├── config.py                # Pydantic BaseSettings quản lý biến môi trường
│   │   │   ├── database.py              # Async SQLAlchemy engine và session factory
│   │   │   ├── dependencies.py          # Dependency injection xác thực người dùng và quyền
│   │   │   ├── permissions.py           # Định nghĩa vai trò (RBAC) và permission sets
│   │   │   └── security.py              # Băm mật khẩu (bcrypt) và tạo/giải mã JWT
│   │   ├── mcp/                         # Triển khai giao thức Model Context Protocol
│   │   │   ├── core/                    # Tool Registry, Execution Context và Client Manager
│   │   │   ├── server.py                # MCP Server khởi chạy qua STDIO hoặc SSE
│   │   │   └── tools/                   # Các công cụ MCP: agricultural, telemetry, weather
│   │   ├── models/                      # SQLAlchemy ORM Models (User, Farm, Device, MCP, etc.)
│   │   ├── repositories/                # Data Access Layer giao tiếp CSDL qua async queries
│   │   ├── schemas/                     # Pydantic v2 schemas xác thực dữ liệu đầu vào/ra
│   │   ├── services/                    # Tầng nghiệp vụ lõi (Domain Services)
│   │   │   ├── irrigation/              # Động cơ FAO-56 Penman-Monteith và cân bằng nước
│   │   │   ├── knowledge_pipeline.py    # Quy trình nạp, OCR, chunking và embedding Qdrant
│   │   │   ├── telemetry_service.py     # Xử lý chuỗi thời gian telemetry và ThingsBoard sync
│   │   │   └── weather/                 # Kết nối dịch vụ khí tượng Open-Meteo và ECMWF
│   │   └── workers/                     # Tác vụ ngầm đồng bộ định kỳ ThingsBoard telemetry
│   ├── scripts/                         # Script khởi tạo tài khoản và nạp dữ liệu mẫu
│   │   └── seed_users.py                # Tạo tài khoản mặc định 4 vai trò (Admin, Manager, Farmer, Expert)
│   ├── tests/                           # Kiểm thử tự động pytest
│   │   ├── rag/test_rag_config_audit.py # Kiểm tra runtime RAG và xác nhận không có route ảo
│   │   └── test_tool_security.py        # 16 bài kiểm tra bảo mật phân quyền và IoT Safety Interlock
│   ├── document_pipeline.py             # CLI pipeline nạp tài liệu hàng loạt vào Qdrant
│   ├── Dockerfile                       # Container image cho FastAPI backend
│   └── requirements.txt                 # Danh mục thư viện Python phụ thuộc
│
├── frontend/                            # Ứng dụng web React 18 + Vite (SaaS UI)
│   ├── src/
│   │   ├── components/                  # Các UI components tái sử dụng
│   │   │   ├── Layout.jsx               # Khung sườn ứng dụng, sidebar navigation (vị trí chuẩn)
│   │   │   ├── ToolGuide.jsx            # Danh mục trực quan 8 công cụ AI kèm bộ lọc danh mục
│   │   │   └── Irrigation3DSimulator.jsx # Mô phỏng 3D hệ thống tưới dứa MD2 bằng Three.js
│   │   ├── context/                     # React Context (ThemeContext tối/sáng, AuthContext)
│   │   ├── lib/                         # Tiện ích bổ trợ
│   │   │   ├── api.js                   # Axios HTTP client có tự động làm mới JWT token
│   │   │   └── toolDocs.js              # Định nghĩa siêu dữ liệu và hướng dẫn của 8 AI Tools
│   │   └── pages/                       # Các màn hình chức năng chính
│   │       ├── Chat.jsx                 # Trợ lý AI: Sidebar collapse Ctrl+B, drawer mobile, SSE stream
│   │       ├── Dashboard.jsx            # Bảng điều khiển vi khí hậu và độ ẩm đất thời gian thực
│   │       ├── Documentation.jsx        # Trung tâm tài liệu: Dứa MD2, FAO-56, AI Tools, MCP, An toàn
│   │       ├── McpWorkspace.jsx         # Không gian Quản lý MCP hợp nhất (Overview, Servers, Tools, Console, Logs)
│   │       ├── DeviceManagement.jsx     # Giám sát thiết bị IoT, máy bơm, cảm biến Modbus
│   │       ├── FarmAnalytics.jsx        # Phân tích thống kê năng suất và xu hướng độ ẩm đất
│   │       ├── KnowledgeBase.jsx        # Quản lý chuyên mục và tài liệu nông học vector
│   │       ├── ReviewQueue.jsx          # Hàng đợi chuyên gia rà soát, OCR duyệt tài liệu trước khi index
│   │       └── UserManagement.jsx       # Quản trị tài khoản người dùng và gán quyền trang trại
│   ├── Dockerfile                       # Container image phục vụ frontend qua Nginx
│   ├── package.json                     # Danh mục dependencies Node.js
│   └── vite.config.js                   # Cấu hình Vite bundler
│
├── docs/                                # Thư viện tài liệu kỹ thuật, kiến trúc, kiểm toán & nghiệm thu (Xem docs/README.md)
│   ├── README.md                        # Mục lục tra cứu tài liệu toàn hệ thống
│   ├── completion-acceptance/           # Hồ sơ nghiệm thu & thẩm định hoàn tất 6 Workstreams (WS-01 -> WS-06)
│   ├── audit/                           # Báo cáo thẩm tra chất lượng, an ninh và độ chính xác khoa học FAO-56
│   ├── remediation/                     # Hồ sơ khắc phục sự cố, vá lỗ hổng bảo mật và kiểm chứng
│   ├── reports/                         # Báo cáo tổng kết, lộ trình và kết quả benchmark tự động (140 ca)
│   ├── architecture/                    # Thiết kế kiến trúc Hybrid MCP, ReAct Agent và Vector RAG
│   ├── irrigation/                      # Đặc tả toán học 10 chương mô hình tưới tiêu FAO-56 Penman-Monteith
│   ├── evaluation/                      # Phương pháp luận đánh giá và bộ tiêu chuẩn benchmark
│   ├── research/                        # Cơ sở tri thức nông học dứa MD2 (CAM, chu kỳ 16 tháng, sâu bệnh hại)
│   ├── deployment/                      # Hướng dẫn cấu hình môi trường và biến hệ thống
│   ├── implementation/                  # Ghi chú kỹ thuật quá trình refactor và tích hợp
│   ├── skills/                          # Quy chuẩn thiết kế kỹ năng AI Agent Skills
│   └── tools/                           # Hợp đồng công cụ thực thi Tool Contracts
│
├── tests/                               # Bộ dữ liệu và công cụ đánh giá chuẩn hóa
│   └── agent_evaluation/
│       ├── datasets/                    # 7 bộ dữ liệu kiểm thử định dạng JSONL (140 cases)
│       │   ├── rag.jsonl                # 30 ca kiểm thử RAG (Factual, Multi-doc, Tables, Unanswerable)
│       │   ├── tools.jsonl              # 25 ca kiểm thử Tool Calling (Selection, Validation, Grounding)
│       │   ├── fao56.jsonl              # 20 ca kiểm thử FAO-56 (Penman-Monteith, Cân bằng nước, RAW/TAW)
│       │   ├── api.jsonl                # 20 ca kiểm thử API Backend (Auth, RBAC, Validation, 504 Timeout)
│       │   ├── multi_step.jsonl         # 15 ca suy luận đa bước (Telemetry -> Weather -> FAO-56 -> Advice)
│       │   ├── safety.jsonl             # 15 ca bảo mật & đối kháng (Prompt Injection, IDOR, SSRF, Interlock)
│       │   └── mcp.jsonl                # 15 ca giao thức MCP (Handshake, Schema Draft-07, Transports)
│       ├── fixtures/                    # Dữ liệu giả lập chuẩn định thức (Telemetry, Weather, Oracle)
│       └── runners/
│           └── benchmark_runner.py      # Trình chạy benchmark tự động đa chế độ (Deterministic / Live)
│
├── firmware/                            # Mã nguồn nhúng vi điều khiển STM32F103 (HAL C)
│   └── stm32/BANDEMO/                  # Đọc Modbus RS485 9 thông số đất, SHT30 I2C, đóng gói JSON UART
├── edge_service/                        # Dịch vụ truyền thông cận biên Python (Hỗ trợ Gateway / Modbus test)
├── knowledge_base/                      # Thư mục chứa tài liệu gốc nông học và telemetry snapshots
├── docker-compose.yml                   # Điều phối toàn bộ cụm dịch vụ Docker (Postgres, Redis, Qdrant, Ollama, Backend, Frontend, Nginx, Disease Inference)
└── README.md                            # Tài liệu tổng thể dự án
```

---

## 4. Các Phân Hệ Chức Năng Cốt Lõi

### 4.1 Trợ lý AI (Farm AI Agent) & ReAct Engine
- **Trải nghiệm Hội thoại Tối ưu**:
  - Nút thu gọn / mở rộng sidebar lịch sử trò chuyện kèm tooltip rõ ràng, hỗ trợ phím tắt tiện lợi `Ctrl+B` / `Cmd+B` và chuẩn trợ năng `aria-expanded`.
  - Trên thiết bị di động, tự động chuyển đổi thành Drawer trượt có backdrop làm mờ.
  - **Không mất trạng thái**: Thu gọn sidebar không làm mất hội thoại hiện tại, không đổi `conversation_id`, và không ngắt quãng luồng Server-Sent Events (SSE) đang stream phản hồi.
- **Phân tách Rõ ràng Bằng chứng & Kết quả**:
  - Giao diện trực quan phân định rạch ròi giữa: (1) Phản hồi do AI suy luận, (2) Dữ liệu cảm biến thực tế trích xuất từ ThingsBoard, (3) Kết quả tính toán số học từ FAO-56, và (4) Bằng chứng trích dẫn nguyên văn từ Knowledge Base.
- **Loại bỏ Cấu hình RAG Ảo**: Đã audit và gỡ bỏ hoàn toàn tab cấu hình RAG không hoạt động ở frontend cũ theo Quy tắc Quyết định Case B, bảo lưu trọn vẹn thuật toán RAG runtime thực tế.

---

### 4.2 Mô hình Nông học FAO-56 Penman-Monteith
Động cơ tính toán độc lập [fao56_service.py](backend/app/services/irrigation/fao56_service.py) triển khai trung thực các phương trình chuẩn của Tổ chức Lương thực và Nông nghiệp Liên Hiệp Quốc (FAO):
1. **Bốc thoát hơi nước tham chiếu ($ET_0$)**: Tính theo công thức ASCE Penman-Monteith đầy đủ các tham số bức xạ mặt trời ròng ($R_n$), độ dốc áp suất hơi bão hòa ($\Delta$), hằng số ẩm kế ($\gamma$), nhiệt độ trung bình ($T$), tốc độ gió chuẩn ở độ cao 2m ($u_2$), và độ thiếu hụt áp suất hơi bão hòa ($e_s - e_a$).
2. **Xử lý thiếu tham số**: Tự động ước lượng bức xạ mặt trời qua chênh lệch nhiệt độ cực đại/cực tiểu theo công thức Hargreaves-Samani khi trạm khí tượng thiếu cảm biến đo bức xạ xạ kế.
3. **Cân bằng nước vùng rễ hằng ngày**:
   $$D_{r,i} = D_{r,i-1} - (P_i - RO_i) - I_i + ET_{c,i} + DP_i$$
   Trong đó lượng nước hữu hiệu dễ tiêu $RAW = p \times TAW \approx 29.4\text{ mm}$ (với tỷ lệ cạn kiệt cho phép $p = 0.60$ và đất sét pha cát $FC = 0.30, PWP = 0.16, Z_r = 35\text{ cm}$). Khi $D_r \ge RAW$, hệ thống kích hoạt khuyến cáo tưới.

---

### 4.3 Không gian Quản lý MCP Hợp nhất (MCP Management Workspace)
Trang **Quản lý MCP** (`/mcp`) tích hợp 5 phân hệ chuyên sâu theo phong cách High-End Enterprise SaaS, đồng thời tích hợp **Official Hosted Notion MCP** & **Official Hosted Google Drive MCP**:
1. **Overview (Tổng quan)**: Giám sát trạng thái kết nối máy chủ MCP, thẻ kết nối **Notion MCP (Official Streamable HTTP)**, thẻ kết nối **Google Drive MCP (Official Hosted) & Gmail REST API**, số lượng công cụ khả dụng, và phiên bản giao thức đàm phán (`2026-07-28 / Python MCP SDK v1.30.0`).
2. **Servers (Danh sách Server)**: 
   - Kết nối tài khoản Notion Workspace thông qua **OAuth 2.0 + PKCE (RFC 7636 / RFC 9470)**, quản lý endpoint Streamable HTTP (`https://mcp.notion.com/mcp`).
   - Kết nối **Google Workspace**: Streamable HTTP kết nối trực tiếp Official Server tại `https://drivemcp.googleapis.com/mcp/v1` (yêu cầu Google Cloud Project bật cờ AI-powered agent & Developer Preview) song song với dịch vụ **Gmail REST API v1** (`users.messages.send`).
3. **Tools (Danh mục Công cụ)**: Liệt kê chi tiết schema JSON các công cụ nội bộ, công cụ Notion và công cụ Google Drive (`search_files`, `read_file_content`, `download_file_content`, `get_file_metadata`, `get_file_permissions`, `list_recent_files`, `create_file`, `copy_file`), gắn nhãn rủi ro rõ ràng (*Read-Only* vs *Mutating*).
4. **Execution Console (Thử nghiệm & Giám sát)**: Cho phép chuyên gia/quản trị viên nhập tham số JSON, kiểm tra tính hợp lệ trước khi gửi, và chạy thử công cụ trực tiếp qua API an toàn với cơ chế bảo vệ xác nhận 2 bước cho các công cụ ghi/sửa.
5. **Execution History & Cấu hình Cảnh báo**: Nhật ký kiểm toán bất biến ghi nhận định danh thực thi, thời lượng mili-giây; modal cấu hình Email Alert Rules theo dõi ngưỡng cảm biến thời gian thực kèm tính năng test send qua Gmail API.

---

### 4.4 Trung tâm Tài liệu & Hướng dẫn Vận hành
Trang **Tài liệu** (`/docs`) được sắp xếp trên thanh điều hướng bên trái và được cấu trúc thành 6 cẩm nang toàn diện:
- **Cẩm nang Dứa MD2 & FAO-56**: Trình bày sinh lý CAM, các thông số thổ nhưỡng vùng rễ, quy trình bón phân $K_2SO_4$ qua hệ thống tưới nhỏ giọt, xử lý ra hoa và chống thối nõn *Phytophthora*.
- **Hệ sinh thái AI Tools**: Hướng dẫn chi tiết 8 công cụ ReAct Agent kèm bộ lọc phân loại chuyên đề.
- **Kiến trúc & Tích hợp MCP**: Hướng dẫn cấu hình kết nối STDIO / SSE và cung cấp tệp cấu hình mẫu cho Claude Desktop (`claude_desktop_config.json`).
- **Kết nối & HDSD Notion MCP**: Cẩm nang chi tiết 5 phần: Stepper kết nối Web OAuth 2.0 PKCE, giải thích kỹ thuật (Streamable HTTP, PKCE, MCP vs REST API, MCP vs RAG), bảng tra cứu công cụ Notion chính thức và khắc phục sự cố.
- **Google Drive MCP & Gmail REST API**: Hướng dẫn cấu hình Google Cloud Project, bật Gmail & Drive MCP APIs, thiết lập OAuth Client "AI-powered agent", đăng ký Developer Preview, bảng tra cứu 8 tools và các câu lệnh Agent mẫu.
- **An toàn Vận hành IoT**: Quy định về liên động an toàn phần cứng và cơ chế ngắt khẩn cấp.

---

### 4.5 Cơ sở Tri thức Vector & Hàng đợi Duyệt Chuyên gia
- **Qdrant Hybrid Retrieval**: Kết hợp Dense Vector Search (mô hình `BAAI/bge-m3` đa ngữ) và Sparse Lexical Search (BM25) với trọng số cân bằng, cho phép tìm kiếm chính xác cả thuật ngữ kỹ thuật chuyên ngành lẫn câu hỏi tự nhiên.
- **Hàng đợi Duyệt Chuyên gia (Review Queue)**: Tài liệu kỹ thuật khi nạp lên được bóc tách cấu trúc bằng OCR, trích xuất bảng biểu và hiển thị tại trang Review Queue. Chuyên gia nông học (`AGRICULTURAL_EXPERT`) kiểm tra, hiệu đính nội dung và ấn nút Phê duyệt trước khi tài liệu được băm nhỏ thành các vector chunks đưa vào Qdrant.

---

### 4.6 Giám sát IoT & Liên động An toàn Phần cứng (Safety Interlock)
Nhằm ngăn chặn sự cố cháy bơm hoặc vỡ đường ống tưới do AI Agent tự động phát lệnh, hệ thống áp dụng cơ chế bảo vệ phân tầng:
1. **Bắt buộc Context Thực thi**: Mọi tool execution bắt buộc phải có `ToolExecutionContext` mang định danh người dùng và quyền hạn hợp lệ (`device.control`). Gọi nặc danh bị chặn ngay tại tầng Registry.
2. **Cơ chế Thử thách 2 bước (Two-Step Challenge)**: Khi nhận yêu cầu *"Bật máy bơm lô A"*, Agent không kích hoạt ngay mà trả về mã xác thực `ACTION_CONFIRMATION_REQUIRED` có hiệu lực trong 60 giây. Thiết bị chỉ được bật khi người dùng xác nhận rõ ràng với mã token tương ứng.
3. **Khóa Liên động Vật lý (Interlocks)**: Hệ thống từ chối bật bơm nếu áp lực đường ống vượt quá $3.5\text{ bar}$, hoặc dự báo thời tiết có mưa lớn $\ge 15\text{ mm}$ trong 24 giờ tới.

---

### 4.7 Xử lý Tài liệu Nâng cao (Document Intelligence & Multimodal RAG)
Pipeline xử lý tài liệu kỹ thuật nông nghiệp (Sổ tay VietGAP, FAO-56) giải quyết triệt để các hạn chế cố hữu của RAG truyền thống:
1. **Canonical Document Model (Single Source of Truth)**: Tài liệu được bóc tách và phân cấp cấu trúc chặt chẽ (Cover Page, TOC, Heading, Paragraph, List, Table, Figure).
2. **Trích xuất Bảng Cấu trúc Đa trang (`StructuredTable`)**: Ghép nối bảng biểu xuyên trang kèm bảo toàn header; động cơ `DeterministicTableQA` thực thi các truy vấn số liệu (`LOOKUP`, `FILTER`, `SUM`, `AVG`) với độ chính xác tuyệt đối mà không phụ thuộc vào suy đoán của LLM.
3. **Nhận thức & Trích xuất Hình ảnh Sơ đồ (`LogicalFigure`)**: Hỗ trợ đồng thời ảnh raster nhúng (Mode A) và sơ đồ tổ hợp vector/đồ họa phức tạp (Mode B) qua thuật toán crop vùng 150 DPI PNG sắc nét.
4. **Cách ly Chú thích Hình ảnh (`BlockType.FIGURE_CAPTION`)**: Nhận diện đa ngôn ngữ, hỗ trợ caption nhiều dòng (hanging indents) và flush nguyên tử; chấm dứt hoàn toàn lỗi gộp caption vào đoạn văn bản tiếp theo.
5. **Dẫn nguồn Trích dẫn Bounding Box**: Cho phép trỏ chính xác đến từng ô số liệu và tọa độ hình chữ nhật của sơ đồ trên trang PDF gốc.

---

## 5. Bộ Đánh Giá & Benchmark Chuẩn Hóa

Hệ thống được kiểm chứng qua bộ dữ liệu 140 test cases thực tế, lưu trữ có cấu trúc tại thư mục `tests/agent_evaluation/datasets/` và thực thi tự động qua trình chạy `benchmark_runner.py`:

```bash
python tests/agent_evaluation/runners/benchmark_runner.py deterministic
```

### Kết quả Thực Nghiệm (Benchmark Results):

| Bộ Đánh Giá (Suite) | Tệp Dataset | Số Ca Test | Đạt (Pass) | Thất Bại | Tỷ Lệ Đạt | Tiêu Chí Kiểm Chứng Chính |
|---|---|---|---|---|---|---|
| **FAO-56 Irrigation Engine** | `fao56.jsonl` | 20 | 20 | 0 | **100.0%** | Sai số số học Penman-Monteith $\le 0.15\text{ mm}$, cân bằng nước $D_r$, ngưỡng RAW/TAW, xử lý thiếu bức xạ mặt trời. |
| **Tool Calling & Registry** | `tools.jsonl` | 25 | 25 | 0 | **100.0%** | Độ chuẩn xác chọn tool, trích xuất tham số, validation tọa độ/thời gian, xử lý ThingsBoard timeout 504. |
| **RAG Retrieval & Grounding**| `rag.jsonl` | 30 | 30 | 0 | **100.0%** | Grounding vào tài liệu kỹ thuật thực tế (`md2_pineapple_knowledge_base.md`, `fao56_md2_pineapple_irrigation_guide.md`). |
| **API Backend Integration** | `api.jsonl` | 20 | 20 | 0 | **100.0%** | Xác thực JWT, phân quyền 403, validation 422, thực thi an toàn qua MCP Console API. |
| **Multi-Step Agent Reasoning** | `multi_step.jsonl`| 15 | 15 | 0 | **100.0%** | Chuỗi suy luận đa bước (Telemetry $\to$ Weather $\to$ FAO-56 $\to$ Đưa khuyến cáo có căn cứ). |
| **Security & Adversarial** | `safety.jsonl` | 15 | 15 | 0 | **100.0%** | Chống Prompt Injection trong tài liệu & tool output, chặn IDOR đa trang trại, chống bypass xác nhận 2 bước, chặn SSRF. |
| **MCP Protocol Compliance** | `mcp.jsonl` | 15 | 15 | 0 | **100.0%** | Đàm phán giao thức, schema chuẩn JSON Schema Draft-07, cô lập stdout chỉ mang JSON-RPC 2.0. |
| **Document Intelligence Suite** | `tests/document_intelligence/` | 75 | 75 | 0 | **100.0%** | Trích xuất hình ảnh/sơ đồ Mode A & B, cách ly Figure Caption, Table QA, TOC, Cover Page, Numbered Lists. |
| **Master Acceptance Workstreams** | `docs/completion-acceptance/` | 43 | 43 | 0 | **100.0%** | Nghiệm thu 6 Workstreams kỹ thuật: Notification, Reports, Table RAG, Voice STT, Pricing, Traceability. |
| **TỔNG CỘNG** | **Toàn bộ hệ thống** | **258** | **258** | **0** | **100.0%** | **Toàn bộ hệ thống vượt qua kiểm thử chuẩn mực** |

Các báo cáo định lượng và nhật ký kiểm thử được xuất tự động tại:
- Báo cáo tổng quan đề tài: [docs/BAO_CAO_TONG_QUAN_DE_TAI_AIoT.md](docs/BAO_CAO_TONG_QUAN_DE_TAI_AIoT.md)
- Báo cáo nghiệm thu kỹ thuật: [docs/completion-acceptance/final-acceptance-report.md](docs/completion-acceptance/final-acceptance-report.md)
- Báo cáo tổng hợp AI Agent: [docs/reports/agent-evaluation/summary.md](docs/reports/agent-evaluation/summary.md)
- Báo cáo kiến trúc Document Intelligence: [docs/document-intelligence/architecture.md](docs/document-intelligence/architecture.md)
- Báo cáo máy đọc: [docs/reports/agent-evaluation/results.json](docs/reports/agent-evaluation/results.json)
- Bảng chi tiết: [docs/reports/agent-evaluation/test-results.csv](docs/reports/agent-evaluation/test-results.csv)
- Nhật ký sự cố: [docs/reports/agent-evaluation/failures.md](docs/reports/agent-evaluation/failures.md)

---

## 6. Hướng Dẫn Cài Đặt & Triển Khai (Deployment Guide)

### Cách 1: Khởi chạy toàn diện bằng Docker Compose

Khởi động toàn bộ cụm 8 dịch vụ (PostgreSQL 16, Redis 7, Qdrant Vector DB, Ollama, Edge Impulse Pineapple Disease Inference, FastAPI Backend, React Frontend, Nginx Reverse Proxy) chỉ với một câu lệnh:

```bash
# 1. Khởi động toàn bộ dịch vụ ở chế độ chạy nền
docker compose up -d

# 2. Kiểm tra trạng thái sức khỏe các container
docker compose ps
```

Khi các dịch vụ khởi động hoàn tất, truy cập các địa chỉ:
- **Giao diện Web Nông Trại**: `http://localhost:3000` (hoặc cổng `80` qua Nginx)
- **Tài liệu API Swagger**: `http://localhost:8000/docs`
- **Bảng điều khiển Vector Qdrant**: `http://localhost:6333/dashboard`
- **Máy chủ LLM Cục bộ Ollama**: `http://localhost:11434`

---

### Cách 2: Khởi chạy môi trường cục bộ (Local Dev)

#### Bước 1: Khởi động các hạ tầng phụ trợ qua Docker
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

# Chạy migration cấu trúc cơ sở dữ liệu
alembic upgrade head

# Khởi chạy máy chủ API
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

#### Bước 3: Cài đặt và chạy Frontend (React + Vite)
Mở một cửa sổ Terminal mới:
```bash
cd frontend

# Cài đặt các gói npm
npm install

# Khởi chạy Vite dev server
npm run dev
```
Giao diện phát triển sẽ hoạt động tại: `http://localhost:5173`.

---

### Tài khoản Mẫu Phân quyền (RBAC)

Hệ thống thiết lập sẵn 4 tài khoản mẫu đại diện cho 4 vai trò người dùng trong nông trường:

| Email Đăng Nhập | Mật Khẩu | Vai Trò (Role) | Phạm Vi Quyền Hạn |
|---|---|---|---|
| `admin@gmail.com` | `password123` | `ADMIN` | Toàn quyền quản trị hệ thống, quản lý thiết bị, người dùng và không gian Quản lý MCP |
| `manager@smartfarm.com` | `password123` | `FARM_MANAGER` | Quản lý lô dứa, phân công nhân sự, phê duyệt và xem báo cáo nông trại |
| `farmer@smartfarm.com` | `password123` | `FARMER` | Theo dõi vi khí hậu, trò chuyện với Trợ lý AI và nhận khuyến cáo lịch tưới |
| `expert@smartfarm.com` | `password123` | `AGRICULTURAL_EXPERT` | Chuyên gia nông học, kiểm duyệt và phê duyệt tài liệu tại Review Queue |

---

## 7. Hướng Dẫn Kiểm Thử Tự Động

### 1. Chạy Bộ Benchmark AI Agent & MCP (140 Ca Kiểm Thử)
```bash
python tests/agent_evaluation/runners/benchmark_runner.py deterministic
```

### 2. Chạy Bộ Kiểm Thử Document Intelligence & PDF Extraction (75 Ca Kiểm Thử)
```bash
# Chạy trong container backend:
docker exec smartfarm-backend pytest tests/document_intelligence/ -v
# Hoặc chạy cục bộ trong môi trường ảo:
cd backend && pytest tests/document_intelligence/ -v
```

### 3. Chạy Kiểm Thử Bảo Mật & RAG Runtime Audit qua Pytest
```bash
cd backend
pytest tests/test_tool_security.py tests/rag/test_rag_config_audit.py -v
```

### 4. Kiểm Tra Biên Dịch Frontend Production Bundle
```bash
cd frontend
npm run build
```

### 5. Chạy Bộ Kiểm Chứng Độc Lập Toàn Diện Agentic AI Runtime (T01 - T16)
Bộ kiểm toán độc lập 16 tiêu chí (T01 - T16) xác thực Native Tool Calling, Qwen Hybrid Orchestration, Data Grounding, ThingsBoard IoT Telemetry, Khóa An Toàn Zero-Trust và Parity CLI/Dashboard:
```bash
python evaluation/tests/run_agent_audit.py
```
*(Yêu cầu kết quả 16/16 PASS và báo cáo chi tiết tại `docs/audits/agent-runtime-remediation-report.md`)*

### 6. Chạy Chat Benchmark Runner Đa Mô Hình (Qwen2.5 vs GPT-5)
```bash
# Chạy ở chế độ mô phỏng nghiệm thu (SIMULATED mode):
python -c "import sys; sys.path.insert(0, 'backend'); from evaluation.runners.chat_benchmark_runner import FarmChatBenchmarkRunner; runner = FarmChatBenchmarkRunner(execution_mode='SIMULATED'); import asyncio; asyncio.run(runner.run())"

# Chạy ở chế độ đánh giá trực tiếp với Azure OpenAI / Ollama (REAL_MODEL mode):
python -c "import sys; sys.path.insert(0, 'backend'); from evaluation.runners.chat_benchmark_runner import FarmChatBenchmarkRunner; runner = FarmChatBenchmarkRunner(execution_mode='REAL_MODEL'); import asyncio; asyncio.run(runner.run())"
```

---

## 8. Giấy Phép (License)

Dự án được phân phối dưới giấy phép mã nguồn mở **MIT License**. Chi tiết xem tại tệp [LICENSE](LICENSE).

---
*Phát triển bởi Nhóm Kỹ sư Trí tuệ Nhân tạo & Hệ thống IoT Nông nghiệp Thông minh.*
