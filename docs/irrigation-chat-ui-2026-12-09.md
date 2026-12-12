# Giao diện phân tích tưới trong chat — 09/12/2026

Phạm vi: trình bày kết quả `irrigation.analyze_need`, trạng thái tiến trình và khôi phục dữ liệu trình bày qua lịch sử/resume. Không đổi công thức FAO-56, ngưỡng/policy hoặc quyền; không sửa firmware, không commit/push.

## Nguyên nhân và thay đổi

Trước sửa, `operational_results.render_operation` tạo văn bản phục vụ các client cũ. Các ghi chú hiệu chuẩn, giả định và cảnh báo được ghép thành nhiều đoạn ngang cấp. Chat đưa nguyên văn vào Markdown, còn timeline “Quá trình suy luận Agentic RAG” luôn mở. Việc có văn bản trả về còn được dùng để đánh dấu các bước đã hoàn tất, kể cả văn bản mô tả lỗi.

Sau sửa:

1. Backend tạo projection trình bày từ **kết quả tool thật**, gắn `presentation.schema_version=1` vào **event response hiện có**. Không thêm execution, model call, vòng agent hoặc event MCP mới. Snapshot SSE và cột JSON `trace_data` hiện có giữ contract này qua reload.
2. `presentation.blocks` giữ thứ tự các kết quả: block phân tích tưới và block Markdown của các kết quả khác/phần chưa hoàn thành. Một kết quả tưới không làm mất nội dung của tác vụ nhiều phần.
3. Frontend dựng kết luận, chỉ số, lượng/thời gian, giới hạn và accordion từ trường có cấu trúc; không trích Dr/RAW/Ks từ văn bản LLM. Các block nằm trong assistant message sở hữu chúng.
4. Resume giữ trace trong kết quả action và cập nhật trace của đúng message theo request ID. Khi bản trình bày đầy đủ đã xuất hiện ở message, không hiển thị lại cùng bản văn bản trong continuation của action. Lượt B không nhận kết quả A; replay sau final không thay trace đã chốt.
5. “Tiến trình xử lý” tự thu gọn sau kết thúc thành công. Timeout, blocked, cancelled và chờ tương tác có nhãn riêng, không lấy việc đã nhận được văn bản làm bằng chứng thành công. Nhật ký kỹ thuật hiện có vẫn mở được bên dưới.

## Ánh xạ dữ liệu

| Vùng UI | Nguồn | Quy tắc |
|---|---|---|
| Farm/lô/ngày | `farm_name`, `plot_id`, `target_date`, `timezone` | Chỉ dùng trường hiện có; ngày phân tích không lấy ngày render |
| Kết luận | `recommendation.decision_status` | Nhãn gợi ý từ mô hình; không khẳng định tình trạng thực địa |
| Dr / RAW / Ks | Các trường số tương ứng trong `recommendation` | Không làm tròn thêm; giữ số 0; thiếu thì không tạo chỉ số |
| Căn cứ ngắn | Dr < RAW khi status xác nhận chưa cần tưới; hoặc `rationale_vi` | Không đổi status hoặc tính lại mô hình |
| Lượng / thời gian | `irrigation_quantity` + `quantity_availability` | Số 0 khác null; chỉ hiện “Không áp dụng” khi có contract rõ ràng |
| Hiệu chuẩn / giới hạn | `calibration_status`, `warnings`, `assumptions` | Loại trùng chính xác, giữ các cảnh báo khác nhau; mã kỹ thuật trong chi tiết |
| Nguồn đầu vào | `input_provenance` | Giữ giá trị/đơn vị/nguồn/thời điểm/chất lượng/độ mới/chuẩn hóa/fallback nếu có |
| Trạng thái lượt | Event `response`, stop reason và trạng thái tương tác | Tách hoàn tất phân tích công cụ khỏi hoàn tất toàn lượt |

Contract hiện tại của decision service không tạo quantity khi `NO_IRRIGATION_NEEDED`. Projection khai báo rõ trường hợp null này là **không áp dụng**, vẫn giữ nguyên null trong dữ liệu. Với lịch sử cũ không có khai báo applicability, null hiển thị **chưa tính được**, không chuyển thành 0.

Provenance UI giới hạn 128 dòng có thông báo số dòng còn lại, không cắt JSON. Kết quả tool đầy đủ vẫn ở backend. Chuỗi đã rút gọn trong trace lịch sử được đọc theo envelope `text_preview` và ghi nhãn đã rút gọn. Không tạo dữ liệu/nguồn/timestamp còn thiếu.

Văn bản cũ vẫn được lưu để client cũ và nút “Đọc to” hoạt động. Message cũ chỉ có văn bản vẫn đọc được bằng renderer Markdown. Fallback sang structured trace cũ chỉ áp dụng khi xác định đúng một execution tưới, tránh che phần lỗi hoặc kết quả tool khác.

## File chính

| File | Vai trò |
|---|---|
| `frontend/src/components/IrrigationAnalysisCard.jsx` / `.css` | Khối kết quả, grid phẳng, cảnh báo, chi tiết bằng bàn phím, responsive |
| `frontend/src/components/ProcessingProgress.jsx` | Tiến trình gọn, phân biệt đang chạy/hoàn tất/chờ/lỗi/dừng |
| `frontend/src/lib/irrigationAnalysis.js` | Đọc contract, phân lập request, 0/null/applicability, cảnh báo và dữ liệu lịch sử |
| `frontend/src/pages/Chat.jsx` | Render tại message sở hữu; giữ read-aloud, citations, trace, interaction; tăng không gian đọc mobile |
| `frontend/src/lib/chatInteraction.js` | Giữ trace khi resume đúng action/message, chặn cập nhật trace từ replay sau final |
| `backend/app/agents/irrigation_presentation.py` | Projection trình bày, không có công thức hoặc quyền điều khiển |
| `backend/app/agents/qwen_loop.py` | Gắn block vào response snapshot đang có; giữ legacy renderer |
| `backend/tests/unit/test_irrigation_presentation.py` | Projection, response nhiều kết quả, stream/persistence và SQLite JSON round-trip |
| `frontend/tests/irrigationAnalysis.test.mjs` | Số liệu/đơn vị, 0/null, warnings, trạng thái, lịch sử và request isolation |
| `frontend/tests/irrigationAnalysis.e2e.mjs` | Chat thật trên Chrome với transport API cách ly và fixture SIMULATED |

Hai fixture hồi quy dùng chung cũng được sửa: `test_unified_shared_router.py` cung cấp mưa 0 mm rõ ràng thay vì dữ liệu an toàn bị thiếu; `test_post_tool_completion_and_timeout.py` đối chiếu ngân sách với thời gian active đo được thay cho điều kiện tốc độ máy <2 giây. Không tăng timeout production, không nới interlock.

## Kiểm thử và bằng chứng

- Backend: **99 passed**, 26 warnings, 87,25 giây. Bộ test gồm presentation, Qwen loop, tích lũy ngữ cảnh, shared/cloud router và completion/timeout. [JUnit](../backend/reports/irrigation-chat-ui/backend-tests.xml).
- Frontend: **46 passed**, gồm renderer, trace, ownership, auth/session và presentation/resume.
- Build frontend: `npm run build` thành công. Vite còn cảnh báo plugin/deprecation và bundle lớn; không thêm dependency để xử lý ngoài phạm vi.
- Chrome headless: chạy app Chat thật ở 1440×1000 và 390×1000, với toàn bộ `/api/v1/**` được mock và mạng HTTPS ngoài bị chặn. Đây là kiểm chứng UI/integration bằng dữ liệu **SIMULATED**, không phải đánh giá chọn tool của Qwen thật.
- Kịch bản: chưa cần tưới/null applicability; lượt hai có số 0 và thiếu lưu lượng; focus mode; mở chi tiết bằng Enter; đang chờ phản hồi rồi timeout; selection → resume; reload lịch sử; không có card trùng, không trộn chỉ số giữa lượt và không gửi lại request vì mở chi tiết.
- Hồi quy ownership trên Chrome ở cả hai kích thước: PASS cho action tại chỗ, A/B streaming, replay/double-click, draft/file, terminal states, đổi session, reload và cuộn.

Ảnh trước là bản ghi UI trước khi sửa, dùng fixture SIMULATED; vị trí cuộn khi chụp trước/sau khác nhau, không dùng để so khớp từng pixel.

| Màn hình | Trước | Sau |
|---|---|---|
| Desktop | [Ảnh](../backend/reports/irrigation-chat-ui/before-1440.png) | [Ảnh](../backend/reports/irrigation-chat-ui/after-1440.png) |
| Mobile | [Ảnh](../backend/reports/irrigation-chat-ui/before-390.png) | [Ảnh](../backend/reports/irrigation-chat-ui/after-390.png) |
| Focus desktop | — | [Ảnh](../backend/reports/irrigation-chat-ui/after-focus-1440.png) |
| Focus mobile | — | [Ảnh](../backend/reports/irrigation-chat-ui/after-focus-390.png) |
| Hai lượt khác nhau | — | [Desktop](../backend/reports/irrigation-chat-ui/after-two-turns-1440.png), [mobile](../backend/reports/irrigation-chat-ui/after-two-turns-390.png) |
| Timeout | — | [Desktop](../backend/reports/irrigation-chat-ui/after-timeout-1440.png), [mobile](../backend/reports/irrigation-chat-ui/after-timeout-390.png) |

## Tái lập an toàn

```powershell
docker exec smartfarm-backend python -m scripts.export_irrigation_ui_fixture
docker exec smartfarm-backend python -m pytest tests/unit/test_irrigation_presentation.py tests/unit/test_qwen_loop.py tests/unit/test_accumulated_turn_context.py tests/unit/test_unified_shared_router.py tests/unit/test_post_tool_completion_and_timeout.py -q --tb=short --disable-warnings
cd frontend
node --test tests/irrigationAnalysis.test.mjs tests/chatInteraction.test.mjs tests/chatInteractionRender.test.mjs tests/authSession.test.mjs tests/chatTrace.test.mjs tests/chatTraceRender.test.mjs
npm run build
npm run dev -- --host 127.0.0.1 --port 3001 --strictPort
# Trong terminal khác, đặt PLAYWRIGHT_MODULE / CHROME_PATH nếu Playwright không nằm trong node_modules.
node tests/irrigationAnalysis.e2e.mjs
```

Fixture ở `backend/tests/fixtures/irrigation_analysis.json`; script export gọi chính projector production, không DB/API/RPC. Playwright là runtime có sẵn trong máy kiểm thử, không thêm dependency vào dự án. `after.json` lưu kết quả kiểm chứng UI; `ownership-regression/` lưu ảnh/kết quả hồi quy tương tác.

## Giới hạn

Chưa chạy lại query với Qwen/telemetry/thời tiết LIVE trong tác vụ UI này. Không dùng test mock để khẳng định mô hình chọn tool đúng hoặc số liệu fixture phản ánh nông trại thật. Không thử thiết bị, gửi RPC hoặc chỉnh firmware. Việc hiển thị “Hoàn tất phân tích” chỉ xác nhận kết quả công cụ đã trả về, không xác nhận ruộng an toàn, đã bật bơm hoặc đã tưới.

Chưa kiểm tra bằng trình đọc màn hình hay trên thiết bị điện thoại vật lý. Đã kiểm tra bàn phím và viewport mobile trong Chrome. Cloud/Azure có hồi quy bằng test dùng chung và fallback lịch sử; chưa gọi cloud provider thật để kiểm chứng UI mới.
