# Tài Liệu Kiến Trúc Hệ Thống — Smart Farm AIoT

Bộ tài liệu kiến trúc được biên soạn trực tiếp từ mã nguồn hiện tại của hệ thống **Smart Farm AIoT** (Canh tác Dứa MD2 thông minh).

## Danh mục tài liệu

| Tài liệu | Nội dung chính | Các module mã nguồn tham chiếu chính |
|---|---|---|
| [01. Kiến trúc Tổng thể & Hạ tầng](01-system-architecture.md) | Sơ đồ 5 tầng, cụm 8 Docker services, Nginx reverse proxy, FastAPI `lifespan` & cấu hình | `docker-compose.yml`, `docker/nginx/nginx.conf`, `backend/app/main.py`, `backend/app/core/config.py` |
| [02. IoT, Firmware STM32 & Điều khiển An toàn](02-iot-firmware-and-control.md) | Firmware STM32F103 + SIM7670C, đồng bộ ThingsBoard, phân tích bơm, Zero-Trust Safety Interlock | `firmware/stm32/BANCHINH/Core/Src/main.c`, `telemetry_service.py`, `sensor_workers.py`, `device_command_service.py`, `iot_safety_interlock.py`, `action_confirmation.py` |
| [03. AI Agent, Skills, Memory & Hybrid MCP](03-ai-agent-and-mcp.md) | `FarmAgent` (Semantic Kernel), `IntentRouter`, `CapabilityRegistry`, 13 Skills, Memory, MCP Server & OAuth | `backend/app/agents/*`, `backend/app/skills/*`, `backend/app/memory/*`, `backend/app/mcp/*` |
| [04. RAG Đa phương thức & Document Intelligence](04-rag-and-document-intelligence.md) | Bóc tách PDF/bảng/hình, hàng đợi duyệt chuyên gia, Qdrant Hybrid (`BGE-M3` + Sparse), guardrails | `backend/app/rag/*`, `knowledge_pipeline.py`, `citation_guardrail.py` |
| [05. Nông học FAO-56, Bệnh hại & VietGAP](05-agronomy-disease-and-vietgap.md) | Động cơ `pyfao56`, Open-Meteo cache, Edge Impulse 4 lớp bệnh dứa, VietGAP C.1–C.4, QR & Speech | `services/irrigation/*`, `services/weather/*`, `edge_impulse_client.py`, `vietgap_service.py`, `report_service.py`, `speech_provider.py` |
| [06. CSDL, Bảo mật RBAC, Frontend & Đánh giá](06-database-security-and-frontend.md) | Mô hình PostgreSQL & Alembic, RBAC 5 vai trò, 27 API routers, React SPA routes & Evaluation v2.0 | `backend/app/models/*`, `permissions.py`, `api/v1/router.py`, `frontend/src/*`, `evaluation/*` |
| [07. Hướng dẫn Cài đặt Hệ thống Từ A–Z](07-installation-guide.md) | Yêu cầu hệ thống, `.env`, Docker Compose, Local Dev, Migration/Seed, Ollama, ThingsBoard/STM32, OAuth & xử lý sự cố | `.env.example`, `docker-compose.yml`, `alembic/*`, `scripts/seed_users.py`, `frontend/vite.config.js` |
| [08. Cách tính FAO-56 (Dứa MD2)](08-fao56-calculation.md) | Tham số Dứa MD2 & đất, ước tính bức xạ/ẩm độ, Penman-Monteith Eq. 6, `pyfao56`, cây quyết định tưới & quy đổi liều lượng | `crop_parameters.py`, `fao56_service.py`, `decision_service.py`, `irrigation_tool.py`, `api/v1/irrigation.py` |

