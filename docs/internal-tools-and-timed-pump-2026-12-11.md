# Chọn Internal và chu kỳ bơm theo thời lượng

Thay đổi cục bộ ngày 11/12/2026. Không gửi RPC tới bơm thật trong lần sửa này, không restart dịch vụ dùng chung, không commit/push/deploy.

## 1. Nút chọn toàn bộ Internal

Trong danh sách công cụ MCP của Chat có nút **Chọn các công cụ Internal**. Nút thay selection hiện tại bằng toàn bộ Internal trong danh mục đã được backend lọc theo quyền; không phụ thuộc ô tìm kiếm. External/remote/Google Drive/Notion không được chọn. API trả thêm `server_id` để nhận diện đúng tool remote có metadata cũ ghi INTERNAL. Nếu không có Internal thì nút bị vô hiệu hóa, tránh biến selection rỗng thành chế độ tự động có thể dùng External.

## 2. Sửa bản xác nhận

Trước đây bản cũ bị hủy trước khi biết bản mới có hợp lệ hay không. Thêm thời lượng trên DATA còn bị từ chối vì firmware không có timed-control contract, dẫn đến thông báo “Bản cũ đã hủy. Chưa tạo được xác nhận mới…”.

Hiện backend tạo/validate bản thay thế trước, chỉ hủy bản cũ khi bản mới đã ở trạng thái pending. Thất bại thì giữ bản cũ và trả nguyên nhân thật. Request sửa đồng thời bị chặn; nếu bản cũ đã được xử lý trong lúc sửa, bản thay thế bị hủy. Sửa cùng tham số giữ nguyên bản đang pending. Preview không phát RPC; bản mới cần xác nhận riêng, hash/mapping/target vẫn được dựng lại.

## 3. Chu kỳ backend

- Nhập 1–3600 giây. Không đặt thời lượng thì chỉ gửi một lệnh.
- Xác nhận **cả hai lệnh**: Bật → đợi x giây → Tắt; hoặc Tắt → đợi x giây → Bật.
- Lệnh đầu qua service/approval/RBAC/scope/interlock hiện có; RPC dùng mapping hiện có. Không ghi `pump_command_requested` hoặc ghi đè telemetry `pump`.
- Sau transport chấp nhận lệnh đầu, backend lưu deadline và trả `cycle_id`, `rpc_accepted_at`, `due_at`, `initial_action`, `reversal_action`. Countdown dựa vào deadline này.
- Worker kiểm tra lịch mỗi 0,25 giây và gửi lệnh đảo qua `DeviceCommandService`. RPC native không nhận duration; thời lượng do backend quản lý. Không thay metadata để giả thiết bị có timer.
- Lệnh bật lại kiểm tra lại user đang active, quyền, farm/device scope, mapping và soil/weather interlock. Approval của chu kỳ chỉ cho phép đúng owner/target/action đảo; không cho tạo thêm chu kỳ hoặc đổi duration.
- Lệnh mới trên cùng farm/device/channel thay lịch cũ. Lease và claim nguyên tử ngăn hai worker cùng gửi lệnh đảo. Không tự replay một lệnh đảo có kết quả không rõ sau khi tiến trình bị gián đoạn.
- Lịch chờ được khôi phục khi worker khởi động lại. Bật lại bị trễ quá 30 giây thì EXPIRED và cần xác nhận mới, không tự bật muộn. Recovery OFF được giữ khi lệnh ON ban đầu có kết quả không rõ.

Ledger bền vững: `pump_cycle_ledger_path`, mặc định `storage/pump_cycles.sqlite3`; thư mục này cần nằm trên volume lưu bền. Worker bắt đầu/dừng theo lifespan FastAPI. Nếu worker chưa chạy, yêu cầu theo thời lượng bị chặn trước RPC bằng `BACKEND_TIMER_UNAVAILABLE`.

Đây là lịch phát RPC ở backend, không phải bảo đảm dừng bằng phần cứng. Backend hoặc kết nối ThingsBoard bị ngắt có thể làm lệnh đảo chậm hoặc thất bại. Deadline đến hạn/transport accepted không đồng nghĩa thiết bị đã đổi trạng thái; chỉ telemetry `pump` mới xác minh ON/OFF.

## 4. Ghi nhận trên Dashboard

Dashboard có input thời lượng tùy chọn cạnh Bật/Tắt. Hộp xác nhận nêu rõ hành động đảo, đặc biệt Tắt theo thời lượng sẽ yêu cầu Bật lại.

`GET /devices/pump/cycles?farm_id=...&device_id=...` yêu cầu `device.view` và `require_farm_access`, không trả approval token. Chat và Dashboard cùng hiển thị countdown, trạng thái gửi lệnh đảo, thất bại/không rõ và lịch đã bị thay. Trang được mở lại đọc lịch từ backend. Sự kiện chu kỳ chỉ gửi cá nhân tới owner; trạng thái thiết bị vẫn lấy từ luồng telemetry hiện có, không đặt ON/OFF giả từ timer.

## 5. Kiểm thử và phần chưa chạy

Đã đạt:

- 66 bài backend trong `backend/reports/pump_cycles_final.xml`: countdown đồng hồ thật với simulator, hai chiều chu kỳ, resume sau restart ledger, target lease/claim, supersession, replay, worker chưa sẵn sàng, bật lại quá muộn, dữ liệu/approval/scope, preview thất bại giữ bản cũ. Có kiểm tra service thật chặn inverse khi user inactive, quyền bị thu hồi, mapping đổi hoặc đất quá ẩm.
- 81 bài hồi quy Azure/Qwen trong `backend/reports/pump_cycles_azure_qwen.xml`; không gọi Azure trả phí.
- 12 bài Node cho Internal selection, catalog, workspace và xác nhận bơm.
- Frontend build thành công; còn cảnh báo chunk lớn và deprecation Vite hiện hữu.

Lượt thêm hai bài tích hợp full-service ON→OFF và OFF→ON, cùng guard kiểm tra chặt grant của lệnh đảo, chưa được chạy lại: lệnh Docker bị từ chối quyền thực thi. Hai bài vẫn có trong `test_pump_control_integration.py` để chạy ở lượt kiểm tra tiếp theo. Kết quả 66 bài ở trên là của lượt trước phần bổ sung cuối này.

Bài Web đã chuẩn bị ở `frontend/tests/timedControls.e2e.mjs`, fixture `TimedControlsProbe.jsx`, và adapter Python `scripts/pump_cycle_web_simulator.py`. Adapter dùng timer/ledger thật với RPC simulator, không có đích phần cứng thật. Bài kiểm tra dự kiến xác minh chọn Internal dù đang lọc search, preview không RPC, hai chiều đảo lệnh, đóng trang vẫn chạy timer, mở lại thấy lịch và viewport 1440/390. **Chưa chạy bài Web:** lệnh mở Vite riêng bị từ chối quyền thực thi. Không coi file test tồn tại là bằng chứng đã kiểm chứng Web.

Mã chưa được áp dụng vào backend đang chạy không có reload. Cần quy trình restart backend và cập nhật frontend để kích hoạt worker/UI mới. Chưa thử timer mới trên bơm thật.
