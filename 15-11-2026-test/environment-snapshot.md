# Ảnh Chụp Trạng Thái Môi Trường Thực Nghiệm (Environment Snapshot — 15/11/2026)

## 1. Thông tin Phiên bản & Mã nguồn

- **Thời điểm thu thập (UTC):** `2026-11-15T01:47:01Z` (`08:47:01+07:00` giờ địa phương)
- **Git Commit HEAD:** `dd9b737f663328eeddcfe5cc4ebc9e7bb38fb6ef`
- **Trạng thái Working Tree:** Đã loại bỏ toàn bộ nhánh `EVALUATION_MODE=1`, `BENCHMARK_SANDBOX_MODE=1`, `BENCHMARK_FIXTURE_SOIL_MOISTURE` và dữ liệu mock giả lập trên 16 tệp mã nguồn để đảm bảo kiểm thử 100% đường chạy thực tế (production code path).
- **Hệ điều hành Host:** Windows (WSL2 Linux Kernel `6.6.114.1-microsoft-standard-WSL2`, kiến trúc `x86_64`)
- **Python Runtime:** `3.12.3` (Host) / `3.11.18` (Container `smartfarm-backend`)
- **Node Runtime:** `v24.16.0` (Host)
- **Bằng chứng dữ liệu gốc:** [env_snapshot.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/env_snapshot.json)

---

## 2. Trạng thái Cụm Dịch vụ Docker (`docker-compose.yml`)

Tất cả **8/8 containers** đang hoạt động (`Up / Healthy`) trên bridge network `smartfarm`:

| Tên Container | Image | Trạng thái | Cổng ánh xạ | Vai trò trong kiến trúc |
| :--- | :--- | :--- | :--- | :--- |
| `smartfarm-postgres` | `postgres:16-alpine` | `Up (healthy)` | `5432->5432/tcp` | CSDL quan hệ chính (`PostgreSQL 16.15`) |
| `smartfarm-redis` | `redis:7-alpine` | `Up (healthy)` | `6379->6379/tcp` | Bộ nhớ đệm, Pub/Sub & hàng đợi tác vụ |
| `smartfarm-qdrant` | `qdrant/qdrant:latest` | `Up (healthy)` | `6333-6334->6333-6334/tcp` | Cơ sở dữ liệu Vector Hybrid (Dense + Sparse) |
| `smartfarm-ollama` | `ollama/ollama:latest` | `Up` | `11434->11434/tcp` | Máy chủ suy luận LLM cục bộ (`qwen2.5:1.5b`) |
| `smartfarm-backend` | `smart-farm-aiot-backend` | `Up` | `8000->8000/tcp` | Máy chủ FastAPI + Semantic Kernel Agent + MCP |
| `smartfarm-disease-inference` | `public.ecr.aws/.../inference-container` | `Up (healthy)` | `1337/tcp` (nội bộ) | Edge Impulse Runner nhận diện 4 lớp bệnh dứa |
| `smartfarm-frontend` | `smart-farm-aiot-frontend` | `Up` | `3000->3000/tcp` | Giao diện người dùng React 18 + Vite |
| `smartfarm-nginx` | `nginx:alpine` | `Up` | `80->80/tcp` | Reverse Proxy định tuyến hợp nhất UI & API |

---

## 3. Cấu hình AI, RAG & IoT Đang Kích Hoạt (Đã ẩn thông tin nhạy cảm)

| Tham số cấu hình | Giá trị thực tế tại Runtime | Ghi chú kỹ thuật |
| :--- | :--- | :--- |
| `DEFAULT_LLM_PROVIDER` | `ollama` | Hỗ trợ chuyển đổi nóng sang `azure` qua `/api/v1/llm/switch` |
| `OLLAMA_HOST` | `http://ollama:11434` | Kết nối nội bộ Docker |
| `OLLAMA_MODEL` | `qwen2.5:1.5b` | Định dạng `GGUF`, lượng tử hóa `Q4_K_M`, tham số `1.5B`, ngữ cảnh `32768` |
| `AZURE_OPENAI_MODEL` | `gpt-5` | Đã cấu hình khóa API và Endpoint (`azure_configured: true`) |
| `EMBEDDING_MODEL` | `BAAI/bge-m3` | Chạy trên `cpu`, sinh vector Dense `1024-dim` + Sparse Lexical |
| `QDRANT_COLLECTION` | `smart_farm_knowledge` | Trạng thái `green`, `1002` points đã lập chỉ mục (`Cosine` distance) |
| `CHUNKING_STRATEGY` | `structure_aware` | `child_chunk_size=256`, `parent_chunk_size=1024`, `parent_child_enabled=true` |
| `HYBRID_SEARCH_ENABLED` | `true` | `dense_weight=0.5`, `sparse_weight=0.5`, `top_k=10`, `relevance_threshold=0.25` |
| `RERANKER_ENABLED` | `false` | Tắt mặc định để tối ưu độ trễ trên CPU |
| `THINGSBOARD_URL` | `https://eu.thingsboard.cloud` | Đã cấu hình tài khoản xác thực JWT (`thingsboard_auth_configured: true`) |
| `EDGE_IMPULSE_URL` | `http://pineapple-disease-inference:1337` | Project ID `1130516` (`DoAnTotNghiep`), ảnh đầu vào `96x96 RGB`, 4 nhãn |

---

## 4. Trạng thái Cơ sở Dữ liệu PostgreSQL (`smartfarm`)

Tổng số bảng trong schema `public`: **38 bảng**. Số lượng bản ghi tại thời điểm kiểm toán:

| Bảng dữ liệu | Số bản ghi | Bảng dữ liệu | Số bản ghi |
| :--- | ---: | :--- | ---: |
| `users` | 6 | `knowledge_projects` | 3 |
| `farms` | 4 | `knowledge_documents` | 18 |
| `user_farm_assignments` | 4 | `knowledge_chunks` | 1,582 |
| `devices` | 3 | `mcp_tools` | 113 |
| `telemetry` (bảng cục bộ) | 0 | `tool_executions` | 553 |
| `weather_cache` | 103 | `chat_sessions` | 28 |
| `vietgap_c1_assessments` | 2 | `chat_messages` | 152 |
| `vietgap_c2_input_materials` | 1 | `agent_memories` | 1 |
| `vietgap_c3_production_sales` | 1 | `user_notion_connections` | 1 |
| `vietgap_c4_contaminations` | 0 | `user_google_connections` | 1 |
| `farm_batches` | 1 | `farm_logs` | 2 |

> [!IMPORTANT]
> **Phát hiện kiến trúc lưu trữ Telemetry:** Bảng `telemetry` trong PostgreSQL hiện có `0` bản ghi vì hệ thống áp dụng kiến trúc **ThingsBoard Cloud làm nguồn lưu trữ chuỗi thời gian duy nhất (Single Source of Truth)** (xem ghi chú tại [config.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/backend/app/core/config.py#L186): `# ThingsBoard is the sole telemetry transport and history source`). Dịch vụ `telemetry_service.py` truy vấn trực tiếp ThingsBoard REST API và lưu các tệp snapshot đối chiếu tại `/knowledge_base/telemetry`.

---

## 5. Trạng thái Thiết bị IoT trên ThingsBoard Cloud (`eu.thingsboard.cloud`)

Hệ thống quản lý **3 thiết bị cảm biến/trạm IoT** thuộc trang trại `Nông trại Dứa HCM` (`11497658-c7a1-43a8-a1f2-a973af70537a`):

| Tên Thiết bị (DB) | UUID Nội bộ | ThingsBoard Device ID | Trạng thái Kết nối Thực tế (`active`) | Bản ghi Telemetry Cuối cùng (UTC) | Độ trễ Dữ liệu so với hiện tại | Các trường đo hiện có trên ThingsBoard |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `DATA` | `fec0288c-...` | `acf22440-d448-11f1-bab1-0dcd09e3d48b` | `false` (Offline) | `2026-11-12T10:05:25.633Z` | ~63.7 giờ (`229,299s`) | Đủ 12 trường: `temperature` (`27.9`), `moisture` (`36.5`), `conductivity` (`194`), `pH` (`5.7`), `nitrogen` (`2`), `phosphorus` (`50`), `potassium` (`43`), `salinity` (`106`), `TDS` (`97`), `sht_temp` (`30.9`), `sht_hum` (`70.3`), `pump` (`1`) |
| `sensor` | `f240c115-...` | `ac358130-c3c4-11f1-890c-f73439e59bea` | `false` (Offline) | `2026-10-30T10:25:04.125Z` | ~15.6 ngày (`1,351,320s`) | `TDS` (`0`), kèm attributes `pump=0`, `pump_status=false` |
| `SENSOR_2` | `71720c9a-...` | `c33db4c0-cbbb-11f1-8030-1df5d66d741d` | `false` (Offline) | `2026-10-30T08:59:58.453Z` | ~15.7 ngày (`1,356,426s`) | Đủ 12 trường: `temperature` (`29.2`), `moisture` (`60.2`), `conductivity` (`1156`), `pH` (`7.5`), `nitrogen` (`57`), `phosphorus` (`83`), `potassium` (`132`), `salinity` (`946`), `TDS` (`422`), `sht_temp` (`22.3`), `sht_hum` (`62.9`), `pump` (`0`) |

> [!WARNING]
> **Giới hạn Môi trường Thực nghiệm Phần cứng (Ngày 15/11/2026):**
> Tại thời điểm kiểm toán (`2026-11-15T01:47:01Z`), cả 3 trạm phần cứng STM32F103 + SIM7670C đều đang ở trạng thái **ngắt kết nối vật lý (`active: false`)** trên ThingsBoard Cloud; gói dữ liệu thật gần nhất từ trạm `DATA` được gửi vào ngày `12/11/2026 10:05:25 UTC` (cách thời điểm test ~63.7 giờ). Do đó:
> - Các phép kiểm thử **pipeline phần mềm đọc dữ liệu lịch sử thật từ ThingsBoard Cloud, hợp nhất đa trạm, phát hiện dữ liệu cũ (`STALE`) và khóa an toàn** đều thực hiện được trực tiếp (`AUTO_TEST`).
> - Các phép đo **sai số cảm biến vật lý so với máy đo chuẩn** và **độ trễ truyền gói tin MQTT 4G trực tiếp từ mạch STM32 đang bật nguồn** bắt buộc phân loại là `HUMAN_REQUIRED` / `BLOCKED` cho đến khi người vận hành cấp nguồn lại cho mạch STM32.
