# REPEATED_FAILED_CALL kết thúc bằng câu trả lời từ evidence

Trước sửa, vòng tool đã dừng đúng nhưng trạng thái acquisition ghi đè kết quả tổng hợp. Khi một phần nguồn còn thiếu, response giữ `REPEATED_FAILED_CALL`, UI hiện “Chưa hoàn tất” và tiếp tục lấy bất kỳ bước tool lỗi nào trước đó để dựng thẻ “Sự cố thực thi”, dù đã có nội dung trả lời.

Hiện tại:

- Chặn fingerprint lỗi lặp, xóa repair và chuyển thẳng sang finalization không có tool. Không tìm thêm nguồn hoặc mở vòng repair từ nhánh này.
- Tổng hợp từ nguồn trước đó qua Qwen/synthesis validator hiện có. Đủ căn cứ trả `ANSWER`; nội dung còn giới hạn trả `ANSWER_PARTIAL`, response status `partial`, kèm phần chưa xác minh. Không gắn thành công cho tool đã lỗi hoặc dữ liệu chưa có.
- `acquisition_stop=REPEATED_FAILED_CALL` và lỗi nguồn vẫn trong trace. UI hiển thị “Đã trả lời kèm giới hạn”, không dựng thẻ lỗi toàn lượt từ lỗi nguồn đã được xử lý. Không thay trạng thái error của bước tool.
- Giữ deadline, ngân sách model, quyền/scope, provenance và validator. Model lỗi/hết ngân sách dùng renderer hiện có để giữ dữ liệu đã xác minh; không bịa thông tin.

Mã: `backend/app/agents/qwen_loop.py`, `frontend/src/lib/chatTrace.js`, `frontend/src/lib/irrigationAnalysis.js`, `frontend/src/pages/Chat.jsx`.

Kiểm thử mới: nguồn nội bộ hợp lệ rồi web thất bại/repeated, synthesis hợp lệ/thiếu nội dung/sai JSON, không có evidence thành công, UI giữ lỗi tool trong trace nhưng không báo lỗi toàn bộ câu trả lời. Hồi quy ghi ở `backend/reports/repeated_failure_answer.xml`; frontend có `recoveredAnswer.test.mjs` và kiểm tra render `ProcessingProgress`.

Thay đổi cục bộ, chưa restart/deploy backend. Không gửi lệnh bơm hay gọi Azure trả phí ở lần sửa này.
