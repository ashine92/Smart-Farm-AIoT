# Sửa GET /api/v1/chat/tools (500 và 503) — 09/12/2026

## Điều tra lại 503 và kết quả mới nhất

Bản sửa 500 đầu tiên chưa đủ: lúc 10:43:57 UTC, truy vấn toàn bộ ORM `McpTool` mất khoảng 1,3 giây trước khi đọc server/OAuth, rồi catalog hết deadline và trả 503 lúc 10:43:59. Đo DB: 127 tool, input_schema 128.115 byte, output_schema 33.957 byte, metadata_config 4.740 byte, description 24.159 byte. UI selector không cần các schema/blob này. Frontend poll mỗi 5 giây, cộng focus/visibility/storage có thể gọi chồng nhau.

Đợt sửa tiếp theo:

- Catalog chọn đúng các cột cần thiết, gộp OAuth readiness vào cùng truy vấn metadata. Hai SELECT thay vì ba; không tải output_schema/metadata_config. Endpoint UI dùng `include_schemas=False`, còn agent mặc định giữ input_schema đầy đủ.
- Không cache trạng thái quyền/availability: enabled, OAuth và user scope vẫn được kiểm tra mới từ DB mỗi lần. Test cập nhật enabled chứng minh lần đọc kế tiếp phản ánh thay đổi.
- `frontend/src/lib/toolCatalog.js` cùng tích hợp trong `Chat.jsx` gộp các request đồng thời theo access token, hủy khi unmount/đổi tài khoản, bỏ kết quả đến muộn. Không tự retry khi 503; lần poll/focus sau vẫn được đọc mới. Giữ nguyên poll 5 giây và deadline backend 1,5 giây.
- Thêm `frontend/tests/toolCatalog.test.mjs`, mở rộng test backend cho projection/schema/disabled-state.

**Kết quả hiện tại:** 80 test backend, 55 test frontend đạt; build production thành công (cảnh báo plugin deprecated/bundle size hiện có). Backend đã restart để áp dụng. Không commit/push, không sửa firmware.

**Web với API thật:** [chat-tools-web.json](../backend/reports/chat-tools-web.json), [ảnh giao diện](../backend/reports/chat-tools-web.png). Bản build production + API thật đã đạt trước; kiểm tra mới nhất chạy trực tiếp `http://localhost/app/chat` với frontend Docker, GET qua Nginx thật với JWT/DB thật; không mock response. Có 12 đợt focus/visibility (mỗi đợt 20 event), request nền Chat và 15 probe đồng thời theo nhóm 3. Tổng 25/25 request tools trả 200, 16 GET nền trả 200, max UI in-flight = 1, không lỗi JavaScript, không request ghi, draft giữ nguyên. Thời gian tools 31–2.227 ms, trung bình 153,56 ms; đây là tổng thời gian HTTP gồm auth/mạng, không phải riêng deadline catalog. Không chạy Qwen/tool nghiệp vụ.

Frontend Vite ban đầu giữ module transform cũ dù file bind-mount đã đổi; đã restart riêng frontend và kiểm tra module phục vụ tại localhost có `createToolCatalogLoader`. Một lần thử ngay sau restart bị timeout transport ở `/chat/sessions`, không được tính là đạt. Lần Web mới nhất ở trên đạt sau đó. Script chỉ ghi tên loại lỗi transport, không in header xác thực; JWT chẩn đoán mới giới hạn 5 phút và chỉ nằm trong bộ nhớ. Không tăng timeout ứng dụng để xử lý lần thử đó.

Script tái lập: `frontend/tests/chatToolsLive.e2e.mjs`, yêu cầu opt-in `VERIFY_LIVE_CHAT_TOOLS=1`, Playwright/Chrome đã cài; mọi non-GET bị chặn. JWT chỉ nằm trong bộ nhớ, không lưu vào report. Các kết quả isolated trước đó bên dưới được giữ làm lịch sử, không dùng thay cho lần kiểm chứng Web mới.

## Nguyên nhân có bằng chứng

Log backend tại 10:30 UTC ghi `TimeoutError` trong `UnifiedToolCatalog._load_runtime_db_state`, tại truy vấn `UserNotionConnection` bên trong deadline 1,5 giây. Exception thoát qua `chat.list_tools` thành 500. Nginx ghi hai response 500, rồi các response 200; đây là lỗi không liên tục.

Đường GET trước sửa còn sync toàn bộ registry và commit DB mỗi lần tải danh mục, rồi mở session khác để đọc catalog. OAuth đọc toàn bộ ORM connection, eager-join user và chọn các field credential không cần cho kiểm tra khả dụng.

## Thay đổi

- `backend/app/api/v1/chat.py`: bỏ sync/write trên GET; dùng cơ chế sync startup/quản trị đã có. Truyền session request vào catalog. Lỗi không xác minh được catalog trả 503 với mã `CATALOG_UNAVAILABLE`, không trả danh sách rỗng thành công hoặc fallback bỏ qua trạng thái enabled/quyền.
- `backend/app/mcp/core/catalog.py`: session tùy chọn, giữ tương thích các caller cũ. Server chỉ chọn ID/tên/trạng thái. Hai OAuth readiness được tính bằng hai EXISTS trong cùng một SELECT, không tải access token, refresh token hoặc user/password hash về Python. Giữ nguyên semantics connected/expiry/refresh availability và scope user.
- `backend/tests/unit/test_chat_tool_listing.py`: SQL thực trên SQLite + HTTP test cho read-only/session reuse, RBAC, disabled, expiry, refresh rỗng/có, tài khoản khác, timeout 503 và cancellation.

Đợt sửa 500 ban đầu không tăng deadline 1,5 giây, không thêm dependency/cache quyền và chưa sửa frontend. Đợt sửa 503 tiếp theo có thay đổi frontend như mô tả ở đầu báo cáo. Firmware không thay đổi.

## Kiểm chứng

- 79 test đạt: `test_chat_tool_listing`, `test_execution_context`, `test_unified_shared_router`, `test_qwen_tool_selection`. XML: [chat-tools-fix-tests.xml](../backend/reports/chat-tools-fix-tests.xml).
- Đã restart riêng backend vì compose chạy Uvicorn không có auto-reload.
- 10 request HTTP thật qua Nginx, DB thật và JWT auth bình thường: 10/10 HTTP 200; farmer 24 tool, admin 105 tool, tên không trùng. Lần đầu 965,63 ms; các lần sau 49,38–104,68 ms. TTFB từng lần cũng được lưu.
- [chat-tools-http.json](../backend/reports/chat-tools-http.json) có request ID/status/count/timing, không lưu token hay dữ liệu tài khoản. Đây là kiểm chứng endpoint danh mục, không phải chạy Qwen hoặc tool nghiệp vụ.
- Không gửi email/RPC, không điều khiển phần cứng, không thay dữ liệu sản xuất để tạo test. GET sau sửa không ghi cấu hình; startup vẫn chạy đồng bộ theo thiết kế sẵn có.
- Đợt sửa 500 ban đầu chưa build/chụp UI; đợt sửa 503 tiếp theo đã build và kiểm chứng Web, xem phần đầu báo cáo.

Khi DB thật sự không phản hồi trong giới hạn, 503 vẫn là hành vi đúng: không thể cam kết luôn trả 200 khi nguồn trạng thái quyền/cấu hình không khả dụng.
