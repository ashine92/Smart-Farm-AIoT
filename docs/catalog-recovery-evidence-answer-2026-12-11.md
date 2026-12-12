# Lượt e3977a30: nguồn Web chung, Qwen echo/rỗng, catalog recovery lỗi

Đã đọc đúng trace `tc_e3977a30_1` từ ChatMessage trong DB, không gọi model/tool hoặc điều khiển thiết bị khi đọc. Diagnostic: `backend/reports/reported-synthesis-case.json`.

## Kết luận từ evidence thật

`web.search` trả thành công 1 bản ghi từ Chi cục Trồng trọt và BVTV Nghệ An về bảo vệ cây trồng khi nắng nóng kéo dài. Snippet chỉ nêu tác động chung của nhiệt độ cao lên thoát hơi nước, quang hợp và phát triển quả. **Snippet không có số °C hoặc ngưỡng riêng cho cây dứa.** Một bản ghi và “đã đọc hết trang kết quả” không đồng nghĩa đã có đủ nội dung trả lời câu hỏi định lượng.

Qwen lần đầu bị chặn bởi `SYNTHESIS_REQUEST_ECHO`; repair trả phần statements rỗng. Validation đúng khi giữ 0 phát biểu đã xác minh và thiếu r1. Nhánh recovery tiếp theo không tải được catalog, nên không có nguồn bổ sung. Đây không phải lỗi DUPLICATE_CALL/REPEATED_FAILED_CALL của các lượt trước.

## Sửa hành vi

- Giữ nguyên validator chống echo, số liệu/đơn vị không có nguồn, citation và coverage. Không sinh một ngưỡng nhiệt độ để lấp chỗ thiếu.
- Khi cả synthesis/repair chưa có phát biểu hợp lệ nhưng còn nguồn liên quan, renderer có thể hiển thị **đoạn trích có gắn nguồn**, tối đa 25 từ cho mỗi nguồn và tối đa hai nguồn. Chỉ dùng body/snippet, không dùng tiêu đề câu hỏi, không lấy nguồn không liên quan hoặc HTML/link chưa kiểm tra.
- Đoạn trích vẫn qua `validate_summary`; nó không được tính là đã đáp ứng r1 và không làm mất missing_parts. Phần dẫn nói rõ đây là thông tin đối chiếu, chưa chứng minh đầy đủ các ý được hỏi.
- Nếu catalog recovery không dùng được, giữ phần đã có và kết thúc `ANSWER_PARTIAL` thay vì chỉ hiện “chưa có bằng chứng”. Không dùng catalog cũ để vượt kiểm tra availability/RBAC; không gọi thêm tool ngoài quyền.
- Trace vẫn có lỗi catalog và coverage thiếu. Response có `answer_from_evidence=true`; UI hiển thị câu trả lời kèm giới hạn và không lấy lỗi recovery để dựng thẻ lỗi toàn lượt.

Mã sửa: `backend/app/agents/knowledge_synthesis.py`, `backend/app/agents/qwen_loop.py`, `frontend/src/lib/chatTrace.js`.

Không tăng timeout hoặc ngân sách; không reset ledger và không gọi Azure trả phí. Không thay cách xác minh availability trong catalog. Log backend được đọc theo bộ lọc lỗi catalog/pool nhưng không có dòng phù hợp ở cửa sổ đọc, nên chưa khẳng định nguyên nhân hạ tầng DB làm catalog không dùng được ở thời điểm trace cũ.

## Kiểm tra

- 99 bài backend đạt: `backend/reports/catalog_recovery_answer.xml`, gồm hồi quy Azure/Qwen và test tái hiện đúng chuỗi `e1 chung → model echo → repair [] → CatalogUnavailableError`.
- Test tái hiện xác minh chỉ một lần gọi web.search, giữ e1/citation, không có ngưỡng 35/°C tự sinh, vẫn thiếu r1, nhưng response có nội dung đối chiếu và trạng thái partial. Không chuyển source excerpts thành coverage hoàn tất.
- 19 bài frontend đạt; kiểm tra partial answer sau lỗi dịch vụ không bị coi là lỗi toàn lượt, trong khi lỗi policy vẫn hiển thị đúng.
- Frontend build thành công; chỉ có cảnh báo chunk/deprecation hiện hữu.

Mã chưa được tự restart/deploy vào backend đang phục vụ phiên dùng chung. Việc xác minh Web của phiên API đang chạy cần mã mới được nạp. Trước khi cân nhắc restart, ledger bơm được kiểm tra chỉ đọc: ba bản ghi COMPLETED, không có lịch chờ ở thời điểm đọc. Không gửi RPC bơm ở lần sửa này.
