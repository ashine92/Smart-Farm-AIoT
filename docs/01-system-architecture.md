# 01. Kiến Trúc Tổng Thể & Hạ Tầng Triển Khai

## 1. Sơ đồ Kiến trúc 5 Tầng

```mermaid
graph TD
    subgraph T1 ["1. Tầng Thiết bị Cận biên (Edge & Hardware)"]
        S1["Cảm biến đất 9 thông số (Modbus RTU RS485)"] --> MCU["STM32F103 (HAL C)<br/>firmware/stm32/BANCHINH"]
        S2["Cảm biến SHT30 (I2C)"] --> MCU
        BTN["Nút nhấn PA0 & Relay Máy bơm"] <--> MCU
        MCU -->|UART3 AT Commands / SIM7670C 4G| TB["ThingsBoard Cloud<br/>eu.thingsboard.cloud:1883"]
    end

    subgraph T2 ["2. Tầng Hạ tầng Dữ liệu & Lưu trữ"]
        PG[("PostgreSQL 16 (:5432)<br/>Dữ liệu nghiệp vụ, RBAC, VietGAP, Memory")]
        RD[("Redis 7 (:6379)<br/>Cache & Task Queue")]
        QD[("Qdrant (:6333/:6334)<br/>Vector DB Hybrid Dense + Sparse")]
        OL["Ollama (:11434)<br/>Local LLM (Qwen2.5)"]
    end

    subgraph T3 ["3. Tầng Nghiệp vụ Trung tâm (FastAPI :8000)"]
        API["FastAPI App (app/main.py)<br/>27 API Routers (/api/v1) + WebSocket"]
        WRK["Async Workers<br/>ThingsBoard Snapshot & Rapid Pump Monitor (3s)"]
        DOM["Domain Services<br/>FAO-56, Weather, Telemetry, DeviceCommand,<br/>VietGAP, Reports, Pricing, Speech"]
        GRD["Guardrails & Safety<br/>RBAC, ActionConfirmation, IoTSafetyInterlock"]
        API <--> PG
        API <--> RD
        API <--> DOM
        DOM <--> GRD
        WRK <--> TB
        DOM <--> TB
        DOM <--> QD
    end

    subgraph T4 ["4. Tầng Trí tuệ Nhân tạo, MCP & Thị giác"]
        AG["FarmAgent (Semantic Kernel)<br/>IntentRouter + SkillRouter + Orchestrator"]
        AZ["Azure OpenAI (GPT-5)"]
        EI["Edge Impulse Container (:1337)<br/>pineapple-disease-inference"]
        MCP["MCP Server (smartfarm-mcp STDIO)<br/>+ Notion & Google Drive MCP Clients"]
        API <--> AG
        AG <--> OL
        AG <--> AZ
        AG <--> DOM
        AG <--> MCP
        DOM <--> EI
    end

    subgraph T5 ["5. Tầng Trình diễn & Proxy"]
        FE["React 18 + Vite (:3000)"]
        NGX["Nginx Reverse Proxy (:80)<br/>docker/nginx/nginx.conf"]
        NGX -->|/api/, /docs, /health| API
        NGX -->|/| FE
    end
```

## 2. Kiến trúc Cụm Dịch vụ Docker (`docker-compose.yml`)

Hệ thống được điều phối qua 8 container trên bridge network `smartfarm`:

| Service | Container Name | Image / Build | Port | Vai trò |
|---|---|---|---|---|
| `postgres` | `smartfarm-postgres` | `postgres:16-alpine` | `5432` | CSDL quan hệ chính (PostgreSQL 16 + `asyncpg`) |
| `redis` | `smartfarm-redis` | `redis:7-alpine` | `6379` | Cache & Broker/Backend (`db 0/1/2`) |
| `qdrant` | `smartfarm-qdrant` | `qdrant/qdrant:latest` | `6333`, `6334` | Vector store cho RAG (HTTP & gRPC) |
| `ollama` | `smartfarm-ollama` | `ollama/ollama:latest` | `11434` | Suy luận LLM cục bộ (Qwen2.5) |
| `backend` | `smartfarm-backend` | `./backend/Dockerfile` | `8000` | Máy chủ API FastAPI (`uvicorn app.main:app --reload`) |
| `pineapple-disease-inference` | `smartfarm-disease-inference` | Edge Impulse Runner | `1337` (nội bộ) | Nhận diện bệnh lá dứa từ model `.eim` trong `./models` |
| `frontend` | `smartfarm-frontend` | `./frontend/Dockerfile` | `3000` | Ứng dụng web React 18 + Vite |
| `nginx` | `smartfarm-nginx` | `nginx:alpine` | `80` | Reverse proxy hợp nhất API, Swagger, Healthcheck & UI |

## 3. Reverse Proxy (`docker/nginx/nginx.conf`)

- Lắng nghe cổng `80`, sử dụng Docker DNS resolver `127.0.0.11` (`valid=10s`) để tránh cache IP cũ khi container restart.
- `client_max_body_size 500M` và timeout `300s` (`proxy_read_timeout`, `proxy_send_timeout`, `client_body_timeout`) để phục vụ upload PDF dung lượng lớn và luồng chat **Server-Sent Events (SSE)**.
- Định tuyến `/api/`, `/docs`, `/redoc`, `/openapi.json`, `/health` về `backend:8000`; mọi route còn lại về `frontend:3000` (kèm header `Upgrade`/`Connection` cho Vite HMR / WebSocket).

## 4. Vòng đời Ứng dụng Backend (`backend/app/main.py`)

Trong `lifespan(app)`:
1. Thiết lập logging có cấu trúc (`setup_logging()`).
2. Đăng ký toàn bộ MCP tools nội bộ vào `tool_registry` (`register_all_tools()`).
3. Khởi tạo/kiểm tra kết nối CSDL (`init_db()`).
4. Đồng bộ danh sách MCP tools hiện hành vào bảng `mcp_tools` trong PostgreSQL (`McpToolService.sync_tools`).
5. Quét và đồng bộ tự động tài liệu từ thư mục `knowledge_base/` (`get_knowledge_base_registry().sync_documents(auto_index=True)`).
6. Khởi chạy background workers:
   - `recommendation_worker.start()`
   - Tác vụ nền warm-up mô hình embedding `BAAI/bge-m3` trên RAM để tránh cold-start ~40s ở truy vấn đầu tiên.
   - `thingsboard_snapshot_service.start()` (lưu snapshot JSON vào `/knowledge_base/telemetry`).
   - `fetch_and_broadcast_live_data()` (đồng bộ telemetry ThingsBoard định kỳ 30s).
   - `monitor_pump_state_rapidly()` (giám sát trạng thái máy bơm chu kỳ 3s).
7. Khi shutdown: hủy có kiểm soát các background tasks và đóng pool kết nối DB (`close_db()`).

## 5. Quản lý Cấu hình (`backend/app/core/config.py`)

`Settings` (Pydantic `BaseSettings`) nạp cấu hình từ biến môi trường và `.env` (ưu tiên `PROJECT_ROOT/.env`, `backend/.env`, `/app/.env`), quản lý các nhóm:
- **CSDL & Cache**: `DATABASE_URL` (`postgresql+asyncpg`), `REDIS_URL`.
- **LLM**: `DEFAULT_LLM_PROVIDER` (`azure` hoặc `ollama`), `OLLAMA_HOST`, `OLLAMA_MODEL` (mặc định fallback `qwen2.5:1.5b` khi rỗng), `AZURE_OPENAI_*`.
- **RAG**: `QDRANT_URL`, `QDRANT_COLLECTION` (`smart_farm_knowledge`), `EMBEDDING_MODEL` (`BAAI/bge-m3`), `HYBRID_SEARCH_ENABLED`, `CHUNKING_STRATEGY` (`structure_aware`), `PARENT_CHILD_ENABLED`.
- **IoT & Weather**: `THINGSBOARD_URL`, `THINGSBOARD_USERNAME`, `THINGSBOARD_PASSWORD`, `THINGSBOARD_DEVICE_ID`, `THINGSBOARD_SNAPSHOT_*`.
- **Tích hợp ngoài**: `EDGE_IMPULSE_API_KEY`, `EDGE_IMPULSE_INFERENCE_URL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `NOTION_API_TOKEN`, `SMTP_*`.

