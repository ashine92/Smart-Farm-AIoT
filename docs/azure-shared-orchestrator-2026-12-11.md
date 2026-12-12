# Azure GPT-5 dùng chung orchestrator với Qwen

## Kết quả triển khai

`FarmAgent.chat` đưa cả Azure và Ollama vào **cùng `ModelTurn`**, qua `stream_model_turn`. `QwenTurn` và `stream_qwen_turn` là alias tương thích; không tạo state machine thứ hai. Nhánh keyword/workflow router và native auto-invoke cũ không được đường vào Chat sử dụng cho hai provider này; có test trực tiếp cho cả Azure và Qwen. Các hàm legacy vẫn được giữ để không xóa các thay đổi sẵn có, nhưng không phải đường thực thi Chat hiện hành.

Backend truy xuất catalog/shortlist có quyền → model đề xuất JSON → backend parse/validate → selection hoặc approval nếu cần → registry thực thi → tích lũy evidence → model quyết định bước tiếp. Backend xác minh coverage và tổng hợp trước trạng thái cuối.

### Adapter provider

`backend/app/agents/provider_adapter.py` chỉ phụ trách transport:

- Ollama giữ JSON grammar, streaming và SDK hiện có.
- Azure dùng client được đăng ký bằng `azure_task_client`, giữ `BudgetTransport`/ledger hiện có. Gửi JSON object mode và response contract trong context, không gửi `tools`, `functions` hoặc `tool_choice`; không dùng kernel/native auto-invoke. Backend vẫn áp dụng validator schema/capability/coverage giống Qwen, không xem JSON mode là đủ validation.
- Không yêu cầu hoặc phát hành chain-of-thought. Chỉ nhận JSON quyết định; fragment đang stream không phát cho UI như câu trả lời. Token usage lấy từ provider, thiếu usage ghi UNKNOWN. Stream bị cắt vẫn đọc trailing usage để transport đối soát trước khi báo lỗi.
- Context tính cả schema bổ sung của Azure; vượt ngân sách thì chặn, không cắt yêu cầu gốc hoặc nới giới hạn. Không đổi model hoặc provider toàn cục.

### State, policy và finalization

`backend/app/agents/qwen_loop.py` giữ một evidence store, IDs e1/e2/…, requirements, coverage, normalized fingerprint, ngày/khoảng thời gian đã resolve, ngân sách và pending state trên cùng object. Lịch sử liên quan được đưa vào context có nhãn prior context, không coi là evidence của lượt mới. Projection thiếu chỗ có số lượng omitted rõ ràng; toàn bộ evidence hợp lệ vẫn ở backend.

Các layer RBAC, user tool/document selection, farm/device membership, mapping, approval/interlock và audit dùng lại registry/pending endpoints. Không thêm đường RPC hoặc đường ghi bỏ policy. Mỗi lần gọi có canonical arguments, tool_call_id, fingerprint và provenance. Resume giữ nguyên provider/model và ngân sách đã dùng; không reset e1 hoặc khoảng thời gian. Pending field `qwen_turn` được giữ để tương thích endpoint hiện có và vẫn tham chiếu cùng ModelTurn.

DUPLICATE_CALL đầu tiên và REPEATED_FAILED_CALL dừng acquisition, xóa repair và finalization không có tool. Kết quả có căn cứ được giữ; đủ coverage mới ANSWER, còn thiếu thì ANSWER_PARTIAL. Source excerpts không được tính là đáp ứng một câu hỏi định lượng. Lỗi tool giữ trong trace; câu trả lời cuối có giới hạn không bị biến thành thẻ lỗi toàn lượt. Model lỗi/cancel/hết ngân sách không mở thêm công cụ; dùng renderer hiện có khi không thể tổng hợp hợp lệ.

### UI và cấu hình

`frontend/src/lib/chatTrace.js`: nhãn provider Azure/Qwen theo từng event, kể cả preparation/parse; nhận diện câu trả lời sau terminal acquisition để giữ lỗi gốc trong trace nhưng bỏ thẻ lỗi toàn lượt khi đã có câu trả lời có căn cứ.

`frontend/src/pages/Chat.jsx`: MODEL_AUTH_FAILED/EVALUATION_BUDGET_BLOCKED/STREAM_FAILED không bị gán thành lỗi tool; không hiện nút “Bỏ qua bước gọi Tool” cho lỗi mô hình. Không tạo UI/pending schema riêng cho Azure.

Giữ các khóa cấu hình `qwen_*` cho tương thích, nay cũng là ngân sách vòng điều phối Azure: tổng lượt 300 giây, reserve finalization 30 giây, tool 30 giây, finalization tối đa 25 giây, tối đa 9 quyết định/model và 5 tool; timeout model lấy cấu hình hiện có và clamp theo deadline còn lại. SDK Azure/ledger vẫn áp dụng giới hạn chặt hơn nếu có, gồm HTTP timeout hiện có và 6 request task/case. Không tăng timeout hoặc cap. Thời gian chờ selection/approval không reset ngân sách active.

## File và kiểm thử

Production: `backend/app/agents/provider_adapter.py`, `qwen_loop.py`, `farm_agent.py`; `frontend/src/lib/chatTrace.js`, `frontend/src/pages/Chat.jsx`.

Test chính: `backend/tests/unit/test_azure_shared_orchestrator.py`. Có greeting không catalog/tool/model; một tool đủ; e1 chưa đủ rồi e2; duplicate đầu tiên, numeric-string canonical duplicate, permanent repeated failure, sai JSON, model timeout/cancel, budget block, SDK streaming/usage, selection/approval/resume/replay và đường vào Chat không native router. Các ca điều khiển dùng simulator/transport mock, timer store tạm và không chạy RPC nền thật.

Một số test cũ đã đổi assertion theo contract mới: DUPLICATE_CALL là acquisition stop trong trace, không buộc là trạng thái phản hồi cuối; khi đã đủ dữ liệu thì dừng sớm thay vì cố gọi model để tạo duplicate. Fixture timer bơm được cập nhật theo worker hai lệnh sẵn có trong workspace; không sửa component/RPC bơm để phục vụ test.

- **316 backend tests đạt**, 49 cảnh báo coroutine DB cancellation trong lượt pytest cuối; `backend/reports/azure_shared_regression.xml`.
- **80 frontend tests đạt**, `node --test tests/*.test.mjs`.
- `npm run build`, Python compile và diff whitespace check đạt. Còn cảnh báo Vite plugin deprecation/chunk lớn.
- Test regression dùng model/mạng giả lập; cờ tắt accounting chỉ đặt trên tiến trình pytest. Không sửa cờ accounting của runtime hoặc ledger.

## Azure thật và Web

Harness `synthesis_asgi_worker.py` dùng bản sao agent trong tiến trình riêng, chọn Azure trên bản sao đó. Request đi qua FastAPI auth/DB/context/registry thật, không mock response model hoặc tool. Gateway chỉ nhận hai công cụ đọc `farm.get`, `database.get_devices`; farm kiểm thử lấy từ membership thật theo logic API trước lượt, không thay farm để vượt lỗi. Backend đang chạy không restart/deploy, provider được kiểm tra trước/sau vẫn **Ollama**.

| Kiểm tra | Kết quả và bằng chứng |
|---|---|
| Gọi Azure GPT-5 thật “xin chào” qua adapter | HTTP 401 AuthenticationError, một API request; `backend/reports/azure-shared-live/greeting-probe.json` |
| Chat Web “xin chào” với provider Azure trong worker riêng | ANSWER trực tiếp, 0 model call, 0 tool; `azure-greeting.json` và ảnh 1440/390 |
| Query đọc nhiều bước: diện tích farm và danh sách thiết bị | Azure thật trả 401 ở quyết định đầu, MODEL_AUTH_FAILED, một model attempt, 0 tool; `azure-read.json` và ảnh |
| Mở lại lịch sử bằng UI hiện tại | Hiện “Sự cố mô hình”, không nút bỏ qua tool, không loading treo; không phát sinh request model; `azure-read-restored-ui.json` và ảnh 1440/390 |

**Chưa xác minh được e1 → e2 thành công bằng Azure thật vì dịch vụ trả 401.** Không xem ca lỗi đó là thành công đa bước. e1 → e2 và toàn bộ pending/approval pipeline đã đạt với Azure SDK giả lập; còn cần xác thực/resource Azure hợp lệ để kiểm chứng model thật. Người dùng đã chọn bàn giao mã và ghi rõ giới hạn 401; không gọi Azure thật thêm sau lựa chọn đó.

## Ledger giữ nguyên và đối soát receipt cũ

Trước kiểm thử, ledger có một reservation task từ 10/12, giá trị giữ chỗ **0,01362125 USD**, làm giới hạn concurrency chặn mọi POST mới. Đã đối chiếu đúng case/id, log Azure HTTP 401 lúc 17:24:48 và reservation tạo lúc 17:24:47; artifact `reservation-audit.json`, `old-http-receipts.json`.

Gọi hàm hiện có `BudgetLedger.record_http_failure` cho receipt đã chứng minh: chỉ đổi `reserved` thành `unreconciled_http_401`, **không thay USD, token bounds, id/case, tổng tiền hoặc cap**. `reservation-http-settlement.json` ghi tổng trước và sau bằng nhau. Không giả định HTTP 401 miễn phí và không bịa usage.

Ledger cuối: **3 request, 0,0312225 USD gồm toàn bộ reservation**, cả ba là unreconciled_http_401. `ledger-final.json` giữ bằng chứng. Mục tiêu 10 USD/hard cap 20 USD và các cap category/case giữ nguyên; không reset, mở rộng hay chuyển ledger/category để vượt chặn.

Không commit/push/deploy, không đổi provider toàn cục, không điều khiển bơm thật. Không tìm thấy AGENTS.md khi kiểm tra workspace và các thư mục cha; các thay đổi đang có được giữ nguyên.
