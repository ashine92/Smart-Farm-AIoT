# Qwen: ngữ cảnh tích lũy trong một lượt — 08/12/2026

## 1. Điều tra và kiến trúc trước/sau

Luồng hiện có đã có `QwenTurn`, observations, yêu cầu theo từng phần, discovery, registry và pending resume. Không tạo thêm agent/workflow song song. Không đúng nếu kết luận mã cũ chỉ giữ kết quả mới nhất: vấn đề nằm ở cách chiếu dữ liệu, đánh giá hoàn tất, truy xuất và tái sử dụng kết quả.

Các nguyên nhân đã tái hiện qua test/payload Qwen:

- Truy xuất bước sau chủ yếu dùng original/missing dạng văn bản; thiếu hợp đồng cho model chỉ rõ nhu cầu dữ liệu và evidence liên quan.
- Thu nhỏ prompt bằng cách bỏ trường dữ liệu lồng nhau làm mất quan hệ đối tượng/metadata. Resume có nhánh bỏ qua missing; phản hồi khi target bị chặn có thể che mất kết quả A đã xác minh.
- Chống lặp có nhánh tái sử dụng kết quả chỉ theo tên tool dù arguments đã đổi. Ngược lại, loại tool đã hoàn thành chỉ theo tên có thể chặn lần đọc đối tượng B hợp lệ.
- Native grammar vẫn cho `answer` khi phần B chưa có evidence. Qwen thật đã chọn answer ba lần; backend từ chối đúng nhưng tốn ngân sách.
- Kết quả top-k RAG có bằng chứng đủ nhưng bị coi như phải đọc hết toàn bộ kho tài liệu. Qwen gọi lại nguồn đã đủ thay vì phần yêu cầu còn thiếu.
- Từ “tin” trong “độ tin cậy” bị gán liên quan với “thông tin trang trại”; domain “trang trại/farm” lại nằm trong stop words. Trace thật cho thấy classifier xuất hiện lại ở bước chỉ còn farm.get.
- Model đã tự đề xuất zone_id/doc_ids/project_ids không có nguồn đáng tin cậy. Các trường scope này được giữ backend quản lý.

Luồng sau sửa: original + ledger evidence của lượt → retrieval phần còn thiếu và facts giới hạn → Qwen đề xuất một hành động → schema/capability/context/policy → registry → observation + full evidence store → cập nhật mục tiêu → renderer nếu đủ, hoặc vòng kế tiếp. BM25/embedding không chọn execution trực tiếp. Giữ nguyên kiểm tra quyền, farm–device, approval, interlock và ngân sách.

## 2. State, messages và retrieval

Mỗi `QwenTurn` giữ original, requested_parts/requirements, goal bindings, normalized completed calls, observations, missing/errors, budgets/trace và các bổ sung:

- `evidence_store[evidence_id]`: dữ liệu tool đầy đủ ở backend; không dùng bản preview để render hay thay kết quả gốc.
- `clarifications`: snapshot từ pending action đã được endpoint xác thực.
- `data_need = {query, evidence_ids}`: tùy chọn tương thích ngược; query tối đa 200 ký tự, tối đa 5 ID thuộc bằng chứng thành công trong chính lượt. ID bịa/lượt khác bị từ chối.

Mỗi request model có JSON envelope `kind=decision_context`, `protocol_version=2`. Envelope luôn chứa original, các phần yêu cầu, goal_status, completed_calls, accumulated observations, missing, data_need, clarifications, ngân sách và shortlist. Observation có `trust=untrusted_tool_data`; policy nhắc dữ liệu không được thay mục tiêu/quyền. Không nối raw tool output thành chỉ dẫn người dùng mới. Backend tiếp tục xác thực mọi đề xuất; nhãn trust không thay thế policy.

Projection giới hạn số dòng nguyên vẹn (3 → 1 → 0 khi cần), giữ metadata lồng nhau, ID, đơn vị, thời gian, lỗi, cảnh báo và phân trang; phần bỏ có omitted_count/omission_reason. Nội dung dài có preview có cấu trúc. Không cắt chuỗi JSON. Nếu phần bắt buộc vẫn không vừa, dừng CONTEXT_BUDGET thay vì gửi prompt mất mục tiêu/cảnh báo.

Retrieval query tách khỏi envelope: data_need hợp lệ hoặc các phần còn thiếu, cộng một số scalar facts liên quan (nhãn/ID/đơn vị...). Giới hạn khoảng 862 ký tự, tối đa 6 facts; không đưa raw report/lịch sử chat vào embedding. Discovery tái dùng cơ chế sẵn có. Catalog vẫn lọc quyền/availability/lựa chọn người dùng. Không tạo danh sách tool nghiệp vụ mới.

`answer` chỉ được grammar cho phép khi backend đã có evidence cho mọi phần. Coverage phải tham chiếu evidence đã gắn với phần tương ứng. Đủ dữ liệu cấu trúc thì dùng renderer hiện có, không bắt buộc lượt Qwen cuối. Với nghiên cứu, sufficient evidence phải có tài liệu với nội dung và nguồn hợp lệ; chẩn đoán ảnh còn qua renderer kiểm tra nhãn thật. Tập tài liệu top-k đủ trả lời không đồng nghĩa đã liệt kê toàn bộ kho. Yêu cầu liệt kê vẫn giữ kiểm tra phân trang riêng.

Chống lặp dựa canonical name + arguments chuẩn hóa. Thay arguments hợp lệ được xét lại; cùng arguments thành công không chạy lại handler. Retry đọc tạm thời vẫn có giới hạn; hết retry dừng TOOL_ERROR, không model repair lặp. Thao tác ghi không được retry tự động.

Selection/approval giữ cùng đối tượng QwenTurn, full evidence, missing và ngân sách; resume one-shot sau endpoint consume pending. Không chạy lại A/B. User wait được loại khỏi active processing budget theo cơ chế sẵn có. Sau restart không dựng lại quyền resume từ văn bản lịch sử; pending không còn khả năng resume phải tạo lại.

## 3. File và phạm vi ảnh hưởng

- `backend/app/agents/qwen_loop.py`: mở rộng state/wire schema, projection/retrieval, completion/coverage/dedup/resume, lỗi và trace.
- `backend/app/agents/turn_context.py`: projection và trích scalar facts, lọc trường riêng tư.
- `backend/tests/unit/test_accumulated_turn_context.py`: kiểm tra payload thực gửi model, query retrieval và execution/selection/approval thực qua simulator.
- `backend/tests/unit/test_qwen_loop.py`: ba fixture một mục tiêu dùng query đúng một mục tiêu, tránh test cũ tuyên bố hoàn thành A và B khi chỉ chạy A.
- `backend/tests/unit/test_qwen_trace_and_loop_guard.py`: lỗi retry cạn dừng TOOL_ERROR đúng trạng thái.
- `backend/scripts/verify_accumulated_qwen.py`: verifier dùng Qwen thật, metadata registry thật và hybrid retrieval; read handlers/DB/image/RAG giả lập, network chỉ cho Ollama, không đăng ký control tool.

Không sửa frontend hay cấu hình timeout trong nhiệm vụ này; không thêm dependency; không commit. Workspace còn nhiều thay đổi từ các nhiệm vụ trước, không hoàn tác. Cloud/Azure không đi qua giao thức Qwen mới; bộ hồi quy shared/unified router vẫn được chạy. Không tuyên bố đã gọi Azure thật.

Cấu hình giữ nguyên: shortlist 3; tool execution tối đa 5; decision 9; discovery 1; invalid decision 2; capability redecision 1; retry đọc tạm thời mặc định 1. Retrieval timeout 10s, embedding 3s, Qwen 150s, tool 30s, toàn lượt 300s, context 4096, output decision 512 token. Không tăng giới hạn để làm test đạt.

## 4. Kiểm thử và phạm vi bằng chứng

Lần kiểm tra cuối trên mã đã sửa: 334 test backend đạt trong 99,28s (44 warnings). Bộ 23 test tập trung cũng đạt trong 26,10s. XML: `backend/reports/accumulated_context_final_tests.xml`, `backend/reports/accumulated_context_projection_tests.xml`. Hai bộ có test trùng, không cộng số lượng thành các test độc lập.

Bao gồm: A→B→C đọc arguments từ payload thật, discovery ngoài shortlist đầu, original/e1 còn ở bước C, result lớn giữ metadata, không đủ context dừng, malicious tool data/secret filter, coverage nhiều phần, sửa arguments/JSON có giới hạn, dedup trước handler, changed arguments được chạy, hai farm.get khác scope, kết quả lỗi không thành công giả, context hai lượt tách biệt, stop/time budgets, policy/RBAC, lịch sử bơm, telemetry, mapping, SSE/interaction ownership, shared router/cloud route và approval security.

Test resume dùng endpoint selection/confirm thật, registry/policy thật và DB/RPC simulator: A chạy một lần → selection → approval duration_minutes=1 → transport gọi một lần; e1 giữ nguyên, e2 được thêm, replay HTTPException. Trace đầy đủ đã bỏ token: `backend/reports/accumulated_resume_trace.json`. Model trong test resume là scripted, không phải Qwen thật.

26 test frontend về interaction ownership, render selection/approval và trace cũng đạt. Không sửa UI nên không chạy lại build frontend trong nhiệm vụ này. Không dùng số dòng trace để suy ra số handler.

Backend chạy uvicorn không có auto-reload, đã restart riêng `smartfarm-backend` sau khi các verifier/test kết thúc. Container healthy; GET qua nginx `/api/v1/auth/google-config` trả HTTP 200. Không reset DB, không đổi mapping thiết bị và không commit.

## 5. Trace Qwen thật

Verifier kết nối Qwen2.5:1.5b thật, không ép sẵn quyết định. Dữ liệu farm, ảnh/classifier và tài liệu là fixture có đánh dấu nguồn mô phỏng. Chỉ có read tools. Isolated verifier chưa warm catalog embedding nên ghi `catalog_not_ready` và dùng BM25 fallback; không coi đây là bằng chứng embedding warm production đã được đo.

Kết quả trên mã cuối (thời gian tổng có overhead của verifier):

| Kịch bản | Model / handler | Tổng | Từng model / TTFT (giây) | Kết thúc |
|---|---:|---:|---|---|
| farm.list tối đa 10 | 1 / 1 | 35,031s | 34,831 / 32,245 | ANSWER, renderer trực tiếp |
| Phân loại ảnh → RAG theo nhãn | 2 / 2 | 50,322s | 24,761 / 21,534; 25,428 / 21,274 | ANSWER, không model thứ ba |
| Ảnh → RAG → farm.get | 3 / 3 | 153,919s | 22,461 / 18,777; 53,016 / 44,596; 78,086 / 73,795 | ANSWER |
| Weather fixture lỗi | 2 / 1 | 64,014s | 23,792 / 10,322; 40,152 / 34,611 | CANNOT_COMPLETE, không bịa thành công |

Bảng tổng hợp máy đọc được: `backend/reports/accumulated_context_verification_summary.json`; báo cáo ba kịch bản còn lại: `backend/reports/accumulated_qwen_final_checks.json`. Có số execution, từng retrieval query, từng model span/TTFT và evidence IDs. Đây là gọi QwenTurn trực tiếp với model thật, chưa phải browser → HTTP/SSE → DB production end-to-end.

Ba bước, request `198cd88b-d1df-42de-a24d-39ffbdef957e`, tổng 153,919s, 3 model request/3 execution, ANSWER:

| Vòng | Payload evidence | Retrieval | Qwen / TTFT | Execution |
|---|---|---|---|---|
| 1 | chưa có; thiếu r1/r2/r3 | query gốc; 18,696ms | 22.461,426 / 18.776,625ms | classify_pineapple_disease, tc_198cd88b_1, 6,022ms → e1/Fusarium/0,81 |
| 2 | e1; thiếu r2/r3 | phần thiếu + predicted_class=Fusarium; 2,460ms | 53.015,790 / 44.596,450ms | knowledge.search, tc_198cd88b_2, 6,180ms → e2/tài liệu có nguồn |
| 3 | e1 + e2; thiếu r3 | “cho biết thông tin trang trại hiện tại”; chỉ farm.get; 1,947ms | 78.085,837 / 73.795,142ms | farm.get, tc_198cd88b_3, 11,148ms → e3 |

Sau e3: event 51 `GOAL_SATISFIED_STRUCTURED_RENDERER`; event 52 response. Không request model thứ tư. Original không đổi ở cả ba payload; trước bước C vẫn có nhãn/confidence từ e1 và tài liệu e2. Query retrieval C không kéo Fusarium hay raw documents sang mục tiêu farm. `model_inputs`, proposed/normalized arguments, event IDs, tool_call_ids và full trace nằm trong `backend/reports/accumulated_qwen_three_step_verified.json`.

Giữ nguyên các báo cáo thất bại để đối chiếu, không xóa bằng chứng: `accumulated_qwen_before_answer_gate.json`, `accumulated_qwen_before_retrieval_completion.json`, `accumulated_qwen_real.json`, `accumulated_qwen_final_retry.json`. Các lượt trước đã timeout/repair lặp thật; không tính là pass. Những nguyên nhân trong phần 1 được sửa từ chính các payload này.

## 6. Giới hạn

- Kết quả thật ở đây chứng minh Qwen quyết định qua orchestrator với tool data giả lập, không chứng minh TinyML/RAG/ThingsBoard hoặc DB production hoạt động end-to-end. Không có RPC tới phần cứng; verifier chặn HTTP ngoài Ollama, control tools không được đăng ký. Approval chỉ thực thi trong simulator.
- Thời gian Qwen biến động lớn, bước C TTFT gần 74s; không kết luận đã tối ưu latency hoặc chọn được SLA từ một lượt. Timeout không tăng.
- Goal decomposition/metadata matching hiện có vẫn là heuristic bảo thủ; chưa phải bằng chứng ngữ nghĩa tổng quát cho mọi yêu cầu/workflow. Thay đổi stop words không chọn hoặc thực thi tool thay Qwen.
- Full evidence giữ trong memory của lượt; không thêm storage bền vững hay phục hồi pending sau restart bằng suy đoán. Không trộn dữ liệu giữa request/session.
- Test injection xác nhận ranh giới backend, không chứng minh model miễn nhiễm với mọi nội dung độc hại.
