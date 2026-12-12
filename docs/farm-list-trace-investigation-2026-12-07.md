# Điều tra trace farm.list — 07/12/2026

Query: “Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.”

## 1. Đã truy được đúng request trong bằng chứng UI

Correlation ID: `b688290a-f57d-408a-8a21-77d0a2f5fd60`.
Trace lưu trong PostgreSQL có đúng chín sự kiện và các thời gian khớp mô tả UI.
`backend/reports/farm_trace_history_redacted.json` lưu bản xuất chỉ gồm định danh/phase/timing.

| Dòng UI cũ | Event của request trên | Phase thật | Thời gian đo |
|---|---|---|---:|
| step_1 | ev:1 | retrieval | 3.092,313 ms |
| step_2 | ev:2 | model | 40.967,690 ms |
| farm.list có 41,08 giây | ev:3 | decision, bao gồm thời gian model | 41.075,285 ms |
| farm.list 0 ms | ev:4 | context | Không có phép đo duration |
| farm.list 0 ms | ev:5 | validation | Không có phép đo duration |
| farm.list 232 ms | ev:6 | execution | 231,546 ms |
| farm.list 0 ms | ev:7 | evidence | Không có phép đo duration |
| step_8 | ev:8 | quyết định kết thúc xác định bằng renderer | Không có phép đo duration; không gọi Qwen |
| step_9 | ev:9 | response | Không có phép đo duration |

Mỗi `ev:N` ở bảng là hậu tố của `<correlation ID>:ev:N`.
Tổng cộng chồng `3.092,313 + 40.967,690 + 41.075,285 + 231,546 = 85.366,834 ms` giải thích chính xác **85,37 giây** UI cũ.
`decision` bao gồm model, nên không thể cộng hai duration này như hai công đoạn độc lập.
Ba số 0 là giá trị mặc định của renderer khi thiếu duration, không chứng minh ba thao tác có độ trễ bằng không.

UI cũ lấy mọi phần tử trace làm một execution; lấy `tool` làm tên dòng, hoặc tạo `step_N` nếu không có tên. Vì thế năm phase khác nhau cùng mang `tool=farm.list` thành năm dòng công cụ.

Log registry của đúng correlation ID có **một** execution thành công:

- `execution_id=b7a0886f-98c7-4560-aeb0-4bf920bcfe06`;
- `tool_call_id=tc_b688290a_1`;
- arguments `{limit:10, offset:0}`;
- duration tại registry **199,786 ms**, khác timer bao ngoài vòng điều phối **231,546 ms**.

Bản ghi metrics cũ lưu **1 Qwen, 1 tool**, thời gian vòng điều phối **44,434 giây**. Không còn nhật ký SQL có correlation ở handler của request cũ, nên không khẳng định số SQL/handler thực tế của request cũ từ số dòng UI. Cũng không có đồng hồ HTTP client cũ để kết luận thời gian HTTP toàn luồng bằng 44,434 giây.

## 2. Sửa backend và frontend

- `qwen_loop.py`: đếm model call thực tế riêng với số vòng quyết định; `model_call_id`, `event_id`, correlation ID và `tool_call_id` liên kết các pha. Tách duration model khỏi phần chuẩn bị/parse quyết định; giữ `total_decision_ms` để đối chiếu phép đo bao gồm model. Execution dùng timer riêng.
- Phát hiện thêm khi kiểm chứng: offset tool tính từ lúc `run()` bắt đầu, còn trace tính từ lúc tạo `QwenTurn`. Lượt đo đầu có tool-start đứng trước model-end khoảng 440 ms vì hai gốc khác nhau. Đã thống nhất tất cả offset theo `turn_started_ns`; test cố ý mô phỏng chậm khởi chạy hai giây tái hiện và bắt lỗi này.
- `core/turn_trace.py`, `tool_registry.py`: span registry, entry/exit handler và từng SQL thật qua hook SQLAlchemy. Chỉ đếm SQL trong context handler; loại SQL catalog, audit, chuẩn bị context và worker khác. Không ghi SQL parameters hoặc nội dung bản ghi.
- `api/v1/chat.py`, `citations/manager.py`: SSE có ID duy nhất, request ID, phase và liên kết source-event; truyền trace live rồi snapshot cuối. `[DONE]` và lỗi cũng có định danh/log riêng.
- `chatTrace.js`, `Chat.jsx`: upsert live event và reconcile snapshot theo request/tool-call ID. Lượt mới có state riêng; event/snapshot của lượt khác bị chặn. Hai execution có ID khác nhau vẫn là hai dòng, dù cùng tên tool/arguments.
- `ExecutionContextPanel.jsx`, `LatencyWaterfallChart.jsx`: execution nghiệp vụ tách khỏi nhật ký phase; không tạo `step_N`, không biến duration thiếu thành 0. Thời gian HTTP đo tại client bằng `performance.now()` tách riêng thời gian vòng điều phối và thời gian tool; không lấy tổng các phase chồng nhau làm tổng lượt.
- Sau Qwen chọn `farm.list`, nếu bằng chứng thành công đủ mục tiêu liệt kê một phần, kết thúc qua renderer trang trại xác định. Không gọi Qwen lần nữa để viết lại danh sách. Mục tiêu “tối đa 10” có thể hoàn tất khi đủ 10 mà không tuyên bố đã hết mọi trang dữ liệu; giữ metadata phân trang thực.
- Canonical-call cache và kiểm tra lời gọi trùng chặn trước `registry.execute`. Thử lại chỉ theo policy lỗi tạm thời hiện có. Không đổi router sang regex chọn tool và không hạ mọi yêu cầu xuống một execution; test chuỗi nhiều tool vẫn đạt.

Workspace có sẵn một phần thay đổi trace/UI/chống lặp khi mở điều tra. Đã giữ chúng, bổ sung kiểm chứng và sửa các khoảng trống trên. RBAC, context farm/device, policy/approval/interlock và giới hạn timeout/tool/decision hiện có được giữ nguyên. Không thêm dependency, không gửi lệnh điều khiển thiết bị.

## 3. Ba lượt chat thật trên bản cuối

HTTP xác thực qua Nginx, PostgreSQL thật, registry/handler thật, Qwen2.5:1.5b thật; không thay handler/model bằng mock. Dùng đúng tài khoản sở hữu query gần nhất trong DB, role ADMIN. Mỗi lượt một session chẩn đoán mới; đã xóa đúng ba session do script tạo. Mỗi câu trả lời có bốn trang trại từ renderer.

| Lượt / correlation ID | HTTP (s) | Retrieval (ms) | Qwen duy nhất (ms) | TTFT Qwen (ms) | Registry / handler (ms) | SQL handler | SSE | Dòng execution React |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 — f5cfe96c-4790-47f9-be3f-634fd17664b3 | 24,380 | 2.423,533 | 16.654,337 | 11.356,265 | 166,920 / 39,688 | 3 | 30 | 1 |
| 2 — c570c1e5-f321-46ae-8f5b-3f18a49cbda2 | 11,999 | 3.089,933 | 8.017,255 | 943,992 | 111,457 / 18,184 | 3 | 30 | 1 |
| 3 — eec7a027-74b0-40da-aeb9-0f78c0458582 | 7,923 | 3.114,997 | 4.194,343 | 1.066,015 | 100,844 / 20,168 | 3 | 30 | 1 |

**Mỗi lượt: Qwen request = 1; registry.execute = 1; handler farm.list = 1.** Các bộ đếm lấy tại từng ranh giới thực thi độc lập, không suy ra từ UI.
Đếm riêng log backend cũng ra 30 SSE và một log registry kết thúc cho mỗi correlation ID, khớp số sự kiện client nhận. Các bộ đếm đối chiếu này được bổ sung vào JSON báo cáo.
Timer bao ngoài execution lần lượt **196,309 / 155,021 / 131,180 ms**.
Vòng điều phối lần lượt **19.348,502 / 11.303,822 / 7.447,628 ms**. HTTP còn gồm xác thực, dựng context, SSE, lưu lịch sử và vận chuyển; không cộng các span lồng nhau để tạo tổng HTTP.

Trace mỗi lượt có 17 phase-event có tên, gồm các span SQL/registry/handler mới; đây không phải 17 lần chạy tool. Tổng 30 SSE gồm metadata/progress, trace live, tool updates, nội dung, citation, snapshot và sentinel kết thúc.

## 4. Liên kết execution với các event frontend

Với từng request ở bảng trên, `<req>` là correlation ID và `<tc>` lần lượt là `tc_f5cfe96c_1`, `tc_c570c1e5_1`, `tc_eec7a027_1`:

| SSE | Source event | Nội dung | Dòng được cập nhật |
|---|---|---|---|
| `<req>:sse:11` | `<req>:ev:7` | tool running | `<tc>` |
| `<req>:sse:19` | `<req>:ev:15` | execution returned, duration riêng | cùng `<tc>` |
| `<req>:sse:23` | `<req>:ev:17` | tool success + evidence | cùng `<tc>` |
| `<req>:sse:29` | snapshot, gồm ev:15 | reconcile trace cuối | vẫn cùng `<tc>` |

Timeline đầy đủ trong JSON đi từ retrieval → model_request/model_response → decision/context/validation → registry-start → handler-start → ba SQL → handler-complete → registry-complete → execution/result → evidence → renderer completion → response; từng event có request/phase/event ID, và tool-call ID khi thuộc execution.

Đã replay **hai lần mỗi event/snapshot thật** qua reducer sản phẩm rồi render chính component React bằng SSR. Cả ba lượt luôn có tối đa một dòng execution trong suốt stream/replay, không có `step_N`. Ba file HTML là đầu ra component thật từ trace đã che dữ liệu. Đây là kiểm chứng React SSR/reducer, **chưa phải đo browser paint hoặc thao tác trực tiếp trên tab người dùng**.

## 5. Kiểm thử và artifact

- 149 kiểm thử backend: qwen trace/loop/selection, operational flows, shared router — đạt.
- Sau sửa gốc timer, chạy lại 10 test trace/timer thuộc bộ trên — đạt.
- 4 test SSE chung cho Azure/legacy ở cả thành công/lỗi — đạt. Đây là test giao thức với agent giả lập, không phải gọi Azure thật.
- 8 test frontend reducer/React render, bao gồm fixture đúng chín event của sự cố — đạt.
- `npm run build` frontend bản cuối — đạt. Vite còn cảnh báo deprecation của plugin React và chunk trên 500 kB; không có lỗi build.

Artifact trong `backend/reports/`:

- `farm_chat_real_3_runs.json`: ba lượt cuối, timeline/SSE/counters/timing và kết quả render đã che dữ liệu.
- `farm_chat_real_3_runs_run_1.html`, `_run_2.html`, `_run_3.html`: HTML React SSR.
- `farm_registry_correlation.log`: log registry của request sự cố và ba request cuối.
- `farm_sse_correlation.log`: 90 log SSE có correlation ID của ba lượt cuối, gồm cả sentinel kết thúc.
- `farm_trace_history_redacted.json`: trace lịch sử khớp mô tả UI.
- `farm_chat_before_offset_alignment.json`: ba lượt chẩn đoán trước khi sửa cùng gốc offset; không dùng thay kết quả bản cuối.
- `farm_trace_tests.xml`, `farm_trace_timer_regression.xml`, `farm_trace_sse_regression.xml`: kết quả pytest thực tế.

Script tái lập: `python -m scripts.verify_farm_chat_trace` trong backend; chuyển duy nhất JSON đã che dữ liệu sang container frontend rồi chạy `node scripts/auditChatTrace.mjs /tmp/farm_chat_real_3_runs.json`. Script diagnostic không in token hoặc tên/ID bản ghi trang trại.

## 6. Giới hạn bằng chứng

Ba lượt cuối là mẫu thực nghiệm cục bộ, không phải SLA hoặc bảo đảm Qwen luôn chọn đúng tool ở mọi câu hỏi. Có thêm ba lượt chẩn đoán thật trước bản cuối, được giữ riêng để đối chiếu lỗi offset. Embedding có thể timeout rồi fallback BM25; lý do fallback nằm trong trace, không được che bằng tăng timeout. Chưa gọi Azure thật; mới kiểm tra hồi quy giao thức dùng chung. Không còn dữ liệu đủ để đếm độc lập SQL của request lịch sử, nên chỉ báo số SQL của sáu lượt đã instrument. Không bật bơm hoặc gửi approval/RPC trong các kiểm chứng này.
