# Dừng ngay ở DUPLICATE_CALL đầu tiên

Theo yêu cầu mới, `QwenTurn` không còn chờ hai duplicate liên tiếp. Khi proposal trùng bị chặn lần đầu:

1. Xóa trạng thái repair và proposal trước đó.
2. Ghi trace `DUPLICATE_CALL`, `recovery=finalize`, `tool_access=false`.
3. Thoát ngay vòng chọn/gọi tool. Không thử tool khác để sửa duplicate.
4. Chuyển sang finalization hiện có bằng evidence đã tích lũy. Với knowledge/Web, Qwen tổng hợp và validation nguồn; đủ nguồn mới phát `ANSWER`. Không mở vòng tìm thêm nguồn từ nhánh duplicate.
5. Thiếu nguồn, model lỗi hoặc hết ngân sách thì trả phần đã xác minh/phần còn thiếu bằng renderer; không bịa kết quả hoặc tăng timeout.

Không đổi fingerprint, scope, quyền, approval hoặc ngân sách. Shortcut tái dùng evidence đã đáp ứng đầy đủ vẫn kết thúc acquisition ngay mà không gọi lại tool.

Mã sửa: `backend/app/agents/qwen_loop.py`. Test cập nhật ở `test_duplicate_web_finalization.py`, `test_synthesis_recovery_flow.py`, `test_qwen_loop.py`. Bài Web kiểm tra số decision là 2 (lần lấy dữ liệu và proposal duplicate đầu tiên), chỉ một lần thực thi tool, một trace duplicate; vẫn kiểm tra model lỗi và phần nghiệp vụ chưa đủ không được báo ANSWER.

Hồi quy được ghi tại `backend/reports/first_duplicate_finalization.xml`. Không gửi lệnh bơm hoặc restart/deploy trong lần sửa này.
