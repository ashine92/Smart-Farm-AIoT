# Sửa điều khiển chủ động, GPS và tổng hợp sau duplicate

**Cập nhật theo yêu cầu tiếp theo:** đã bỏ ghi `pump_command_requested` lên ThingsBoard. Backend chỉ gửi RPC đã phê duyệt; telemetry `pump` (0/1) do thiết bị phản hồi. Mô tả và evidence lần thử bên dưới là lịch sử trước thay đổi này. Không tự xóa key/dữ liệu cũ trên ThingsBoard.

Ngày kiểm tra: 11/12/2026. Thay đổi cục bộ; không commit, push, triển khai hoặc đổi provider. Giữ các thay đổi đang có trong workspace.

## Nguyên nhân và thay đổi

| Lỗi trước sửa | Nguyên nhân | Kết quả sau sửa |
|---|---|---|
| Bật thủ công bị chặn khi thiếu độ ẩm đất | Dashboard và MCP dùng cùng chế độ fail-closed như tưới tự động | Thêm chế độ yêu cầu chủ động tại các entry point có RBAC/approval. Dữ liệu thiếu thành cảnh báo; tự động vẫn fail-closed. Dữ liệu sai, quá ẩm/mưa lớn, scope và mapping vẫn chặn. |
| DATA không bật được dù chỉ yêu cầu bật/tắt | Parser tự thêm thời lượng 5 giây vào thiết bị không có timer | Chỉ mặc định 5 giây sau khi mapping xác nhận có timed control; DATA cho phép bật không thời lượng với xác nhận. Thời lượng được yêu cầu rõ vẫn bị chặn nếu thiết bị không hỗ trợ. |
| Một nguồn lỗi làm mất giá trị an toàn của nguồn khác | `try` chung trả cả soil/weather về `None` | Đọc và xử lý lỗi độc lập; thời tiết lỗi không được xóa số đo đất quá ẩm đã có. |
| `EVALUATION_TOOL_LIMIT` trong hội thoại thường | Cờ evaluation toàn cục áp cap 5 tool vào toàn bộ đời hội thoại, kể cả resume | Business-tool cap chỉ dùng cho case được harness tin cậy đánh dấu `_evaluation_case_key`. Marker là private, không nhận từ JSON của người dùng; giữ qua selection/approval/resume. Không reset ledger. |
| Lý do GPS bị đưa vào địa chỉ | Model đưa “Kiểm thử GPS” vào `location_name` | Backend chỉ nhận thay địa chỉ khi câu hiện tại nói rõ; ẩn field này khỏi schema model. Tọa độ/lý do vẫn giữ nguyên, preview dùng tên farm từ DB và vẫn yêu cầu approval. |
| Tổng hợp xong vẫn báo duplicate/chưa hoàn thành | Mã kết thúc acquisition ghi đè kết quả tổng hợp đã validation | Sau hai duplicate, không gọi lại tool. Tổng hợp bằng evidence đang có; chỉ ANSWER nếu validation đủ và không còn phần nghiệp vụ bắt buộc thiếu. Giữ lỗi policy/target. |
| Thêm một lượt model 25 giây vô ích sau synthesis | Generic finalization chỉ đối chiếu evidence IDs tiếp tục chạy sau khi đã thử tổng hợp tri thức | Không chạy thêm generic finalizer khi synthesis tri thức đã được thử. Lỗi model không mở lại vòng tool vô hạn. |

## Phạm vi mã

- `backend/app/guardrails/iot_safety_interlock.py`: phân biệt thủ công và tự động.
- `backend/app/services/device_command_service.py`, `backend/app/mcp/core/tool_registry.py`, `backend/app/mcp/tools/database_tool.py`: entry point, nguồn an toàn độc lập, cảnh báo và giữ approval.
- `backend/app/mcp/core/context.py`, `backend/app/core/action_confirmation.py`, `backend/app/api/v1/chat.py`: private evaluation marker và vòng đời pending/resume; thời lượng optional.
- `backend/app/agents/operational_requests.py`, `backend/app/agents/qwen_loop.py`, `backend/app/mcp/tools/farm_tool.py`: tham số GPS, thời lượng dựa trên mapping và finalization sau duplicate.
- `frontend/src/components/ChatInteractionCard.jsx`, `frontend/src/lib/pumpControl.js`: hiển thị cảnh báo, xác nhận không timer, đổi tham số tạo preview mới.
- Hướng dẫn người dùng: `docs/user-guide.md`; giải thích FAO-56: `docs/fao56-irrigation-explained.md`.

## Ngân sách và timeout

Không tăng timeout để sửa lỗi. Runtime đã đọc: tổng lượt 300 giây, model selection 300 giây, tool 30 giây, reserve finalization 30 giây, generic finalization 25 giây, evaluation budget đang bật. Giữ giới hạn tool/decision của orchestrator. Sửa này bỏ lượt finalizer thừa, không nới deadline.

Không gọi Azure/RAGAS trả phí ở lần xác minh này. `BudgetTransport`, ledger tài chính, mục tiêu 10 USD và hard cap 20 USD giữ nguyên. Không reset ledger/counter có sẵn. Khi chạy evaluation có giới hạn business tool, harness phải gán server-private `ctx._evaluation_case_key` trước gọi tool; không dùng field JSON của chat làm quyền gắn case.

## Kiểm tra bơm thật được người dùng cho phép

Thiết bị DATA, farm Nông trại Dứa HCM (`11497658-c7a1-43a8-a1f2-a973af70537a`), device `fec0288c-d709-4eaf-a3b1-5d268db1a8de`, ThingsBoard `acf22440-d448-11f1-bab1-0dcd09e3d48b`, kênh `pump`, RPC `setValue`. Mapping không có timed control.

Script `backend/scripts/verify_data_manual_pump_live.py` mặc định chỉ đọc; `--execute` mới ON, qua approval và safety service bình thường, sau đó OFF riêng trong `finally`. Không đổi mapping, không giả timer, không ghi telemetry `pump` thay thiết bị. Ý định lệnh được ghi riêng `pump_command_requested`.

Lượt 1: ThingsBoard nhận ON/OFF nhưng tại thời điểm đọc chưa có mẫu pump mới nên chưa xác minh chuyển trạng thái. Lượt 2 được người dùng yêu cầu thêm và đối chiếu bằng telemetry thật:

| Sự kiện | Giờ Việt Nam, 11/12/2026 |
|---|---|
| Yêu cầu ON | 10:02:42.167 |
| Thiết bị gửi `pump=1` | 10:02:43.543 |
| Yêu cầu OFF riêng | 10:02:48.978 |
| Thiết bị gửi `pump=0` | 10:02:50.260 |

Người dùng xác nhận trên lịch sử ThingsBoard: **“Có, thấy pump 1 rồi 0”**. Đây là xác nhận telemetry từ thiết bị và đối chiếu người dùng; không phải đo lưu lượng hay chứng minh nước đã tới cây. Không bảo đảm thiết bị tự dừng; lần thử dùng hai lệnh riêng. Evidence lần 2: `backend/reports/data_manual_pump_live.json`.

## Kiểm thử và giới hạn

- Backend: `manual_control_regression.xml` ghi 81 bài đạt, gồm manual thiếu sensor, approval/replay, refresh interlock, lỗi thời tiết giữ khóa quá ẩm, GPS, evaluation ledger và duplicate synthesis.
- Hồi quy Qwen/Azure riêng: 93 bài đạt ở lượt kiểm tra trước bước bổ sung guard cho phần nghiệp vụ chưa đáp ứng; lượt sau guard có 59 bài đạt, ghi riêng `manual_control_finalization.xml`. Kiểm tra riêng bổ sung bảo đảm knowledge đã đủ không được che phần cảnh báo nghiệp vụ còn thiếu.
- Frontend: 11 bài Node đạt; `npm run build` thành công, có cảnh báo chunk lớn/deprecation hiện hữu.
- Chrome thật, viewport 1440/390: xác nhận không timer, cảnh báo thiếu sensor, sửa thời lượng yêu cầu preview mới, không countdown giả. Evidence: `backend/reports/manual-control-web/results.json` và ảnh preview.
- Chạy thật Qwen qua Web: model chọn đúng `web.search`, args `{query:"Vật lý là gì?",max_results:5,official_only:true}`. Provider trả `status:no_results`, không phải lỗi HTTP/kết nối; không có nguồn hợp lệ. Kết thúc `SYNTHESIS_PARTIAL`, không phát ANSWER sai. Trace có hai lượt model thực tế (~97,64 và 61,53 giây), tổng lượt ~166 giây. Kết quả `backend/reports/manual-control-web/qwen-live.json`. Nhánh có nguồn thành công rồi duplicate đạt kiểm thử scripted, chưa xác minh end-to-end bằng nguồn Web thật ở lần này. UI hiện gom `no_results` vào trạng thái tool error; phân biệt chi tiết được giữ trong output_data của trace.
- Chưa thực hiện ghi GPS thật; chỉ kiểm thử approval/payload và bảo toàn địa chỉ. Không kiểm chứng timer phần cứng vì mapping DATA không hỗ trợ.
- Không restart container backend đang phục vụ phiên làm việc khác. Xác minh mã backend mới qua ASGI worker/service cùng workspace và DB, có auth/RBAC thật. Backend đang chạy dùng uvicorn không `--reload`; cần khởi động lại theo quy trình vận hành khi đưa mã mới vào phiên API đó.
