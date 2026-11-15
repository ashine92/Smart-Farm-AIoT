# Báo Cáo Kiểm Toán Độc Lập Toàn Diện Hệ Thống Smart Farm AIoT – Chương 4 (`15/11/2026` Final Audit Report)

> **Vai trò thực hiện:** Senior QA Engineer, AI Evaluation Engineer & IoT System Auditor
> **Ngày thực hiện chiến dịch:** `15/11/2026` (`2026-11-15T01:47:01Z` $\rightarrow$ `02:02:45Z`)
> **Git Commit kiểm toán:** `dd9b737f663328eeddcfe5cc4ebc9e7bb38fb6ef`
> **Trạng thái hệ thống khi kiểm thử:** 8/8 Docker Containers Healthy (`smartfarm-backend`, `smartfarm-postgres`, `smartfarm-redis`, `smartfarm-qdrant`, `smartfarm-ollama`, `smartfarm-disease-inference`, `smartfarm-frontend`, `smartfarm-nginx`).

---

## 1. Xác Nhận Tuân Thủ 10 Nguyên Tắc Bắt Buộc Của Chiến Dịch

| Nguyên tắc | Trạng thái tuân thủ | Minh chứng thực hiện trong chiến dịch `15/11/2026` |
| :--- | :---: | :--- |
| **1. Không hallucination** | **TUÂN THỦ 100%** | Toàn bộ con số trong báo cáo đều trích xuất trực tiếp từ 4 tệp JSON gốc trong [15-11-2026-test/raw-results/](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/raw-results/). |
| **2. Không tái sử dụng kết quả cũ** | **TUÂN THỦ 100%** | Không lấy bất kỳ số liệu nào từ các thư mục benchmark cũ; toàn bộ 4 kịch bản kiểm thử đều được viết mới và chạy trực tiếp vào ngày `15/11/2026`. |
| **3. Test thực tế trên Runtime** | **TUÂN THỦ 100%** | Thực thi trực tiếp trên PostgreSQL 16, Qdrant (`1,002` vectors), ThingsBoard Cloud (`eu.thingsboard.cloud`), Open-Meteo API, FastAPI SSE và `pineapple-disease-inference:1337`. |
| **4. Bằng chứng bắt buộc** | **TUÂN THỦ 100%** | Mỗi một trong 16 Test Cases đều có định nghĩa YAML 16 trường chuẩn và liên kết trực tiếp tới file JSON raw/evidence trong [evidence-index.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/evidence-index.md). |
| **5. Không tự tạo dữ liệu cảm biến giả** | **TUÂN THỦ 100%** | Khi 3 thiết bị ThingsBoard đang `active: false`, báo cáo ghi nhận trung thực thiết bị Offline và chỉ phân tích gói dữ liệu thực lịch sử gần nhất (`1773309925633`). Các kịch bản biên FAO-56/Safety Interlock được ghi rõ là đầu vào kịch bản kiểm thử logic phần mềm. |
| **6. Không tự ý sửa hệ thống để làm đẹp kết quả** | **TUÂN THỦ 100%** | Khi phát hiện 18 tài liệu trong bảng `knowledge_documents` có trạng thái `DRAFT` làm chặn `knowledge.search` và lỗi tham số `hours` ở `pump.get_history`, nhóm kiểm toán giữ nguyên hiện trạng mã nguồn/DB và báo cáo trung thực. |
| **7. Không đánh đồng thiếu bằng chứng với `PASS`** | **TUÂN THỦ 100%** | Các mục cần thiết bị phần cứng đang bật nguồn (`4.2.1`, `4.2.2` Chặng 1) được gắn nhãn rõ ràng là `BLOCKED` / `CHƯA CÓ KẾT QUẢ THỰC NGHIỆM`. |
| **8. Phân biệt rõ câu trả lời LLM với thực thi công cụ** | **TUÂN THỦ 100%** | Kiểm tra trực tiếp khối `[AGENT_TRACE]`, `[ACTION_REQUIRED]` và bảng nhật ký `tool_executions` trong PostgreSQL. |
| **9. An toàn thiết bị vật lý tuyệt đối** | **TUÂN THỦ 100%** | Không phát bất kỳ lệnh RPC bật máy bơm vật lý nào; mọi mã `action_id` sinh ra để kiểm thử cổng HITL đều được hủy ngay lập tức bằng `decline_action_confirmation()`. |
| **10. Khả năng tái lập hoàn toàn** | **TUÂN THỦ 100%** | Lưu đầy đủ 4 script Python tại [15-11-2026-test/scripts/](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-test/scripts/) kèm hướng dẫn chạy lại từng lệnh. |

---

## 2. Đánh Giá Mức Độ Sẵn Sàng Của Từng Mục Trong Chương 4 Để Đưa Vào Đồ Án Tốt Nghiệp

| Mục Chương 4 | Tiêu đề mục | Mức độ sẵn sàng | Tài liệu tương ứng trong `15-11-2026-docs/` | Ghi chú cho Sinh viên khi đưa vào khóa luận |
| :---: | :--- | :---: | :--- | :--- |
| **`4.1`** | **Mô hình và phương pháp thực nghiệm** (`4.1.1`, `4.1.2`, `4.1.3`) | **SẴN SÀNG 100%** | [4.1-methodology.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.1-methodology.md) | Đã có đầy đủ bảng cấu hình phần cứng/container, thống kê dữ liệu thực tế và ma trận tiêu chí đánh giá. |
| **`4.2.1`** | **Độ chính xác dữ liệu cảm biến** | **CẦN ĐO BỔ SUNG VẬT LÝ (`HR-01`)** | [4.2-iot-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.2-iot-evaluation.md) | Đã có bảng phân tích tính hợp lệ của gói dữ liệu thực 12 thông số (`1773309925633`). Cần cấp nguồn ESP32 + đo đối chiếu bút đo chuẩn theo `HR-01` để điền bảng MAE/RMSE. |
| **`4.2.2`** | **Độ ổn định và độ trễ truyền dữ liệu** | **SẴN SÀNG 80% (Chặng Cloud-Backend 100%)** | [4.2-iot-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.2-iot-evaluation.md) | Đã có bảng đo Chặng 2 (ThingsBoard Cloud $\rightarrow$ Backend/API, $N=5$, Median `1,744 ms` & `1,975 ms`, phát hiện `STALE`). Cần bật ESP32 30 phút (`HR-02`) nếu muốn bổ sung tỷ lệ mất gói MQTT trực tiếp. |
| **`4.2.3`** | **Chức năng lưu trữ và Dashboard** | **SẴN SÀNG 90% (Cần thêm ảnh chụp UI `HR-05`)** | [4.2-iot-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.2-iot-evaluation.md) | Đã kiểm toán đầy đủ PostgreSQL (`3` devices, `6` farms), `2,084` JSON snapshots và tốc độ API Dashboard. Chỉ cần chụp thêm 3–4 ảnh màn hình giao diện web. |
| **`4.3.1`** | **Khả năng truy xuất tri thức RAG** | **SẴN SÀNG 100%** | [4.3-rag-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.3-rag-evaluation.md) | Kết quả thực nghiệm rất mạnh: `340` bảng, `163` hình, `1,002` vectors Qdrant; **`Hit Rate@1 = 100% (14/14)`**, **`MRR@5 = 1.0000`**, phân tách câu ngoài miền gấp `108` lần. |
| **`4.3.2`** | **Độ chính xác và mức độ phù hợp câu trả lời** | **SẴN SÀNG 100% (Kèm phát hiện kiểm toán)** | [4.3-rag-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.3-rag-evaluation.md) | Chứng minh ngữ cảnh Top-1 bảo toàn 100% định lượng kỹ thuật, đồng thời phân tích sâu quy trình kiểm duyệt `DRAFT` $\rightarrow$ `PUBLISHED` của `knowledge.search`. |
| **`4.3.3`** | **Thời gian phản hồi RAG** | **SẴN SÀNG 100%** | [4.3-rag-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.3-rag-evaluation.md) | Đã tách bạch Cold Start (`136.98s`) và Warm CPU Reranking (Median `6.25s`, Min `3.28s`). |
| **`4.4.1`** | **Khả năng truy vấn và phân tích dữ liệu** | **SẴN SÀNG 100%** | [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) | `IntentRouter` đạt `93.75%` (15/16) với độ trễ `0.39 ms`; truy xuất thực tế từ PostgreSQL, ThingsBoard Cloud và Open-Meteo. |
| **`4.4.2`** | **Chất lượng cảnh báo và khuyến nghị FAO-56** | **SẴN SÀNG 100%** | [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) | Đầy đủ bảng tính $ET_0, ET_c, TAW, RAW, D_r, K_s$ (`pyfao56-1.4.3`) và bảng 5 kịch bản biên (phát hiện `SENSOR_CONFLICT` và `rain_postpone`). |
| **`4.4.3`** | **Khả năng lựa chọn và sử dụng công cụ MCP** | **SẴN SÀNG 100%** | [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) | Kiểm chứng `38` internal tools, nhật ký `tool_executions` và 12 phép thử thực tế (`10/12 PASS`, chỉ rõ nguyên nhân 2 lỗi). |
| **`4.4.4`** | **Khả năng hỗ trợ điều khiển thiết bị IoT** | **SẴN SÀNG 95% (Phần mềm 100%)** | [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) | Đã chứng minh luồng tạo mã xác nhận `PENDING_CONFIRMATION` trên cả Chatbot SSE và REST API. |
| **`4.4.5`** | **Cơ chế kiểm soát an toàn (`IoTSafetyInterlock`)** | **SẴN SÀNG 100%** | [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) | Đạt tuyệt đối **10/10 kịch bản khóa vật lý** và **5/5 kịch bản chống tấn công Token HITL**. |
| **`4.5.1` $\rightarrow$ `4.5.3`** | **Chatbot SSE, Hiệu năng REST API, Vision AI & RBAC** | **SẴN SÀNG 100%** | [4.5-integration-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.5-integration-evaluation.md) | Đầy đủ bảng đo 5 luồng SSE, 8 REST API ($N=5$), 5 phép thử nhận diện bệnh lá dứa (`1,028 ms`, cờ `is_uncertain`) và kiểm thử RBAC `401`/`403`/`200`. |
| **`4.6.1` $\rightarrow$ `4.6.3`** | **Tổng hợp, Thảo luận và Hạn chế** | **SẴN SÀNG 100%** | [4.6-results-discussion.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.6-results-discussion.md) | Tổng hợp toàn diện, đối chiếu 4 mục tiêu nghiên cứu và phân tích sâu 4 phát hiện kiểm toán kèm giải pháp khắc phục. |
