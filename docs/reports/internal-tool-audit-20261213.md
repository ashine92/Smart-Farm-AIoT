# Internal tool audit — chưa hoàn tất kiểm chứng hành vi

## Phạm vi đã thực hiện

GET catalog đầy đủ hai trang: 127 records, 29 INTERNAL. Source registry có 28 internal handler; `document.find` còn trong DB nhưng agent_available=false, NOT_IN_ACTIVE_CATALOG, không có active handler. Không tự xóa DB để che khác biệt. Kiểm kê schema, signature, quyền, confirmation, side effect, alias và availability tại `backend/reports/internal-tools-20261213/tool-inventory.json` và `live-catalog.json`. Không gọi handler có side effect để thử. Chưa kiểm chứng đầy đủ mọi nhánh quyền/scope/idempotence của tất cả 28 tool.

Startup attestation xác nhận wrapper full evidence đã nạp, hash registry khớp. Các sửa source mới của lượt audit chưa được deploy/restart; không dùng runtime cũ để tuyên bố đã kiểm chứng sửa mới trên dữ liệu thật.

## Sửa có bằng chứng

1. History: draft AG37/61 dùng “kênh ...”, parser cũ chỉ nhận channel_id; lượt tiếp theo mất channel. `read_context.py` thêm parser và kế thừa channel chỉ khi cùng target hợp lệ; đổi target không kế thừa. `qwen_loop.py` giữ channel kế thừa, dùng parser chung cho history. Không xóa channel/time khỏi metric. Regression có explicit wrong channel, đổi target và hai cú pháp channel.
2. Source document visibility: test tái hiện visitor đọc draft ở content/PDF endpoint. `document_scope.py` thêm document_visible: inactive bị chặn; admin/uploader được đọc tài liệu của phạm vi quản lý; người đọc khác chỉ approved+published, không superseded. `document_tool.py` và ba GET content/PDF/metadata dùng cùng kiểm tra. Không thay filter benchmark để đưa tài liệu chưa phát hành vào retrieval.

## Test và vấn đề còn mở

- Regression agent/evidence/probe/scoring: 75 passed (`regression.xml`).
- Bổ sung suite behavior: 93 passed, 7 failed, 1 collection error (`tool-behavior-with-collection-errors.xml`). Không đổi expected để làm xanh.
- Sau sửa visibility: 31 passed (`security-regression.xml`), gồm test source-link thất bại trước đó. Đây là bộ test có phần giao với bộ 75; không cộng thành số test duy nhất.
- Chưa giải quyết: thiếu chunk provenance/version; report không kế thừa đủ used sources; get_document_content chưa hỗ trợ expected_version; weather cache contract test lỗi TaskGroup khi mạng bị chặn; hai test sửa tổng hợp RAG bị SYNTHESIS_FAILED; test_chat_tool_listing import CatalogUnavailableError không tồn tại. Không kết luận tất cả là lỗi runtime trước khi phân biệt fixture/contract lệch phiên bản.
- Chưa xử lý legacy DB document.find ngoài active registry; nó hiện đã bị chặn, cần người quản trị quyết định migration/retire.

## Đánh giá agent

Không freeze reference chưa được duyệt. Chưa capture mới ca nào. AG56–58 invocation/form count và AG37/61 timestamp/channel vẫn cần review nguồn độc lập. Không lấy actual làm oracle. AG38R giữ riêng, không thay AG38 gốc để so điểm.

Chỉ AG50 có frozen reference đã được user/operator duyệt và capture full evidence hợp lệ. Đã gọi scorer chính thức với GPT-5-mini Azure/RAGAS0.4.3, ledger/pricing/cap hiện có và RAGAS_JUDGE_429_RETRIES=0. Cả bốn metric dùng cache hợp lệ: TA0.75, TCA1, TCF1=1, AGA1; **không có request Azure mới**, usage/cost tăng thêm=0. Không diễn giải đây là capture mới hoặc cải thiện agent. Usage trả phí trước đó vẫn ở original score artifact, không tính lại thành charge mới.

Report đủ65 ca gốc, 64 ca BLOCKED/null và một AG50 scored từ locked capture; AG38R tách riêng. Trung bình chỉ trên score hợp lệ, coverage toàn bộ1/65; control1/13, các nhóm khác0/tổng nhóm. Bảng usage phân biệt NOT_RUN với zero của cache. Tổng cost nhóm lặp theo dòng metric được gắn chú thích không cộng trùng. Không xuất canonical metric khi mapping chưa duyệt.

## Điều kiện để tiếp tục

Người dùng đã chuyển token mới; GET auth/me200, không lưu credential vào profile. Chờ user review từng nhóm reference trước freeze. Bảng Review trong Excel có query/reference/notes; cần bind inventory/đầu vào thật và review cụ thể, không phê duyệt hàng loạt mặc định. Sau khi xử lý các lỗi còn lại và deploy source, tạo run mới cho ca đủ điều kiện; mọi ca điều khiển tiếp tục dừng ở UI và cần người vận hành. Không tự bật bơm tạo tiền điều kiện, không tự retry API/RPC/judge.

JSON/Excel hiện là **báo cáo tiến độ có blocker**, không phải kết quả hoàn tất đánh giá lại65 ca. Không có kết luận so sánh trước/sau hợp lệ cho toàn bộ agent.
