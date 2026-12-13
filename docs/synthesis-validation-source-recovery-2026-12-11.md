# Validation câu trả lời và phục hồi nguồn — 11/12/2026

## Nguyên nhân trước sửa

Trace người dùng cung cấp trộn hai điều kiện khác nhau: công cụ đã trả evidence `e1` và câu trả lời đã qua validation. Bộ điều phối đánh dấu đáp ứng ngay sau acquisition, trước khi Qwen tổng hợp. Sau đó validator từ chối số liệu không khớp nguồn (`SYNTHESIS_UNSUPPORTED_NUMBER`) và lượt kết thúc `SYNTHESIS_FAILED`. Vì vậy nhãn “Đủ dữ liệu trả lời” trước đó không phải bằng chứng câu trả lời cuối hợp lệ.

Lỗi lặp nguyên câu hỏi có cùng điểm yếu: độ trùng từ/citation không chứng minh statement là câu trả lời. Coverage từng lấy từ đầu ra model trước khi loại statement. Đã bổ sung guard câu hỏi/echo và chỉ ghi coverage từ phát biểu được chấp nhận; chi tiết trước sửa tại `docs/question-echo-fix-2026-12-11.md` và `backend/reports/question-echo/before.json`.

Đường tổng hợp và đường bổ sung Web trước đây rời nhau: thiếu statement không đưa missing-part IDs trở lại quyết định chọn công cụ. Đồng thời, chỉ tổng hợp KB khi đã có KB có thể làm mất evidence Web đã lấy trong cùng lượt.

## Triển khai

- `backend/app/agents/qwen_loop.py`: acquisition kết thúc bằng `SYNTHESIS_PENDING`; trace dùng action `synthesize`. Chỉ kết thúc `ANSWER` sau validation. Phần còn thiếu từ synthesis quay lại cùng turn, tối đa một vòng acquisition bổ sung; model chọn KB/Web trong catalog đọc được cấp quyền. Không ép tool đầu shortlist, không map câu hỏi sang tên tool.
- Giữ nguyên evidence IDs, observations, fingerprint, cửa sổ thời gian, số quyết định/tool/model đã dùng, deadline và selected tools/docs. Không khôi phục quyền bị thiếu hoặc công cụ người dùng bỏ chọn. Source recovery không mở công cụ ghi, không đổi farm/device.
- `backend/app/agents/knowledge_synthesis.py`: dùng toàn bộ nguồn KB/Web hợp lệ đã có; một lần repair lỗi sinh câu trả lời trên cùng nguồn, không tool. Giữ những phát biểu đã xác minh khi repair/bổ sung nguồn thất bại; remap citation khi ghép nguồn. Phân loại `generation_error`, `missing_sources`, provider error và policy block. Lỗi model không tự biến thành lý do tìm Web; thiếu nguồn thực sự mới được acquisition bổ sung.
- Giữ terminal guard `DUPLICATE_CALL`, `REPEATED_FAILED_CALL`, policy/target block, timeout/context budget; không mở lại vòng tool sau các trạng thái này. Finalization không có tool. Không vô hiệu validator.
- `backend/app/mcp/tools/web_search.py`: metadata mô tả khả năng bổ sung nguồn công khai, giữ permission/safety policy. Loại ví dụ query giá dứa khỏi schema vì trace thật cho thấy Qwen chép ví dụ đó vào câu hỏi nhiệt độ.
- `frontend/src/lib/chatTrace.js`, `frontend/src/pages/Chat.jsx`: phân biệt đã thu thập evidence với đã xác minh câu trả lời; hiện lỗi/partial synthesis đúng trạng thái, kể cả trace cũ thiếu status. Không đưa nút bỏ qua tool vào lỗi synthesis.

## Timeout và ngân sách

Không tăng timeout. Giữ tổng lượt 300 giây, reserve finalization 30 giây, finalization/repair tối đa 25 giây, tool 30 giây; timeout model dùng cấu hình hiện có (mặc định 150 giây, runtime đang override 300 giây), luôn clamp theo ngân sách lượt còn lại. Giữ cap 9 quyết định/model và 5 tool. Repair tối đa một lần; recovery nguồn tối đa một vòng và cần đủ ngân sách cho quyết định cùng tổng hợp.

Không chạy Azure/RAGAS trả phí, không thay/reset ledger, mục tiêu 10 USD/hard cap 20 USD giữ nguyên. Cờ `EVALUATION_BUDGET_ENABLED=false` chỉ đặt trên tiến trình pytest có model giả lập; không sửa runtime/ledger.

## Kiểm thử hồi quy

- 249 backend tests đạt: `backend/reports/synthesis_flow_final.xml`. Bao gồm shared Azure/Qwen, echo/wrong number repair, A→B/citation hai nguồn, KB/Web cùng lượt, provider error, thiếu quyền/selected tool/budget, recovery tối đa một vòng, duplicate/repeated failure, timeout/finalization/cancel, selection/approval/resume/replay và P0.
- 76 frontend tests đạt: `node --test tests/*.test.mjs`. Có test acquisition không gắn nhãn câu trả lời hoàn tất và terminal synthesis failure hiển thị lỗi.
- Lần chạy lại có một test bơm cũ không khớp component được sửa sẵn trong workspace: fixture thiếu duration nhưng kỳ vọng UI tự thêm 5 giây. Giữ component hiện tại; sửa fixture thành preview backend có duration 5 giây và bổ sung trường hợp thiếu duration phải để trống, không tạo countdown. Chạy lại toàn bộ: 76/76 đạt. Có kiểm tra cả nhãn acquisition của trace lịch sử cũ.
- `npm run build` đạt. Còn cảnh báo deprecation plugin Vite và chunk lớn. Backend có 42 cảnh báo coroutine DB cancellation trong môi trường pytest; không có test lỗi.

## Xác minh Qwen thật qua Web

Harness: `frontend/tests/synthesisLive.e2e.mjs`, `synthesisLiveGateway.mjs`, `backend/scripts/synthesis_asgi_worker.py`, `synthesis_web_context.py`. Chrome mở Chat UI thực ở localhost:3002; request stream đi qua gateway localhost:3003 vào app FastAPI ASGI đọc mã workspace hiện tại. Dùng tài khoản đang hoạt động của lịch sử lỗi, auth/RBAC/DB/RAG/Web/Ollama thật. Không mock/replay đầu ra tool hoặc model, không đổi provider, không restart/deploy backend đang chạy. Gateway chỉ nhận lựa chọn hai công cụ nguồn đọc và không ghi token vào artifact. Cold import của worker tách khỏi thời gian turn trong trace.

1. `backend/reports/synthesis-flow-live/missing-sources.json` và ảnh 1440/390: explicit empty document scope, Qwen tự chọn Web. Một lần thực thi Web; model đề xuất lại cùng fingerprint và bị chặn `REPEATED_FAILED_CALL`. Hai model calls thật; trace kết thúc error, UI “Chưa hoàn tất”, không loading treo hoặc báo ANSWER. Lượt này còn lộ lỗi chép ví dụ giá dứa từ metadata; đã bỏ ví dụ đó. Đây là xác minh guard/đường lỗi, không phải chứng minh chất lượng câu trả lời.
2. `backend/reports/synthesis-flow-live/reported-query.json` và ảnh: câu hỏi nhiệt độ gốc, doc scope từ nguồn lịch sử. Qwen chọn `web.search` với đúng câu hỏi; provider báo “No results found”, sau đó `CatalogUnavailableError`; terminal `SERVICE_ERROR`, UI hiển thị chưa hoàn tất, không bịa ngưỡng nhiệt độ và không lặp câu hỏi có citation như câu trả lời.
3. `backend/reports/synthesis-flow-live/internal-validation.json`: yêu cầu pH đối chiếu KB, vẫn cho model chọn giữa hai công cụ nguồn có quyền. Model chọn Web với bản dịch sai đối tượng (`daisy`); Web không có kết quả. Một vòng `source_recovery` cho model chọn `knowledge.search`, nhưng tool hết 30 giây và lượt kết thúc `TIMEOUT` ở giai đoạn tool; không đổi timeout hoặc scope để vượt lỗi. Hai model calls thật lần lượt khoảng 66,27 và 42,82 giây. Turn khoảng 144,27 giây, còn 155,73 giây: đây là timeout tool, không phải hết deadline tổng. Harness ban đầu dừng vì assert sai rằng retrieval không được chuẩn hóa liên từ; kết quả này được đọc lại từ chat DB của đúng request, không gọi model mới hoặc phát lại response. Đã sửa assertion harness để cho phép chuẩn hóa liên từ, giữ assertion nguyên văn request HTTP.

Các lượt trên chưa xác minh được một câu trả lời thành công hoặc repair synthesis bằng Qwen thật. Các nhánh này đạt kiểm thử với model giả lập, nhưng kiểm chứng live còn bị chặn bởi Web/catalog/KB và chất lượng chọn tham số của Qwen. Không coi lỗi dịch vụ là “không có cảnh báo/dữ liệu” hoặc dữ liệu nghiệp vụ hợp lệ. Corpus cũ có số OCR `400C` và đoạn trộn tên dứa/dưa; không tự sửa thành ngưỡng nhiệt độ có vẻ hợp lý.

Không commit/push/deploy, không gọi điều khiển bơm thật. Giữ các thay đổi sẵn có. Không tìm thấy `AGENTS.md` trong workspace và các thư mục cha đã kiểm tra.
