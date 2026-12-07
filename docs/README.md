# 📚 Trung Tâm Tài Liệu Kỹ Thuật & Kiến Trúc Hệ Thống — Smart Farm AIoT

### Đề tài: **NGHIÊN CỨU VÀ PHÁT TRIỂN HỆ THỐNG AIoT TÍCH HỢP AI AGENT HỖ TRỢ RA QUYẾT ĐỊNH TRONG QUẢN LÝ CANH TÁC**

Bộ tài liệu kỹ thuật này được biên soạn trực tiếp từ mã nguồn thực tế của hệ thống **Smart Farm AIoT**, bao quát toàn bộ 9 trụ cột: **Project Description**, **Key Features**, **Hardware**, **Firmware**, **Software**, **AI Platform**, **File Structure**, **Setup & Deployment** và **Author**.

---

## 🗂️ Danh Mục Tài Liệu Chuyên Sâu (`docs/`)

| Mã Tài Liệu | Tên Tài Liệu | Nội Dung Trọng Tâm | Module Mã Nguồn Tham Chiếu |
| :---: | :--- | :--- | :--- |
| **Root** | [**README.md Tổng quan Dự án**](../README.md) | Project Description, Key Features, Hardware Pinout, Firmware, Software, AI Platform, File Structure, Setup & Author | Toàn bộ repository `smart-farm-aiot` |
| **Val** | [**Báo cáo Kiểm thử Trước RAGAS**](../PRE_BENCHMARK_SYSTEM_VALIDATION.md) | Kiểm thử 4 phân quyền RBAC, Ghi log Vi khí hậu (B7), Ma trận 31 MCP Tools đơn lẻ & 8 Kịch bản đa công cụ (2–4 Tools) | `backend/tests/*`, `evaluation/*` |
| **01** | [**01. Kiến trúc Tổng thể & Hạ tầng**](01-system-architecture.md) | Sơ đồ 5 tầng, cụm 8 Docker microservices, Nginx Reverse Proxy + Ngrok, vòng đời `lifespan` FastAPI & cấu hình | `docker-compose.yml`, `docker/nginx/nginx.conf`, `backend/app/main.py`, `config.py` |
| **02** | [**02. Phần cứng, Firmware STM32 & Điều khiển An toàn**](02-iot-firmware-and-control.md) | Sơ đồ đấu nối STM32F103C8T6 + RS485 9-in-1 + SHT30 + SIM7670C 4G, đồng bộ ThingsBoard $\leftrightarrow$ PostgreSQL, Zero-Trust Interlock | `firmware/stm32/BANCHINH/Core/Src/main.c`, `telemetry_service.py`, `device_command_service.py`, `iot_safety_interlock.py` |
| **03** | [**03. Nền tảng AI Agent, 13 Skills, 3-Stage Memory & Hybrid MCP**](03-ai-agent-and-mcp.md) | `FarmAgent` (Semantic Kernel), Fast-Path Deterministic + BM25 Tool Shortlist, Bộ nhớ 3 tầng, 31 Internal + 72 External MCP Tools | `backend/app/agents/*`, `backend/app/skills/*`, `backend/app/memory/*`, `backend/app/mcp/*` |
| **04** | [**04. Hybrid RAG Đa phương thức & Document Intelligence**](04-rag-and-document-intelligence.md) | Bóc tách PDF, Table Stitching, Figure Extractor, LlamaCloud v2 Quota, Quy trình kiểm duyệt `AGRICULTURAL_EXPERT`, Qdrant Hybrid (`BGE-M3` + BM25) | `backend/app/rag/*`, `knowledge_pipeline.py`, `citation_guardrail.py` |
| **05** | [**05. Nông học FAO-56, Bệnh hại TinyML, VietGAP & Live Voice**](05-agronomy-disease-and-vietgap.md) | Động cơ `pyfao56`, Open-Meteo, Edge Impulse 4 lớp bệnh dứa, VietGAP C1–C4, QR Truy xuất & Live Voice `VieNeu-TTS` 11 giọng đọc | `services/irrigation/*`, `edge_impulse_client.py`, `vietgap_service.py`, `voice_stream.py`, `speech_provider.py` |
| **06** | [**06. Cơ sở dữ liệu, 4-Role RBAC, Frontend Web & Đánh giá**](06-database-security-and-frontend.md) | 28 ORM Models, 4 Phân quyền (`ADMIN`, `FARM_MANAGER`, `AGRICULTURAL_EXPERT`, `FARMER`), 27 API Routers, 15 trang React & Bảng Log Vi khí hậu B7 | `backend/app/models/*`, `permissions.py`, `frontend/src/*`, `evaluation/*` |
| **07** | [**07. Hướng dẫn Cài đặt & Triển khai Hệ thống Từ A–Z**](07-installation-guide.md) | Cài đặt Docker Compose, Local Dev, Alembic, Seed 4 Roles, Ollama, CIT Voice Studio, STM32, OAuth & Ngrok HTTPS Tunnel | `.env.example`, `docker-compose.yml`, `scripts/seed_users.py` |
| **08** | [**08. Cơ sở Toán học & Mô hình Tính FAO-56 (Dứa MD2)**](08-fao56-calculation.md) | Hệ số sinh lý CAM Dứa MD2, Penman-Monteith Eq. 6, `pyfao56`, cây quyết định tưới, quy đổi thể tích & ví dụ minh họa | `crop_parameters.py`, `fao56_service.py`, `decision_service.py` |

---

## 👨‍💻 Tác Giả (Author)
- **Sinh viên thực hiện**: **Nguyễn Ánh** (`ashine92` — `nguyenatm0902@gmail.com`)
- **Đề tài**: *Nghiên cứu và Phát triển Hệ thống AIoT Tích hợp AI Agent Hỗ trợ Ra quyết định trong Quản lý Canh tác* (2026)
