# Giữ Chat khi chuyển tab — 09/12/2026

## Điều tra và thay đổi

Người dùng xác nhận **trang tải lại toàn bộ**. Mã ứng dụng không có handler focus tự xóa messages hoặc gọi reload. Tuy nhiên Docker frontend đang chạy `vite dev`, có client `/@vite/client`. Mã client Vite 8.1.5 đang cài xử lý `vite:ws:disconnect` bằng chờ server ping thành công rồi `location.reload()`; việc reconnect khi tab hoạt động lại có thể tải lại toàn trang. Đây là nguồn reload đã xác minh trong runtime, chưa phải bằng chứng mọi lần reload của trình duyệt đều do Vite.

Lỗi mất trạng thái được xác minh trong Chat: activeSessionId khởi tạo null, draft/ảnh chỉ nằm trong state React, và mount chỉ tải danh sách phiên, không tự mở lại phiên đang xem. Vì vậy reload/remount chắc chắn mất vị trí hội thoại và composer dù lịch sử vẫn có ở backend.

Đã sửa:

- `docker-compose.yml`: frontend demo build rồi phục vụ `dist` bằng Vite preview, không còn client HMR trong trang tại localhost. Mất/reconnect dev-server không còn là cơ chế tự reload trang. Đây là runtime demo local ổn định, không tuyên bố Vite preview là máy chủ production hardened.
- `frontend/src/lib/chatWorkspace.js`: lưu pointer phiên và composer theo user/login/tab trong sessionStorage; ảnh nháp File được lưu trong IndexedDB. Không lưu token, tool result, approval token hoặc request có thể tự replay. Giữ tối đa 10 draft; ảnh lưu khôi phục tối đa 20 MB, quá giới hạn chỉ cảnh báo, không tự đổi giới hạn gửi ảnh. Dữ liệu ảnh hết tuổi 3 giờ được loại trong các transaction ghi tiếp theo.
- `frontend/src/pages/Chat.jsx`: tự mở đúng phiên đã lưu bằng GET lịch sử, khôi phục draft/ảnh/lựa chọn, chặn response lịch sử cũ theo định danh view. Không tạo phiên mới, gọi agent hoặc resume thao tác ghi để phục hồi. Ảnh đến muộn không ghi đè ảnh người dùng vừa chọn. Storage lỗi hiển thị cảnh báo, không đổi null thành dữ liệu giả.
- Sau reload giữa lượt đang chạy, hiển thị trạng thái chưa xác minh và nút **Tải lại lịch sử** (chỉ GET). Không hiển thị spinner giả hoặc tự gửi lại yêu cầu. Cảnh báo giữ qua reload tiếp theo cho đến khi người dùng xác nhận/ẩn hoặc chuyển lượt.
- `frontend/src/lib/authSession.js`: đăng xuất xóa composer/pointer và ảnh nháp liên quan. Vẫn giữ deadline và kiểm tra hết hạn phiên sẵn có; không kéo dài đăng nhập bằng heartbeat.
- `frontend/src/main.jsx`: ghi tối đa 12 mốc lifecycle gồm navigation type, visibility, pagehide/pageshow, freeze/resume, wasDiscarded và HMR full-reload khi có. Chỉ metadata thời gian/trạng thái, không ghi nội dung chat hay thông tin xác thực. Có thể đối chiếu bằng `sessionStorage['smartfarm.page-lifecycle']`.

Không thay đổi backend orchestration/policy/approval và không sửa firmware. Không commit/push.

## Kiểm thử

- **60 test frontend đạt**, gồm workspace scoping/corruption/quota/lifecycle và hồi quy auth, single-flight catalog, interaction, trace, provenance, irrigation renderer.
- Build host và build Docker thành công. Cảnh báo plugin deprecated/bundle size hiện có, không thêm dependency.
- `frontend/tests/chatLifecycle.e2e.mjs` chạy app build tại **http://localhost/app/chat**, Chromium/IndexedDB thật; API/SSE là fixture **SIMULATED**, không Qwen hoặc thiết bị thật.
- Mở tab khác, freeze tab Chat, **restart frontend Docker thật khi stream còn chờ**, đợi frontend hoạt động lại rồi unfreeze: document ID và số navigation không đổi, stream hoàn tất, không có request gửi lại hoặc GET detail do remount.
- Reload chủ động: đúng lịch sử cũ, draft và ảnh được khôi phục; mobile và chế độ tập trung vẫn hoạt động.
- Reload giữa lượt B chưa hoàn tất, rồi reload lần nữa: không tự replay, không giả kết quả thành công. Hai request stream do hai lần người dùng gửi, một lần tạo session, ba GET lịch sử do ba reload; không có execution phần cứng.
- Đăng xuất: workspace và ảnh nháp bị xóa; app về login, không khôi phục dữ liệu private ở màn hình đăng nhập.

Bằng chứng:

- [verification.json](../backend/reports/chat-lifecycle/verification.json)
- [Desktop sau reload](../backend/reports/chat-lifecycle/restored-desktop.png)
- [Mobile chế độ tập trung sau reload](../backend/reports/chat-lifecycle/restored-mobile-focus.png)

Lệnh tái lập khi service frontend đã sẵn sàng:

```powershell
cd frontend
$env:PLAYWRIGHT_MODULE='file:///C:/Users/HP/AppData/Local/npm-cache/_npx/e41f203b7505f1fb/node_modules/playwright/index.mjs'
$env:CHROME_PATH='C:/Program Files/Google/Chrome/Application/chrome.exe'
$env:TEST_BASE_URL='http://localhost'
$env:RESTART_FRONTEND='1'
node tests/chatLifecycle.e2e.mjs
```

Opt-in RESTART_FRONTEND thực sự restart riêng frontend. Script chờ frontend build/sẵn sàng, không tăng deadline backend. Một lần chạy trước khi frontend khởi động xong không được tính là đạt; kết quả JSON cuối là lần đầy đủ sau đó.

## Giới hạn

Không thể bảo đảm trình duyệt/OS không discard tab khi thiếu RAM hoặc người dùng cưỡng bức đóng trang. Cơ chế mới khôi phục UI và dữ liệu nháp trong các trường hợp đó; chưa kiểm chứng discard do OS thực tế. IndexedDB/sessionStorage có thể bị chặn/xóa hoặc hết quota; ảnh quá lớn không được cam kết lưu khôi phục.

Không lưu transcript/tool data riêng ở browser để thay backend. Nếu browser đóng kết nối giữa execution, trạng thái thực tế phải lấy từ lịch sử/pending backend; không cam kết backend tiếp tục chạy sau disconnect và không tự phát lại thao tác ghi. Scope ảnh/draft tách ở các tab thông thường; thao tác Duplicate Tab có thể sao chép sessionStorage theo hành vi trình duyệt.

Sau thay đổi code, dùng `docker compose restart frontend` để build và áp dụng có kiểm soát; tab đang mở không bị ép reload bởi HMR. Người dùng tải lại chủ động để nạp phiên bản mới. Muốn dùng HMR khi lập trình, override command frontend về `npm run dev -- --host 0.0.0.0`; khi đó hành vi tự reload của dev server có thể quay lại.
