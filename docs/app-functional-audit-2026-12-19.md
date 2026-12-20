# Rà soát chức năng `/app/` — 19/12/2026

Đã kiểm tra mã nguồn nút bấm, đối chiếu API và chạy Chromium với dữ liệu mô phỏng. Các thao tác thay đổi dữ liệu, OAuth, gửi thông báo và điều khiển thiết bị được cách ly khỏi dịch vụ thật.

## Lỗi tìm được và đã sửa

| Khu vực | Lỗi trước khi sửa | Kết quả sau khi sửa |
| --- | --- | --- |
| Chat — đính kèm RAG | Nút gọi `openUploadModal` không tồn tại, phát sinh lỗi JavaScript | Mở `UploadDocumentModal` đang dùng trong kho tri thức; chọn thư mục, tệp và cập nhật lại danh sách tài liệu |
| Chat — cài đặt | HTTP thất bại vẫn báo đã lưu thành công và đóng cửa sổ | Lưu qua API client dùng chung; báo lỗi và giữ cửa sổ để thử lại |
| Chat — xóa bộ nhớ | Gửi user ID cố định, lỗi HTTP vẫn có thể báo thành công; tên nút gọi nhầm bộ nhớ đệm | Xóa bộ nhớ dài hạn của tài khoản đang đăng nhập; thất bại không xóa danh sách trên UI |
| Backend bộ nhớ | Đọc/sửa/xóa chưa kiểm tra chủ sở hữu; tạo mới có thể gán người dùng đầu tiên; cài đặt dùng khóa chung | Yêu cầu đăng nhập; giới hạn đọc/tạo/sửa/xóa và cài đặt theo tài khoản; kiểm tra quyền nông trại khi truyền farm ID; xóa các vector tương ứng khi xóa toàn bộ |
| Thông báo | Thông báo đã đọc không mở liên kết; lọc chưa đọc không loại bản ghi vừa đọc; bấm lặp có thể cập nhật số đếm hai lần | Mở liên kết cho cả hai trạng thái; giữ bộ lọc đúng; chặn yêu cầu trùng đang chạy |
| Tài liệu / Hồ sơ canh tác | Back về URL không có tab vẫn giữ tab cũ; nút mở cẩm nang Notion không cập nhật URL | Tab được xác định trực tiếp từ URL; Back/Forward và liên kết cẩm nang nhất quán |
| Báo cáo — chuyển mục | Chuyển thư viện/lịch gửi làm mất `tab=reports` | Giữ tab cha khi đổi `section`; reload và điều hướng đúng |
| Báo cáo — liên kết thông báo | Redirect `/app/reports` làm mất `code`; không mở được mẫu tương ứng | Giữ mã báo cáo và tự mở bản xem trước của mẫu được chọn |
| Báo cáo — xuất file | Thiếu khoảng ngày bắt buộc gây 422; dùng loại báo cáo tổng quát thay cho mã mẫu đang xem | Endpoint `/reports/catalog/export` xuất đúng mã và chính xác khoảng thời gian đã gửi khi tạo preview, dùng renderer PDF/Excel/CSV hiện có |
| Báo cáo — trạng thái preview | Có thể tải khi dữ liệu chưa có; giá trị 0 thành dấu `-`; phản hồi cũ có thể ghi đè mẫu mới | Khóa tải khi chưa sẵn sàng/thiếu quyền; giữ số 0; bỏ phản hồi preview đã lỗi thời |
| Lịch báo cáo | Quản lý nông trại gọi API người dùng dành cho Admin; tham số `limit` không đúng phân trang người dùng | Quản lý lấy người nhận từ nông trại; Admin dùng `page_size=100` |
| Lịch báo cáo | Cho gửi không chọn kênh; HTTP 200 chứa trạng thái FAILED vẫn báo phát hành thành công | Kiểm tra kênh nhận và trạng thái thực thi trước khi báo thành công |
| Tải file được bảo vệ | Một số nút chỉ đọc token từ localStorage, lỗi với phiên không chọn ghi nhớ đăng nhập | Báo cáo, VietGAP, file gốc tài liệu và xuất đánh giá dùng API client chung, hỗ trợ sessionStorage và refresh token |
| Analytics | `/app/analytics` chuyển sang tab không được Dashboard hỗ trợ | Khôi phục tab Phân tích dữ liệu và gắn component Analytics hiện có |
| Google OAuth MCP | Workspace phân biệt Google bằng tiền tố `gauth_` nhưng backend trả state không có tiền tố này | Ghi nhớ nhà cung cấp theo state trong cùng phiên trước khi chuyển hướng; backend vẫn xác minh state như cũ |
| Gmail OAuth | Callback trở về trang thông báo nhưng không mở tab email | Nhận callback ở tab email; dọn `code`/`state` và giữ tham số điều hướng |
| MCP chi tiết server | Chỉ đọc 100 tools; không khớp tools có server ID lưu theo tên | Tải đủ các trang và khớp định danh UUID hoặc tên server; thông báo cập nhật catalog giữa các tab |
| Chat — nguồn tham chiếu | Component bỏ qua metadata nguồn thực thi nên panel/nút mở nguồn biến mất | Hiển thị nguồn thực thi và tham chiếu khai báo, giữ số 0, thời điểm nguồn và chi tiết truy vấn; không tự tải nguồn khi chỉ mở panel |
| Lỗi API trong form | Bộ chuẩn hóa lỗi loại bỏ payload lỗi mà các form cần đọc | Giữ `response.data.detail` bên cạnh thông báo lỗi đã chuẩn hóa |

## Phạm vi kiểm thử

- Quét nút trên 22 URL/trạng thái trang: Chat, Dashboard, thiết bị, Analytics, tài nguyên/người dùng/nhân công/nông trại, kho tri thức/chi tiết/duyệt tài liệu, VietGAP/báo cáo, thông báo/email/cấu hình/phát hành, tài liệu/đánh giá/observability, MCP và các trang kết nối.
- Bộ quét có 216 lượt nút đang hiển thị và bật. Dữ liệu trống, vai trò hoặc trạng thái kết nối có thể làm một số nút nghiệp vụ không xuất hiện; đây không phải chứng minh mọi tổ hợp dữ liệu và phân quyền.
- 15 kịch bản nghiệp vụ kiểm tra thành công/thất bại, quyền Admin/Manager/Farmer, lỗi form, xuất đúng mẫu/kỳ/token, callback OAuth, upload trong Chat và lỗi lưu/xóa bộ nhớ.
- 19 màn hình được mở ở 1440 px và 390 px; kiểm tra lỗi JavaScript và tràn nội dung.
- Kiểm thử hiện có cho MCP nhiều trang/cập nhật giữa tab; Chat focus ở ba kích thước; xác nhận thao tác theo đúng hội thoại ở desktop/mobile; đổi tab/freeze/reload/khôi phục ảnh và bản nháp, không gửi lại thao tác tự động.
- 95 kiểm thử frontend và 19 kiểm thử backend liên quan đều qua. Kiểm thử backend xuất file kiểm tra nội dung CSV/Excel và chữ ký PDF; bộ nhớ kiểm tra hai tài khoản khác nhau với database SQLite riêng.
- `npm run build` thành công. Build vẫn có cảnh báo kích thước bundle và deprecation từ cấu hình/plugin hiện có.

## Bằng chứng và cách chạy lại

Kết quả chi tiết nằm trong `outputs/app-audit/buttons.json`, `outputs/app-audit/business-flows.json`, `outputs/app-audit/pages/` và các thư mục báo cáo Chat/MCP tương ứng trong `backend/reports/`.

Từ thư mục repository, chuẩn bị Playwright riêng cho kiểm thử, không thay dependency ứng dụng:

```powershell
npm install --prefix outputs/app-audit-runner --no-audit --no-fund playwright
```

Từ thư mục `frontend`:

```powershell
npm run build
node --test tests/*.test.mjs
$env:UI_PRODUCTION='1'
node tests/runAppAudit.mjs ./appBusinessFlows.e2e.mjs ./appButtons.e2e.mjs
```

Runner dùng Chrome tại đường dẫn mặc định trên Windows; có thể đặt `CHROME_PATH` và `PLAYWRIGHT_MODULE` để dùng môi trường khác. Khi chạy bộ kiểm tra trang `agritechPages.e2e.mjs`, đặt `UI_REPORT_DIR` thành URL thư mục kết quả mới để tránh ghi đè ảnh cũ.

Từ thư mục `backend`:

```powershell
python -m pytest tests/unit/test_catalog_export_api.py tests/unit/test_memory_ui_scope.py tests/unit/test_dashboard_measured_logs.py tests/unit/test_telemetry_field_mapping.py tests/unit/test_pump_dashboard_api.py -q
```

## Giới hạn xác minh

Không dùng tài khoản thật để hoàn tất OAuth, phát hành email/thông báo, tải tài liệu vào hệ thống thật hoặc chạy máy bơm. Các thao tác này đã được kiểm tra ở giao diện/API mô phỏng; chưa xác minh kết nối và tác động ngoài hệ thống kiểm thử. Tác vụ duyệt tài liệu với tài liệu thật và mọi tổ hợp dữ liệu động chưa được kiểm tra hết.

Cài đặt bộ nhớ backend vẫn dùng cache trong tiến trình như trước; thay đổi này cách ly theo tài khoản, không bổ sung cơ chế lưu bền qua lần khởi động lại. Xóa vector dùng cơ chế đồng bộ hiện có; chưa bổ sung hàng đợi thử lại khi Qdrant ngoại tuyến.

Các sửa đổi có API backend mới/thay đổi; môi trường chạy ứng dụng cần nạp lại backend và bản frontend mới để áp dụng.

## Kiểm tra sau khi khởi động lại localhost

Ngày 19/12/2026, khoảng 09:35–09:40 (giờ Việt Nam), đã chạy `docker compose restart backend frontend` trên môi trường Docker Desktop hiện tại.

- Backend chuyển sang `healthy`; frontend chạy Vite preview trên cổng 3000.
- `http://localhost/health`, `http://localhost:8000/health`, `http://localhost/app/` và `http://localhost:3000/app/` đều trả HTTP 200. Health xác nhận database connected.
- Bundle `/assets/index-BLQXslu9.js` được phục vụ qua Nginx trùng hoàn toàn với file build hiện tại; không còn hàm upload bị thiếu. Backend đã nạp `/api/v1/reports/catalog/export` và API bộ nhớ.
- Kiểm tra trực tiếp bằng phiên Chrome đang đăng nhập: mục lịch gửi báo cáo giữ đúng `tab=reports&section=schedules`; `/app/` chuyển tới Dashboard, có tab Analytics, chỉ giữ NPK trong phần xu hướng và đã bỏ nhãn P − ET₀ < −15 mm.
- Nhật ký khi chọn 7 ngày tải được 813 bản ghi thực tế; trạm hiển thị offline, thời điểm dữ liệu gần nhất 17/12/2026 18:34:20. Khoảng 24 giờ hiện tại không có bản ghi phù hợp.
- Quản lý MCP hiển thị 27 Tools khả dụng / 127 đã đăng ký theo catalog thật.
- Nút đính kèm trong Chat mở được form tải tài liệu và danh sách thư mục thật; cửa sổ cài đặt mở được bộ nhớ của tài khoản hiện tại. Không tải tài liệu, lưu cài đặt, xóa bộ nhớ, ngắt connector, gửi thông báo hoặc phát lệnh bơm khi kiểm tra.
- Đã đóng các cửa sổ kiểm tra và để Chrome tại `http://localhost/app/dashboard`.
