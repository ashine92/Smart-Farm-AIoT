# Báo Cáo Tóm Tắt Thực Thi Chiến Dịch Kiểm Thử (`15/11/2026` Execution Summary)

> **Thời gian thực thi:** `2026-11-15T01:47:01Z` đến `2026-11-15T02:02:45Z` (`08:47:01` đến `09:02:45` giờ Việt Nam `UTC+7`)
> **Git Commit:** `dd9b737f663328eeddcfe5cc4ebc9e7bb38fb6ef`
> **Tổng số Test Cases chính:** `16` (`TC-4.2-01` $\rightarrow$ `TC-4.5-04`), bao gồm hơn `120` phép đo và kịch bản con.

---

## 1. Thống kê Trạng thái Thực thi theo Phân loại

| Phân loại / Trạng thái | Số lượng Test Case chính | Danh sách Mã Test Case | Tỷ lệ / Ghi chú |
| :--- | :---: | :--- | :--- |
| **`AUTO_TEST` — Đạt hoàn toàn (`PASS`)** | **10 / 16** | `TC-4.2-03`, `TC-4.3-01`, `TC-4.3-03`, `TC-4.4-01`, `TC-4.4-02`, `TC-4.4-05`, `TC-4.5-01`, `TC-4.5-02`, `TC-4.5-03`, `TC-4.5-04` | Đã kiểm chứng trực tiếp trên hệ thống runtime với đầy đủ log, JSON response và phân phối thống kê. |
| **`AUTO_TEST` — Phát hiện lỗi thực tế (`FAIL` / `PASS một phần`)** | **2 / 16** | `TC-4.3-02` (`knowledge.search` bị chặn bởi trạng thái `DRAFT`), `TC-4.4-03` (`10/12` MCP tools `PASS`, phát hiện lỗi tham số `hours` ở `pump.get_history`) | Tuân thủ Quy tắc #6: giữ nguyên hiện trạng để ghi nhận trung thực lỗi kiểm toán. |
| **`HYBRID` — Đạt phần tự động (`PASS` Backend / Chờ con người xác nhận vật lý/UI)** | **2 / 16** | `TC-4.2-04` (Lưu trữ & API Dashboard `PASS`, chờ chụp màn hình UI), `TC-4.4-04` (Cổng chờ xác nhận HITL `PASS`, chờ thử nghiệm đóng rơ-le vật lý an toàn) | Phần mềm Backend đã được kiểm chứng 100%; phần thao tác trình duyệt/vật lý được hướng dẫn tại `human-required.md`. |
| **`BLOCKED` / `HUMAN_REQUIRED` — Chờ thiết bị phần cứng Online** | **2 / 16** | `TC-4.2-01` (Sai số cảm biến đối chiếu bút đo chuẩn), `TC-4.2-02` (Tỷ lệ mất gói MQTT từ ESP32 $\rightarrow$ ThingsBoard Cloud) | Cả 3 thiết bị trên ThingsBoard Cloud đang `active: false` tại thời điểm `15/11/2026`. |

---

## 2. Danh mục Kịch bản Tự động Đã Chạy (`15-11-2026-test/scripts/`)

1. **[collect_env_snapshot.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/collect_env_snapshot.py)**
   - **Đầu ra gốc:** [env_snapshot.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/env_snapshot.json)
   - **Nội dung:** Thu thập thông tin hệ điều hành, CPU/RAM, phiên bản Python/thư viện, thống kê các bảng PostgreSQL, cấu hình collection Qdrant (`smart_farm_knowledge` - `1,002` points), danh sách model Ollama và trạng thái trực tiếp của 3 thiết bị trên ThingsBoard Cloud (đã ẩn mã khóa `access_token`).
2. **[run_fresh_evaluation_suite.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/run_fresh_evaluation_suite.py)**
   - **Đầu ra gốc:** [master_eval_results.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/master_eval_results.json)
   - **Nội dung:** Thực thi kiểm thử toàn diện `get_hardware_history` ($N=5$), kiểm toán lưu trữ cảm biến, chạy benchmark 15 câu hỏi Hybrid RAG (`Hit Rate@1 = 100%`), đánh giá `IntentRouter` (16 câu), kiểm thử `FAO56IrrigationService`, kiểm thử `IoTSafetyInterlock` (10 kịch bản) + vòng đời token `action_confirmation` (5 kịch bản), đo độ trễ 8 REST API ($N=5$) và kiểm thử RBAC trên API máy bơm.
3. **[run_vision_and_doc_eval.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/run_vision_and_doc_eval.py)**
   - **Đầu ra gốc:** [vision_and_doc_eval.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/vision_and_doc_eval.json)
   - **Nội dung:** Kiểm thử dịch vụ nhận diện bệnh lá dứa (`pineapple-disease-inference:1337`) trên 5 ảnh thực tế và kiểm đếm toàn bộ số lượng bảng biểu (`340` bảng) cùng hình ảnh (`163` hình) đã bóc tách trong 12 bộ tài liệu kỹ thuật.
4. **[run_followup_eval.py](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/run_followup_eval.py)**
   - **Đầu ra gốc:** [followup_eval.json](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/followup_eval.json)
   - **Nội dung:** Kiểm thử thực thi 7 công cụ MCP chuẩn (`farm.get`, `farm.list`, `database.get_devices`, `database.query_sensors`, `pump.get_history`, `weather.get_forecast`, `qr.generate`), chạy 5 kịch bản điều kiện biên FAO-56 đầy đủ (`IrrigationRecommendation.to_dict()`) và đo 5 luồng hội thoại SSE trực tiếp qua `POST /api/v1/chat/stream`.
