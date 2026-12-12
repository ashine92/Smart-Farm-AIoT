# Sửa quyền sở hữu và vòng đời thẻ tương tác chat — 07/12/2026

## Nguyên nhân và bằng chứng

`Chat.jsx` render danh sách `chatInteractions` bên ngoài vòng lặp messages. Khi message mới xuất hiện, các thẻ vẫn nằm ở cuối container. Hàm merge cũ còn loại action cũ rồi append lại; callback phê duyệt append assistant response mới thay vì cập nhật message tạo action. Message dùng key theo index, và lịch sử chưa lưu đầy đủ snapshot action/kết quả gắn với message gốc. Đây là lỗi liên kết state và persistence, không phải CSS.

Đã tái hiện trong Chrome bằng phiên bản `Chat.jsx` từ Git HEAD, giữ nguyên workspace khi kiểm thử: `before.json` ghi `cardOwner: null`; card là con trực tiếp của container danh sách. Baseline này là Git HEAD, không phải bản sao toàn bộ workspace ngay trước khi sửa.

- [Ảnh trước sửa](../backend/reports/chat-action-ownership/before-approve-then-B.png)
- [DOM baseline](../backend/reports/chat-action-ownership/before.json)
- [Ảnh sau sửa desktop](../backend/reports/chat-action-ownership/after-approve-then-B-1440.png)
- [Ảnh sau sửa mobile](../backend/reports/chat-action-ownership/after-approve-then-B-390.png)
- [Ảnh khôi phục lịch sử](../backend/reports/chat-action-ownership/restored-1440.png)
- [Kết quả kiểm chứng DOM](../backend/reports/chat-action-ownership/after.json)

Ảnh sau sửa được chụp khi A đã hoàn tất và B đang streaming: thẻ GPS A cùng kết quả nằm trong Assistant A, trước User B. Assertion kiểm tra ancestor của card, định danh và thứ tự message, không chỉ vị trí pixel. Cả hai kích thước 1440 và 390 có `errors: []`, `lateSessionIsolated: true`, `reloadExpired: true`; cập nhật card khi đang đọc phía trên giữ `scrollTop` bằng 0.

## Liên kết dữ liệu và vòng đời

Backend cấp `session_id`, `request_id`/`turn_id`, `assistant_message_id` và `action_id`; giữ `tool_call_id` khi có. Assistant ID ổn định theo session/request; message cũ có ID thực trong DB được giữ lại qua metadata đã xác minh. Không suy đoán chủ sở hữu từ lời LLM, index hoặc message cuối.

Frontend render action bên trong message sở hữu; merge theo action ID tại vị trí cũ. Continuation, citations và trace cập nhật message A. Callback/listener có scope session và epoch; response A đến sau B không thay streaming, draft, attachment hoặc context của B. Stop/disconnect mang request ID, tránh dừng nhầm B khi A kết thúc muộn.

Trạng thái SUBMITTING, APPROVED, EXECUTING/CONSUMED và EXECUTED/FAILED được phân biệt. HTTP 200/tiếp nhận phê duyệt không tự trở thành thực thi thành công. HTTP conflict có snapshot action thuộc đúng người dùng để hiển thị hết hạn hoặc đang thực thi chính xác. Mất kết nối hiển thị trạng thái chưa xác minh và không mở lại nút gửi lệnh. Snapshot pending đến muộn không đưa action terminal về pending.

Lịch sử dùng JSON `ChatMessage.metrics.interactions` và `continuations` hiện có; không thêm dependency hay migration. Resume cập nhật bản ghi ban đầu, giữ nội dung giải thích và thời điểm tạo. GET lịch sử không tạo token/không gọi thao tác ghi. Sau restart, action đang hoạt động nhưng mất pending trong bộ nhớ chuyển EXPIRED, yêu cầu kiểm tra thực tế trước khi tạo yêu cầu mới; action terminal giữ trạng thái đã lưu. Lịch sử cũ thiếu metadata không được đoán quan hệ từ văn bản.

## File chính

| File | Thay đổi |
| --- | --- |
| `frontend/src/pages/Chat.jsx` | Render trong message; ID ổn định; scope response/stream/session; cập nhật continuation tại chỗ; giữ cuộn và composer. |
| `frontend/src/lib/chatInteraction.js` | Ownership, merge không đổi thứ tự, chống snapshot cũ, kết quả và trạng thái theo action. |
| `frontend/src/components/ChatInteractionCard.jsx` | Vòng đời và kết quả trong card; phân biệt phê duyệt với thực thi. |
| `frontend/src/components/ExecutionContextPanel.jsx` | Lịch sử `trace: null` không làm crash giao diện. |
| `backend/app/services/chat_interaction_history.py` | Lưu/khôi phục ownership và outcomes trên message gốc; decorator bao quanh endpoint hiện có. |
| `backend/app/core/action_confirmation.py` | Owner metadata và snapshot công khai; dedup thêm session. |
| `backend/app/api/v1/chat.py` | Owner trong SSE/API, persistence action, quyền đọc/stop session, resume đúng request. |
| `backend/app/repositories/chat_history_repository.py` | Assistant ID ổn định cả đường ghi cloud/legacy. |
| `backend/app/agents/shared_orchestrator.py` | Dùng persistence chung. |
| `backend/app/agents/operational_requests.py`, `backend/app/citations/manager.py` | Payload tương tác có owner backend. |
| `backend/app/agents/qwen_loop.py`, `backend/app/agents/farm_agent.py` | Resume/stop A không ghi đè hoặc xóa stop event B. |
| `backend/app/core/exceptions.py` | HTTP error giữ snapshot action đã xác minh chủ sở hữu; lỗi khác giữ contract cũ. |

Giữ endpoint pending/approval/resume hiện có cùng kiểm tra quyền, CAS chống replay/double-click, policy và interlock. Không thêm luồng approval riêng. Các thay đổi khác đã có trong workspace được giữ nguyên; chưa commit.

## Kiểm thử thực chạy

| Nhóm | Kết quả |
| --- | --- |
| Hồi quy backend rộng: ownership, persistence, Qwen loop, trace/duplicate guard, tool selection, operational flows, shared cloud router, SSE | **177 passed** trước các bổ sung cuối về stop theo request, legacy message ID và snapshot lỗi. |
| Lượt backend cuối sau các bổ sung: ownership, persistence, Qwen loop, SSE | **63 passed**, 10 warnings, 89,94 giây; XML `backend/reports/chat_action_final_regression.xml`. |
| Frontend unit/render: interaction, trace, null history | **23 passed**. |
| Chrome ownership E2E | **PASS 1440 và 390**. |
| Chrome operational interaction E2E hiện có | **PASS 1440 và 390**. |
| Chrome layout E2E | **PASS 1440×900, 1024×768, 390×844**. |
| Production build | **PASS**, 2.813 modules, 25,29 giây; cảnh báo chunk lớn và Vite deprecation hiện có. |
| `git diff --check` | Không có lỗi whitespace; có cảnh báo CRLF của workspace. |
| Dịch vụ local sau reload mã | Backend Docker `healthy`; `http://localhost/health` trả 200; frontend trả 200 và module đang phục vụ có ownership/render kết quả tại chỗ. Đã dừng Vite phụ cổng 3001 sau kiểm thử. |

Test backend dùng DB SQLite thực và pending state thực, handler thao tác giả lập; kiểm tra số bản ghi, ID, metadata và quyền. Test gồm lưu/khôi phục terminal và pending mất hiệu lực; outcome lặp; resume giữ message legacy; cloud repository; request-stop A không dừng B; HTTP error không lộ action cho người khác.

Chrome chạy ứng dụng React thật với API được intercept bằng simulator. Kịch bản gồm approve A rồi gửi B khi A chưa trả về; double-click chỉ một request; duplicate event không sinh bản sao; hai action độc lập; reject/expired/cancelled/service error; APPROVED không hiển thị thành công; selection; chuyển session khi đang chờ; reload; draft và PNG attachment; focus; streaming và cuộn. Số `writes: 9` trong JSON là tổng request qua các kịch bản action khác nhau của mỗi viewport, không phải chín lần thực thi GPS A. GPS A double-click được assert đúng một request.

Lệnh tái chạy chính:

```powershell
docker exec smartfarm-backend python -m pytest tests/unit/test_chat_interaction_ownership.py tests/unit/test_chat_turn_persistence.py tests/unit/test_qwen_loop.py tests/unit/test_chat_sse_envelope.py -q --tb=short --disable-warnings --junitxml=reports/chat_action_final_regression.xml
node --test frontend/tests/chatInteraction.test.mjs frontend/tests/chatInteractionRender.test.mjs frontend/tests/chatTrace.test.mjs frontend/tests/chatTraceRender.test.mjs
npm --prefix frontend run build
# Chrome E2E dùng PLAYWRIGHT_MODULE, CHROME_PATH, TEST_BASE_URL trỏ môi trường local đã có.
node frontend/tests/chatInteractionOwnership.e2e.mjs
node frontend/tests/chatInteraction.e2e.mjs
node frontend/tests/chatLayout.e2e.mjs
```

## Giới hạn kiểm chứng

Không chạy cập nhật GPS hay RPC thật. Chrome dùng API giả lập, nên không tuyên bố đã kiểm chứng thao tác vật lý hay approval qua Qwen thật. Persistence/authorization/resume được kiểm tra riêng ở backend; chưa có một lượt browser nối trực tiếp dịch vụ thật từ approval đến mutation. Cloud/Azure đã chạy hồi quy mock/router/persistence, chưa gọi Azure thật. Luồng Live Voice đầy đủ chưa được kiểm chứng E2E trong lần sửa này. Pending trong bộ nhớ không được resume qua restart; UI cố ý hiển thị hết hiệu lực thay vì tạo lại token.
