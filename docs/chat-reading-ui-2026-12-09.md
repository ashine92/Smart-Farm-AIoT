# Chỉnh phản hồi Chat và dùng lại design nguồn cũ

Đã áp dụng vào frontend tại localhost. Đây là chỉnh thành phần trong design system hiện có, theo nhánh sửa UI có sẵn của Hallmark; không đổi theme, dữ liệu, nội dung câu trả lời hoặc backend.

## Thay đổi

- `frontend/src/components/citations/ExecutionSources.jsx`: dùng lại header, badge, icon, hàng nguồn và nút mở nguồn của SourcesPanel cũ. Mỗi nguồn/tài liệu thu gọn riêng; chỉ badge `[n]` có trong citation thật mới được hiển thị. Metadata đầy đủ và execution ID vẫn có trong phần chi tiết, không bị xóa. Warning quan trọng vẫn nhìn thấy ngoài accordion.
- Click citation mở cả khối nguồn và đúng hàng liên quan. Native details giữ keyboard/focus và trạng thái mở trong các lần render; không fetch nguồn khi chỉ mở/đóng. Link được bảo vệ, kiểm tra phiên bản và phân biệt declared/retrieved giữ nguyên.
- `frontend/src/pages/ChatResponse.css`: CSS riêng cho assistant message, tái sử dụng token font/màu hiện có. Nội dung 14px; H1 từ 30 xuống 18px, H2 từ 20 xuống 16px, H3 từ 18 xuống 14px; line-height nội dung 1,65. Không đổi typography ở trang khác hoặc composer.
- `frontend/src/pages/Chat.jsx`: thêm class scoped và import stylesheet. Không đổi streaming, orchestration hoặc ownership của message.
- `.hallmark/preflight.json`: ghi nhận phạm vi giữ design cũ và các token được tái sử dụng.

## Kết quả kiểm chứng

- 61 test frontend đạt, gồm source provenance/legacy fallback/unsafe URL/zero/null cùng hồi quy workspace, auth, catalog, interaction, trace và irrigation UI.
- Docker frontend build thành công và đang phục vụ bản mới. Không thêm dependency. Cảnh báo plugin Vite deprecated và bundle size hiện có.
- `chatReading.e2e.mjs`: đo computed font trên app thật với API/SSE **SIMULATED**, desktop 1440px và mobile 390px. Cả hai đều đạt 14/18/16/14px cho body/H1/H2/H3. Citation mở đúng hàng; không raw JSON, không tràn ngang, mỗi ca một chat request và không request mở nguồn tự động.
- `toolProvenance.e2e.mjs`: 17 nhóm tool + ca nhiều tool ở mỗi viewport đạt; duplicate SSE, lịch sử/reload, focus/draft, bảo vệ tài liệu đổi phiên bản vẫn đạt. Mỗi viewport 18 chat request, 0 request nguồn tự động; chỉ 2 request protected content/chunks khi người dùng mở nguồn.
- Hallmark mechanical check: 0 FAIL, 0 REFLEX, 0 WARN cho phạm vi CSS/component/preview. Render tier riêng của sloplint không chạy do máy không có puppeteer-core; không cài thêm dependency. Kiểm chứng render/keyboard/citation được thực hiện bằng Playwright/Chrome thực như trên, không gán kết quả đó thành một pass của render tier Hallmark.

## Bằng chứng

| Trạng thái | Desktop | Mobile |
|---|---|---|
| Phản hồi trước sửa | [Ảnh](../backend/reports/chat-reading/before-answer-1440.png) | [Ảnh](../backend/reports/chat-reading/before-answer-390.png) |
| Phản hồi sau sửa | [Ảnh](../backend/reports/chat-reading/after-answer-1440.png) | [Ảnh](../backend/reports/chat-reading/after-answer-390.png) |
| Nguồn trước sửa | [Ảnh](../backend/reports/chat-reading/before-sources-1440.png) | [Ảnh](../backend/reports/chat-reading/before-sources-390.png) |
| Nguồn sau sửa | [Ảnh](../backend/reports/chat-reading/after-sources-1440.png) | [Ảnh](../backend/reports/chat-reading/after-sources-390.png) |

[Số đo trước](../backend/reports/chat-reading/before.json), [số đo sau](../backend/reports/chat-reading/after.json), [Hallmark check](../backend/reports/chat-reading/hallmark-check.json), [hồi quy nguồn](../backend/reports/tool-provenance/ui/verification.json).

Các ảnh dùng fixture SIMULATED; không chứng minh Qwen/ThingsBoard hoặc phần cứng chạy thật. Không sửa firmware, không commit/push. Do frontend demo đã tắt HMR tự reload, người dùng tải lại chủ động để nạp phiên bản UI mới sau khi lượt đang chạy hoàn tất.
