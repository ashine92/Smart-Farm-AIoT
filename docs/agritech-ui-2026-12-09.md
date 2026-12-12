# Nâng cấp giao diện Smart Farm AIoT — 09/12/2026

## Kết quả và phạm vi

Áp dụng ngôn ngữ thị giác từ [mẫu Agritech do người dùng cung cấp](https://dribbble.com/shots/27400344-Agritech-Analytics-Monitoring-Dashboard): nền xám sáng, panel trắng bo mềm, điểm nhấn xanh lá, menu icon với mục đang chọn màu than, khoảng cách và chữ gọn hơn. Có chế độ mở rộng nhãn menu và phiên bản tối. Không sao chép ảnh của mẫu vào ứng dụng, không thêm số liệu nông trại để lấp chỗ trống.

Thay đổi nằm ở frontend. Giữ nguyên endpoint, dữ liệu tính toán, quyền, approval, interlock và orchestration. Không sửa firmware, không commit/push.

## Những vấn đề tìm thấy và sửa

- Khung cũ có sidebar rộng, nền kính/gradient và nhiều mức shadow khác nhau. Thay bằng khung chung dùng token màu, bề mặt, đường viền và khoảng cách thống nhất.
- Tên farm trong sidebar là chuỗi `Green Valley Farm`, không gắn với farm thật. Thay bằng nhãn sản phẩm, không đưa tên farm giả vào điều hướng.
- Landing tự thêm class `dark` vào document mà không thông qua lựa chọn theme. Bỏ thao tác này; trang tuân theo ThemeProvider.
- Chuyển Landing sang nền sáng làm tiêu đề/nút trắng mất tương phản. Sửa trực tiếp các vùng hero/CTA/footer, giữ panel minh họa riêng và gắn nhãn dữ liệu mô phỏng.
- Test trình duyệt tìm thấy tab Thông báo và MCP tràn ngang ở 390px. Cho tab xuống hàng; không dùng che tràn để thay cho sửa bố cục.
- Mobile cần nút đóng ngay trong ngăn menu. Bổ sung nút đóng, Escape, nhãn hỗ trợ trình đọc màn hình và `inert` khi ngăn đóng. Đồng nhất breakpoint JavaScript/CSS với Tailwind tại 1024px.
- Biểu mẫu khôi phục mật khẩu còn nền tối trong theme sáng. Dùng bề mặt chung, bổ sung tên dialog và tên nút đóng; không thay quy trình OTP.
- Fixture kiểm thử chế độ tập trung còn thẻ approval không có message sở hữu. Cập nhật fixture với `assistant_message_id: msg-24`, phù hợp contract hiện tại; không khôi phục cách gắn thẻ vào message cuối.

## Ma trận trang đã mở bằng Chromium

Mỗi dòng được mở ở 1440×1000 và 390×1000, với API mô phỏng. Tổng 46 lượt kiểm tra; không có lỗi JavaScript, không tràn ngang document hoặc vùng nội dung. Có screenshot theo tên trong `backend/reports/agritech-ui/`.

| Trang/biến thể | Đường dẫn | Desktop | Mobile |
|---|---|---|---|
| Giới thiệu | `/` | Đạt | Đạt |
| Đăng nhập | `/login` | Đạt | Đạt |
| Đặt lại mật khẩu | `/reset-password?token=SIMULATED` | Đạt | Đạt |
| Truy xuất công khai | `/traceability?batch=SIMULATED` | Đạt | Đạt |
| Dashboard | `/app/dashboard` | Đạt | Đạt |
| Thiết bị | `/app/dashboard?tab=devices` | Đạt | Đạt |
| Hội thoại | `/app/chat` | Đạt | Đạt |
| VietGAP | `/app/cultivation-records` | Đạt | Đạt |
| Báo cáo | `/app/cultivation-records?tab=reports` | Đạt | Đạt |
| Tài khoản | `/app/resources?tab=users` | Đạt | Đạt |
| Nhân công | `/app/resources?tab=staff` | Đạt | Đạt |
| Nông trại | `/app/resources?tab=farms` | Đạt | Đạt |
| Kho tri thức | `/app/knowledge` | Đạt | Đạt |
| Chi tiết chuyên mục | `/app/knowledge/:id` với ID fixture | Đạt | Đạt |
| Hàng đợi duyệt | `/app/review-queue` với vai trò expert | Đạt | Đạt |
| Hộp thư | `/app/notifications` | Đạt | Đạt |
| Email | `/app/notifications?tab=email` | Đạt | Đạt |
| Cẩm nang | `/app/docs` | Đạt | Đạt |
| Đánh giá | `/app/docs?tab=evaluation` | Đạt | Đạt |
| Giám sát AI | `/app/docs?tab=observability` | Đạt | Đạt |
| MCP | `/app/mcp-workspace` | Đạt | Đạt |
| Drive | `/app/mcp-connect/google-drive` | Đạt | Đạt |
| Notion | `/app/mcp-connect/notion` | Đạt | Đạt |

Các đường dẫn cũ vẫn dùng redirect có sẵn. Thành phần trong tab và modal thừa hưởng hệ màu chung; ma trận trên không có nghĩa mọi thao tác nghiệp vụ hoặc mọi trạng thái modal đã được kiểm thử end-to-end.

## File và cách tích hợp

| File | Thay đổi |
|---|---|
| `frontend/src/styles/AgritechTheme.css` | Token sáng/tối; khung ứng dụng; panel, bảng, form, biểu đồ và responsive. Giữ màu ngữ nghĩa lỗi/cảnh báo và màu từng chuỗi dữ liệu. |
| `frontend/src/main.jsx` | Import theme sau CSS nền; giữ mã vòng đời trang hiện có. |
| `frontend/src/components/Layout.jsx` | Rail icon 80px, mở rộng 244px; mobile drawer 272px, trạng thái lưu theo tùy chọn; giữ Outlet và các handler nghiệp vụ. |
| `frontend/src/components/ui/AgriAuthStory.jsx` | Vùng nhận diện chung cho đăng nhập/đặt lại mật khẩu; không dùng telemetry giả. |
| `frontend/src/pages/Login.jsx`, `ResetPassword.jsx`, `Landing.jsx`, `PublicTraceability.jsx` | Đồng bộ trang công khai và xác thực; giữ handler và phạm vi API hiện có. |
| `frontend/src/pages/Dashboard.jsx`, `Administration.jsx`, `Notifications.jsx`, `CultivationRecords.jsx`, `KnowledgeBase.jsx`, `Documentation.jsx`, `McpWorkspace.jsx`, `McpConnect.jsx` | Điểm gắn layout cho heading/tab/panel; sửa xuống hàng cho tab mobile. Các thay đổi WIP khác trong những file này được giữ lại. |
| `frontend/tests/agritechPages.e2e.mjs` | Kiểm tra trang thật trong bản build với API fixture SIMULATED; chặn toàn bộ HTTP ghi và WebSocket trong bộ audit này, chặn HTTPS ngoài. Kiểm tra menu, bản nháp, overflow, lỗi JS và biểu mẫu auth. |
| `frontend/tests/agritechRegression.mjs` | Chạy trình duyệt tuần tự; ghi log và kết quả từng nhóm. Có thể chạy lại nhóm chọn bằng `UI_CHECKS`. |
| `frontend/tests/chatFocus.e2e.mjs` | Sửa fixture approval để có chủ sở hữu tin nhắn. |

Khối nguồn và typography chat dùng component hiện có. Không parse văn bản LLM, không tạo request phân tích/điều khiển khi render. CSS scoped của phản hồi chat giữ ưu tiên so với heading chung.

## Kiểm thử và bằng chứng

| Kiểm tra | Kết quả | Bằng chứng |
|---|---|---|
| Unit frontend | 67/67 đạt | `backend/reports/agritech-ui/unit-tests.log` |
| Toàn bộ trang | 46/46 lượt đạt | `pages-light.json`, `pages.log` |
| Theme tối | 5 trang × 2 viewport đạt | `dark.log`, ảnh `*-dark.png` |
| Mốc 1024px và các tab mobile đã sửa | Kiểm tra lại đạt | Ảnh `*-1024.png`; lần kiểm tra này diễn ra trước lượt audit toàn bộ cuối |
| Chat + nguồn | Desktop/mobile đạt; chữ 14px, heading 18/16/14px; 1 stream, 0 fetch nguồn tự động | `reading.log`; `backend/reports/chat-reading/after*.png` |
| Phân tích tưới | Desktop/mobile đạt, 4 lượt chat fixture và 1 selection mỗi viewport; không có lỗi JS | `irrigation.log`; `backend/reports/irrigation-chat-ui/` |
| Tập trung hội thoại | 1440×900, 1280×640, 390×844 đạt; giữ vị trí đọc, draft, ảnh, cấu hình, streaming, thẻ approval và trạng thái sau reload | `focus.log`; `backend/reports/chat-focus-ui/` |
| Vòng đời trang | Freeze/chuyển tab không navigation; reload phục hồi draft/ảnh/lịch sử; 0 replay tự động | `lifecycle.log`; `backend/reports/chat-lifecycle/verification.json` |
| Auth form mở rộng | Đăng ký/khôi phục mật khẩu ở desktop/mobile, sáng/tối; không gửi email hoặc tạo tài khoản | `pages-light-subset.json`, `pages-dark-subset.json`; ảnh `login-register-*`, `login-recovery-*` |
| Build | Đạt; 2.457 MB JS trước gzip, 624 KB gzip | Vite build 09/12/2026; vẫn có cảnh báo chunk lớn và tùy chọn plugin đã deprecated |
| Bản đang phục vụ | HTML tại `http://localhost` trỏ đúng asset cuối | `/assets/index-hky2utM1.js`, `/assets/index-B-rjw-v6.css` |

`regression.json` lưu kết quả 6 nhóm kiểm tra. Lượt audit đầu đã phát hiện lỗi tab mobile; sửa rồi chạy lại, không chỉ bỏ assertion. Bộ test từ chối trường hợp không mở trang nào để tránh báo đạt do bộ lọc rỗng.

Ảnh tiêu biểu:

- `backend/reports/agritech-ui/dashboard-1440.png`, `dashboard-390.png`.
- `backend/reports/agritech-ui/login-1440.png`, `login-390.png`.
- `backend/reports/agritech-ui/notifications-390.png`, `mcp-390.png`.
- `backend/reports/chat-reading/after-answer-1440.png`, `after-sources-390.png`.

## Cách tái lập

Từ `frontend`, chạy `npm run build` rồi `npm run preview -- --host 127.0.0.1 --port 3001 --strictPort` trong cửa sổ riêng. Chạy `node --test --test-concurrency=1 tests/*.test.mjs` cho unit tests.

Chạy `tests/agritechRegression.mjs` bằng Node, với `TEST_BASE_URL`, `CHROME_PATH`, `PLAYWRIGHT_MODULE` trỏ tới Chrome và Playwright đã có trong môi trường. Không thêm dependency. `UI_CHECKS=pages,focus` cho phép chạy lại riêng các nhóm; `agritechPages.e2e.mjs` nhận `UI_CASES`, `UI_WIDTHS`, `UI_THEME` để kiểm tra trang cụ thể.

Trên ứng dụng đang chạy, tải lại trang một lần để nhận asset mới. Menu desktop có nút mở rộng nhãn; menu mobile có nút đóng/Escape. Theme tiếp tục theo tùy chọn người dùng.

## Giới hạn kiểm chứng

- Chromium chạy ứng dụng React đã build thật; API/SSE phục vụ fixture SIMULATED. Đây không phải đánh giá Qwen thật, ThingsBoard thật hoặc tính đúng của số liệu FAO-56.
- Không thực hiện gửi email, ghi dữ liệu sản xuất hoặc RPC phần cứng. Test giao diện không chứng minh phần cứng vận hành.
- Bộ audit trang chủ yếu dùng dữ liệu ít hoặc rỗng; nguồn, irrigation và focus có fixture nhiều nội dung riêng. Chưa kiểm tra thủ công mọi modal, toàn bộ dữ liệu sản xuất hoặc Safari/iOS.
- Không thay backend/cloud/Azure contract. Các kiểm thử frontend về auth/ownership/provenance/pump approval đạt; không chạy lại toàn bộ backend chỉ cho thay đổi thị giác.
- Ảnh tham chiếu chỉ hỗ trợ thiết kế. Không đưa ảnh nông trại hoặc KPI minh họa của Dribbble vào dữ liệu ứng dụng.
