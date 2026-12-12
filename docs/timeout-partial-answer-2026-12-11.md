# Trả lời từ bằng chứng khi hết thời gian điều phối

## Nguyên nhân và thay đổi

Nhánh TIMEOUT đã có lối finalization, nhưng khi tổng hợp chưa đủ coverage hoặc model tổng hợp lỗi, trạng thái kết thúc vẫn giữ TIMEOUT. Bằng chứng đã truy xuất vì vậy chưa được phát hành thành câu trả lời kèm giới hạn. Nhánh tổng hợp tài liệu còn có thể mất phần trích nguồn dự phòng khi model timeout.

Sau TIMEOUT hoặc ORCHESTRATION_BUDGET, lượt chuyển sang finalization không có quyền gọi tool, xóa repair/decision cũ và không mở vòng bổ sung nguồn. LLM dùng bằng chứng tích lũy để tổng hợp; câu trả lời chỉ nhận ANSWER khi vượt kiểm tra nguồn và coverage. Nếu chưa đủ, phát hành ANSWER_PARTIAL, nêu phần thiếu và việc truy xuất đã dừng vì hết thời gian. Trace vẫn lưu acquisition_stop và lỗi timeout gốc.

Nếu hết ngân sách hoặc model tổng hợp lỗi/timeout, dùng renderer hiện có và trích nguồn có kiểm tra, không bịa dữ liệu hoặc nâng coverage từ trích đoạn. Không có bằng chứng hợp lệ thì giữ trạng thái lỗi; người dùng hủy vẫn là USER_STOP và không khởi chạy model mới.

## Ngân sách và quyền

Không tăng timeout, không reset ngân sách hoặc ledger. Cấu hình hiện có: tổng lượt mặc định 300 giây; dành trước tối đa 30 giây (không quá 20% ngân sách lượt) cho finalization; mỗi lời gọi finalization tối đa 25 giây và luôn bị giới hạn bởi thời gian tổng còn lại. Giới hạn số lần gọi model vẫn áp dụng, sửa câu trả lời tối đa một lần. Khi hết toàn bộ thời gian, không gọi thêm model/tool.

Giữ nguyên RBAC, farm/device scope, approval, interlock, fingerprint và provenance. Không gửi lệnh bơm, không gọi Azure trả phí trong kiểm thử này.

## File và kiểm chứng

- Backend: `backend/app/agents/qwen_loop.py`, `backend/app/agents/knowledge_synthesis.py`.
- UI: `frontend/src/lib/chatTrace.js` phân biệt câu trả lời đã phục hồi với lỗi cuối lượt; không xóa lỗi timeout trong trace.
- Test mới: `backend/tests/unit/test_timeout_partial_answer.py`; cập nhật `test_knowledge_synthesis.py` và `frontend/tests/recoveredAnswer.test.mjs`.
- Backend: 115/115 đạt, report `backend/reports/timeout_partial_answer.xml`, gồm Qwen/Azure mock, A→B tích lũy, timeout acquisition/model, hết deadline, cancel, không gọi lại tool.
- Frontend: 20/20 đạt trong `recoveredAnswer`, `irrigationAnalysis`, `chatTrace`; `npm run build` thành công. Còn cảnh báo Vite deprecation và bundle lớn.

Chỉ bàn giao mã ở lượt này, chưa restart backend dùng chung. Chưa kiểm chứng TIMEOUT bằng Qwen thật qua Web; bộ kiểm thử dùng model giả lập để tái hiện timeout có kiểm soát.
