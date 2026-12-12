# Sửa lỗi Qwen trả lại câu hỏi như câu trả lời

## Đối chiếu lỗi thật

Đã đọc riêng ba phản hồi assistant khớp câu hỏi “Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?” từ DB, không sửa lịch sử. Cả ba trả lại câu hỏi với citation. Trace của phản hồi mới nhất ghi coverage `r1: [1,2,3]` rồi kết thúc ANSWER, dù nội dung hiển thị không trả lời. Bằng chứng trước sửa: `backend/reports/question-echo/before.json`.

Nguyên nhân: validator kiểm tra định dạng, số liệu, đơn vị, nguồn và lexical support nhưng chưa kiểm tra một statement có phải câu trả lời hay chỉ là câu hỏi/yêu cầu. Câu hỏi có độ trùng từ cao với nguồn nên vẫn vượt kiểm tra. Coverage lại lấy từ JSON model trước khi lọc phát biểu, có thể ghi nhận cả statement bị bỏ hoặc không trả lời.

## Thay đổi

- `backend/app/agents/knowledge_synthesis.py`: loại exact echo sau chuẩn hóa, câu hỏi có/không dấu hỏi và yêu cầu được model chép lại; giữ các statement hợp lệ khác. Guard cũng áp dụng cho đường validate_summary dùng chung, không chỉ sửa prompt.
- Chỉ ghi coverage từ statement đã vượt validation; ghi mã `SYNTHESIS_REQUEST_ECHO` / `SYNTHESIS_QUESTION_AS_ANSWER`, ID phần thiếu và trạng thái partial. Không gắn citation cho câu hỏi bị loại, không kết thúc ANSWER khi chưa có phát biểu hợp lệ.
- Khi toàn bộ statement chỉ là câu hỏi, cho phép một lượt synthesis repair từ cùng nguồn và cùng grammar. Không retrieval/tool mới; tối đa 25 giây và đồng thời bị chặn bởi ngân sách model/context/thời gian còn lại. Repair timeout hoặc tiếp tục sai thì giữ thông báo partial xác định, không bịa câu trả lời.
- `frontend/src/pages/Chat.jsx`: phân biệt partial synthesis với lỗi thực thi tool. Không đưa nút “Bỏ qua bước gọi Tool” vào trạng thái này.
- `frontend/src/lib/chatTrace.js`: coverage partial hiển thị “Chưa đủ căn cứ”, số statement đã xác minh và phần thiếu; không ghi “Hoàn tất” như một câu trả lời hợp lệ.

Giữ các thay đổi sẵn có, RBAC, farm/device scope, approval/interlock và provenance. Không commit/push/deploy, không gọi thiết bị. Không gọi Azure/RAGAS trả phí hoặc thay ledger/cap.

## Kiểm thử

- 104 test backend đạt: synthesis, repair thành công/timeout, đúng câu hỏi trong ảnh, bỏ dấu hỏi/markdown, câu hỏi diễn đạt khác, câu trả lời thực có căn cứ, deadline, Qwen loop và Azure/shared-router mocks. XML: `backend/reports/question_echo_regression.xml`.
- 75 test frontend đạt; frontend build đạt, còn cảnh báo Vite/plugin/chunk lớn hiện có.
- Web desktop 1440 và mobile 390: Chat UI thật nhận replay của lỗi DB qua validator mới; không còn echo/citation sai, không nhầm thành lỗi tool. JSON và ảnh: `backend/reports/question-echo/web/`.
- Script `inspect_question_echo.py` chỉ đọc DB và xuất trace khớp câu hỏi. Script `verify_question_echo.py` kiểm chứng deterministic replay và gọi Qwen local từ snapshot nguồn đã lưu, không retrieval hoặc ghi DB. Lần Qwen local này hết deadline 75 giây và trả fallback `SYNTHESIS_TIMEOUT`; không xuất bản echo. Xem `backend/reports/question-echo/local-qwen.json`. Chưa xác minh một câu trả lời nội dung mới thành công qua Qwen live ở lượt này; đường repair thành công được kiểm tra bằng model mock và validator thật.

Không dùng con số nhiệt độ từ fixture để trả lời nghiệp vụ. Các nguồn đã lưu có biểu diễn OCR và ngưỡng khác nhau; sửa này không tự sửa tài liệu hoặc suy diễn thành một ngưỡng duy nhất. Nếu chưa xác minh được nội dung, UI phải thể hiện rõ giới hạn thay vì trả lại câu hỏi có citation.
