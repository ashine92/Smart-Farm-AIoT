# Backend chọn top-1 khi retrieval là HYBRID_RRF

Theo yêu cầu mới, shortlist vẫn được tạo từ catalog khả dụng/quyền, lọc capability và hợp nhất ranking BM25/embedding bằng RRF. Khi metadata là `hybrid_rrf`, backend khóa tool đứng đầu; LLM không được chọn tool khác hoặc bỏ qua lựa chọn đó để chọn answer.

Tool không có tham số model cần điền đi thẳng vào validation/resolution/execution. Tool còn tham số chỉ gửi một schema của tool đã khóa và yêu cầu JSON `{arguments, needs_clarification, clarification}`. JSON chứa `tool_name`/`action` đổi tool bị chặn. Có thể biểu diễn thiếu tham số bằng clarification thay vì buộc model bịa giá trị. Schema gốc đầy đủ vẫn được backend kiểm tra trước thực thi.

Giữ nguyên selection, quyền, farm/device scope, approval, interlock, provenance, giới hạn lượt và chống lặp. Top-1 không phải quyền được ghi hay điều khiển phần cứng. Khi đủ evidence đã xác minh, backend hoàn tất/synthesis theo luồng hiện có; không thực thi lại top-1 đã đáp ứng. Thiếu prerequisite của top-1 thì dừng rõ phần thiếu, không tự chọn tool thứ hai để vượt validation. Argument repair không được ghi đè thứ hạng hybrid hiện tại. Nhánh BM25 giữ quyết định model hiện có.

Áp dụng cho ModelTurn dùng chung Azure/Qwen. Model có thể vẫn chạy để điền tham số hoặc tổng hợp evidence; không chạy để lựa chọn giữa các tool của shortlist hybrid.

Trace có `check=retrieval_top1`, `rank=1`, `selection_source=backend`, `llm_tool_selection=false`, và `reason=HYBRID_RRF_TOP1`. UI phân biệt “Backend chọn top-1 HYBRID_RRF” với model chỉ “Điền tham số cho công cụ do backend chọn”.

Mã: `backend/app/agents/qwen_loop.py`, `frontend/src/lib/chatTrace.js`. Test mới: `test_hybrid_top1_execution.py`, `hybridTop1Trace.test.mjs`.

Đã đạt 115 bài backend (Azure/Qwen, hybrid search và operational approval) trong `backend/reports/hybrid_top1_execution.xml`, 11 bài frontend và frontend build. Bộ test bơm chỉ dùng simulator, xác minh top-1 vẫn tạo approval và không gửi RPC trước xác nhận. Không gọi Azure trả phí.

Trước khi nạp backend, ledger được kiểm tra chỉ đọc: bốn chu kỳ COMPLETED, không có lịch chờ. Script `verify_hybrid_top1_api.py` chuẩn bị kiểm tra câu đọc hồ sơ farm qua API đang chạy, với hai tool được chọn `farm.get`/`farm.list`, không thay provider hoặc gửi RPC. Kết quả runtime lưu riêng `backend/reports/hybrid_top1_running_api.json` sau khi kiểm tra hoàn tất.

Đã restart backend cục bộ, health healthy và chờ log hoàn tất warm-up embedding. API thật trả HTTP 200, shortlist `[farm.get,farm.list]` với `hybrid_rrf`. Backend chọn `farm.get` rank 1, thực thi đúng một lần; không có model request mục đích decision/arguments. Model chỉ được gọi ở finalization. Kiểm chứng trực tiếp các điều kiện này từ evidence runtime đã đạt. Farm thử nghiệm có `area_m2=null`, do đó kết thúc `ANSWER_PARTIAL`, không tự bịa diện tích để báo đủ dữ liệu.
