# Danh Mục Chỉ Mục Bằng Chứng Thực Nghiệm Chương 4 (`15/11/2026` Evidence Index)

> **Chiến dịch thực nghiệm:** `15-11-2026`
> **Git Commit:** `dd9b737f663328eeddcfe5cc4ebc9e7bb38fb6ef`
> Mọi số liệu, bảng biểu và nhận định trong bộ tài liệu Chương 4 (`15-11-2026-docs/`) đều được truy vết trực tiếp tới các tệp kết quả thô (`raw-results/`), tệp bằng chứng cấu trúc (`evidence/`), định nghĩa ca kiểm thử (`test-cases/`) và mã nguồn kịch bản tái lập (`scripts/`) dưới đây.

---

## 1. Dữ liệu Kết quả Gốc Chưa Qua Chỉnh Sửa (`15-11-2026-test/raw-results/`)

| STT | Tệp kết quả gốc (`raw-results/`) | Thời điểm sinh (`UTC`) | Nội dung bằng chứng lưu trữ | Phục vụ Mục Chương 4 |
| :---: | :--- | :---: | :--- | :---: |
| 1 | **[env_snapshot.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/env_snapshot.json)** | `2026-11-15T01:47:01Z` | Cấu hình phần cứng/OS, phiên bản thư viện Python, số dòng các bảng PostgreSQL, cấu hình vector Qdrant (`1,002` points), danh sách model Ollama và trạng thái thực tế của 3 thiết bị trên ThingsBoard Cloud (`DATA`, `sensor`, `SENSOR_2` kèm gói telemetry thực cuối cùng `1773309925633`). | `4.1.2`, `4.2.1`, `4.2.2`, `4.2.3`, `4.3.0` |
| 2 | **[master_eval_results.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/master_eval_results.json)** | `2026-11-15T01:54:42Z` $\rightarrow$ `01:59:16Z` | Kết quả chạy `get_hardware_history` ($N=5$), kiểm toán lưu trữ cảm biến (`2,084` files), kết quả 15 câu hỏi Hybrid RAG (`Hit@1=100%`), `IntentRouter` (16 câu), `FAO56IrrigationService`, `IoTSafetyInterlock` (10 kịch bản) + Token HITL (5 kịch bản), độ trễ 8 REST API ($N=5$) và kiểm thử RBAC máy bơm. | `4.2.2`, `4.2.3`, `4.3.1`, `4.3.2`, `4.3.3`, `4.4.1` $\rightarrow$ `4.4.5`, `4.5.2`, `4.5.3` |
| 3 | **[vision_and_doc_eval.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/vision_and_doc_eval.json)** | `2026-11-15T02:00:50Z` | Kết quả nhận diện bệnh lá dứa trên 5 ảnh thực tế qua `pineapple-disease-inference:1337` (4 lớp bệnh + cờ `is_uncertain`) và thống kê `340` bảng biểu + `163` hình ảnh trích xuất từ 12 bộ tài liệu kỹ thuật. | `4.3.0`, `4.5.3` |
| 4 | **[followup_eval.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/followup_eval.json)** | `2026-11-15T02:02:23Z` | Dấu vết thực thi 7 công cụ MCP chuẩn (`farm.get`, `farm.list`, `database.get_devices`, `database.query_sensors`, `pump.get_history`, `weather.get_forecast`, `qr.generate`), kết quả đầy đủ 5 kịch bản điều kiện biên FAO-56 và 5 luồng hội thoại SSE qua `POST /api/v1/chat/stream`. | `4.4.1`, `4.4.2`, `4.4.3`, `4.4.4`, `4.5.1` |

---

## 2. Tệp Bằng Chứng Theo Từng Phân Hệ (`15-11-2026-test/evidence/`)

| STT | Tệp bằng chứng (`evidence/`) | Nội dung đóng gói | Liên kết Mục Chương 4 |
| :---: | :--- | :--- | :---: |
| 1 | **[iot_telemetry_and_storage_evidence.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/evidence/iot_telemetry_and_storage_evidence.json)** | Bằng chứng trạng thái 3 thiết bị ThingsBoard, thống kê 5 lần gọi `get_hardware_history`, phân tích `pump_analytics` (`STALE`, `runtime_ratio=9.1%`) và kiểm toán lưu trữ cảm biến. | [4.2-iot-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.2-iot-evaluation.md) |
| 2 | **[rag_retrieval_traces_15q.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/evidence/rag_retrieval_traces_15q.json)** | Kiểm kê kho tri thức (`18` docs, `1,582` chunks, `1,002` vectors, `340` tables, `163` figures) và toàn bộ trace truy xuất `Top-5` của 15 câu hỏi benchmark RAG. | [4.3-rag-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.3-rag-evaluation.md) |
| 3 | **[agent_mcp_safety_and_fao56_evidence.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/evidence/agent_mcp_safety_and_fao56_evidence.json)** | Bằng chứng phân loại 16 câu `IntentRouter`, 6 phép thử FAO-56, 12 phép gọi công cụ MCP, 10 kịch bản `IoTSafetyInterlock` và 5 kịch bản bảo mật Token HITL. | [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) |
| 4 | **[api_chat_sse_and_vision_evidence.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/evidence/api_chat_sse_and_vision_evidence.json)** | Bằng chứng 5 luồng hội thoại SSE (`POST /api/v1/chat/stream`), 40 lượt đo độ trễ REST API, kiểm thử RBAC máy bơm và 5 phép thử nhận diện bệnh lá dứa. | [4.5-integration-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.5-integration-evaluation.md) |

---

## 3. Định Nghĩa Ca Kiểm Thử Chuẩn 16 Trường YAML (`15-11-2026-test/test-cases/`)

- **[TC-4.2-iot-cases.yaml](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/test-cases/TC-4.2-iot-cases.yaml):** `TC-4.2-01` $\rightarrow$ `TC-4.2-04` (Hệ thống thu thập và giám sát IoT).
- **[TC-4.3-rag-cases.yaml](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/test-cases/TC-4.3-rag-cases.yaml):** `TC-4.3-01` $\rightarrow$ `TC-4.3-03` (Knowledge Base và Hybrid RAG).
- **[TC-4.4-agent-cases.yaml](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/test-cases/TC-4.4-agent-cases.yaml):** `TC-4.4-01` $\rightarrow$ `TC-4.4-05` (AI Agent, FAO-56, MCP Tools và An toàn IoT).
- **[TC-4.5-integration-cases.yaml](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/test-cases/TC-4.5-integration-cases.yaml):** `TC-4.5-01` $\rightarrow$ `TC-4.5-04` (Chatbot SSE, REST API, Vision AI và RBAC).

---

## 4. Kịch Bản Python Phục Vụ Tái Lập Thực Nghiệm (`15-11-2026-test/scripts/`)

- **[collect_env_snapshot.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/collect_env_snapshot.py)**
- **[run_fresh_evaluation_suite.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/run_fresh_evaluation_suite.py)**
- **[run_vision_and_doc_eval.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/run_vision_and_doc_eval.py)**
- **[run_followup_eval.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/run_followup_eval.py)**
