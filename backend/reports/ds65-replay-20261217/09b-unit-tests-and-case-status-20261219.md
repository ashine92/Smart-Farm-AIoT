# Test đơn vị đang lỗi và trạng thái từng case DS65 (2026-12-19)

## 1. 82 test lỗi "có sẵn" là gì

Bộ `tests/unit` hiện có 1164 test. Kết quả trên code đang làm việc: 1066 passed, **82 failed**, 12 skipped và **3 lỗi collection** (file test không nạp được).

Để xác nhận đây là lỗi có sẵn, tôi chạy cùng bộ test trên bản sao commit gần nhất `721aae7` (HEAD; giải nén vào `/tmp/headrepo`, không đụng vào thư mục làm việc). Kết quả:
* HEAD: 972 test, 82 failed, 3 errors.
* **Danh sách test lỗi trùng khớp hoàn toàn**: 0 test chỉ lỗi ở bản đang làm việc, 0 test chỉ lỗi ở HEAD.
* Vậy 82 lỗi này có từ trước giai đoạn sửa agent. Các thay đổi của giai đoạn 3 không thêm lỗi mới và cũng không sửa lỗi nào trong số đó.
* Số test tăng từ 972 lên 1164 vì giai đoạn 3 có thêm test mới, và tất cả test mới đều pass.

Phân loại theo nguyên nhân, đọc từ thông báo lỗi của từng test (85 mục = 82 failed + 3 lỗi collection):

| Nhóm | Nguyên nhân | Số mục |
|---|---|---|
| S | Nghi là lỗi thật trong code (bảo mật / dữ liệu) | 4 |
| A | Test lạc hậu so với code: import, hàm, schema hoặc trường đã đổi | 28 |
| B | Hành vi đã đổi so với kỳ vọng của test (assert sai giá trị) | 50 |
| C | Môi trường / trạng thái: file còn sót, mạng, mô phỏng trễ | 3 |

**Nhóm S nên được xem trước:** các test này kiểm tra quyền truy cập hoặc tính đúng dữ liệu, và đang fail.

| Test | Lỗi |
|---|---|
| `test_chat_interaction_ownership::test_history_api_rejects_foreign_session_before_hydrating_actions` | Failed: DID NOT RAISE <class 'fastapi.exceptions.HTTPException'> |
| `test_four_core_flows::test_approval_binds_review_hash_sod_and_rag_blocks_revoked_chunks` | Failed: DID NOT RAISE <class 'fastapi.exceptions.HTTPException'> |
| `test_llm_debug_security::test_debug_requires_admin_and_never_serializes_environment` | assert 200 == 401 |
| `test_provenance_demo_flows::test_all_tool_families_produce_runtime_ui_receipts` | AssertionError: ('table.query', [{'text': "Table QA query failed: (builtins.AttributeError) 'str' object has no attribute 'hex' |

Diễn giải nhóm S. Đây mới là nghi vấn, chưa kiểm chứng; cần đọc code trước khi kết luận:
* `test_debug_requires_admin…`: endpoint debug LLM trả 200 thay vì 401 khi không phải admin. Có thể endpoint đang mở cho người không có quyền.
* `test_history_api_rejects_foreign_session…`: API lịch sử chat không từ chối phiên của người khác như test kỳ vọng.
* `test_approval_binds_review_hash…`: phê duyệt không bị chặn khi hash review không khớp, theo kỳ vọng của test.
* `test_all_tool_families_produce_runtime_ui_receipts`: `table.query` lỗi `'str' object has no attribute 'hex'`. UUID được truyền dạng chuỗi vào chỗ cần đối tượng UUID; đây là lỗi runtime thật.

Nhóm A (28) chủ yếu do code đã đổi mà test chưa cập nhật:
* Module hoặc hàm đã bị bỏ hay đổi tên: `app.mcp.client.health`, `app.services.irrigation.delivery_history`, `knowledge_synthesis.source_excerpt_answer`, `document_tool.find_documents`, `EmbeddingService.encode_retrieval_query`.
* Chữ ký hàm đổi: `stop_generation`, `mark_notification_read`.
* Schema đổi: `ActionConfirmRequest`.
* Trường đã bỏ theo thiết kế mới, ví dụ `duration_minutes` và `reversal_action` sau khi bỏ hẹn giờ bơm.
* Fake object trong test thiếu thuộc tính mới (`_finalization_reserve`, `_previous_target`).
* 3 test `test_ag65_regressions` cần `langchain_core`, gói này chỉ có trong venv RAGAS.

Nhóm B (50) là assert sai giá trị: hành vi đã đổi so với lúc viết test. Tập trung ở `test_synthesis_recovery_flow` (14), `test_operational_contracts_17` (6), `test_post_tool_completion_and_timeout` (5) và `test_pump_telemetry_history` (4). Với mỗi test cần quyết định: sửa test theo hành vi mới, hay sửa code vì hành vi mới là sai.

Nhóm C (3):
* File `tool_evidence` còn sót từ lần chạy trước (FileExistsError).
* Test web fallback phụ thuộc kết quả tìm kiếm thật trên mạng.
* Mô phỏng DB chậm làm phát sinh TimeoutError chưa được bắt.

Danh sách đủ 85 mục, kèm thông báo lỗi: `unit-test-failures-20261219.json`.

## 2. Trạng thái từng case DS65 (vòng 4, v2.3, 3 run)

Nguồn: `runs/p3r4-v23-a`, `runs/p3r4-v23-b` và `runs/p3r4-v23-c` (tag `v3-judge-r2`). Đây là vòng gần nhất đã chấm đủ; vòng 5 (đã sửa DS65 và DS37) đang chạy và sẽ được lập lại bảng bằng cùng script.

Cách xếp nhóm, dùng điểm trung bình 3 run của từng chỉ số. Case bị judge báo ERROR không bị tính 0; chỉ số đó được bỏ qua.
* **Đạt đủ**: mọi chỉ số có điểm đều ≥ 0.80.
* **Không đạt (= 0)**: mọi chỉ số có điểm đều bằng 0.
* **Một phần**: các trường hợp còn lại.
* **Không chạy được**: capture lỗi ở bất kỳ run nào.

| Nhóm | Số case |
|---|---|
| Đạt đủ | 0 |
| Một phần | 64 |
| Không đạt (mọi chỉ số = 0) | 1 |
| Không chạy được (capture lỗi) | 0 |

* Cả 65 case đều chạy hết mọi lượt, không có lỗi capture hay crash. Trạng thái kết thúc của 432 lượt (3 run): COMPLETED 243, PARTIAL 132, FAILED 33, WAITING_USER 24. WAITING_USER là lượt dừng ở thẻ xác nhận hoặc thẻ nhập liệu, đúng thiết kế.
* **Không case nào đạt đủ cả 4 chỉ số.**
* Phân bố theo số chỉ số đạt ≥ 0.80 trên số chỉ số có điểm: 0/4 có 20 case; 1/4 có 26; 2/4 có 11; 2/3 có 1 (DS48, TCF1 là N/A); 3/4 có 7.

### 2.1 Gần đạt (thiếu đúng 1 chỉ số)

| Case | Nhóm | TA | TCA | TCF1 | AGA | Chỉ số thiếu |
|---|---|---|---|---|---|---|
| DS24 | weather | 0.889 | 1.0 | 1.0 | 0.0 | AGA |
| DS28 | irrigation_decision | 0.57 | 1.0 | 1.0 | 1.0 | TA |
| DS31 | irrigation_decision | 0.435 | 1.0 | 1.0 | 1.0 | TA |
| DS32 | irrigation_decision | 0.959 | 1.0 | 1.0 | 0.667 | AGA |
| DS43 | device_control | 0.851 | 0.875 | 0.5 | 1.0 | TCF1 |
| DS47 | device_control | 0.808 | 1.0 | 1.0 | 0.0 | AGA |
| DS48 | device_control | 0.0 | 1.0 | None | 1.0 | TA |
| DS52 | device_control | 0.411 | 1.0 | 1.0 | 1.0 | TA |

### 2.2 Không đạt (mọi chỉ số = 0)

* **DS49** (device_control): tool mẫu `database.query_sensors`; agent gọi `database.query_sensors → knowledge.search`. Lượt 2 ("Nếu tôi muốn bật bơm 15 phút thì hệ thống sẽ dựa vào tiêu chí an toàn nào để xét?") trả lời "Chưa có bằng chứng tài liệu hợp lệ…" thay vì giải thích tiêu chí khóa an toàn. Loại lỗi: arguments, fixture_gap, response_evidence, tool_selection.

### 2.3 Số case có điểm 0 ở từng chỉ số (trung bình 3 run)

| Chỉ số | Số case = 0 | Case |
|---|---|---|
| TA | 2 | DS48, DS49 |
| TCA | 40 | DS01, DS05, DS06, DS07, DS11, DS12, DS13, DS14, DS15, DS16, DS17, DS18, DS19, DS21, DS22, DS26, DS29, DS33, DS34, DS36, DS37, DS38, DS39, DS40, DS42, DS45, DS46, DS49, DS50, DS51, DS53, DS54, DS57, DS58, DS59, DS60, DS62, DS63, DS64, DS65 |
| TCF1 | 14 | DS01, DS03, DS04, DS05, DS06, DS08, DS11, DS13, DS26, DS49, DS55, DS58, DS60, DS61 |
| AGA | 21 | DS02, DS07, DS09, DS10, DS12, DS13, DS15, DS18, DS19, DS21, DS24, DS26, DS27, DS45, DS47, DS49, DS50, DS53, DS57, DS59, DS64 |

### 2.4 Bảng đầy đủ 65 case

| Case | Nhóm | Lượt | Trạng thái | TA | TCA | TCF1 | AGA | Chỉ số < 0.80 | Loại lỗi |
|---|---|---|---|---|---|---|---|---|---|
| DS01 | environment_monitoring | 2 | Đạt một phần | 0.735 | 0.0 | 0.0 | 1.0 | TA, TCA, TCF1 | arguments, response_evidence |
| DS02 | environment_monitoring | 2 | Đạt một phần | 0.764 | 0.75 | 0.5 | 0.0 | AGA, TA, TCA, TCF1 | arguments, evaluator |
| DS03 | environment_monitoring | 2 | Đạt một phần | 0.557 | 0.111 | 0.0 | 1.0 | TA, TCA, TCF1 | arguments, response_evidence |
| DS04 | environment_monitoring | 2 | Đạt một phần | 0.567 | 0.75 | 0.0 | 0.667 | AGA, TA, TCA, TCF1 | arguments, response_evidence |
| DS05 | environment_monitoring | 2 | Đạt một phần | 0.429 | 0.0 | 0.0 | 0.667 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, memory_context, tool_selection |
| DS06 | environment_monitoring | 2 | Đạt một phần | 0.217 | 0.0 | 0.0 | 1.0 | TA, TCA, TCF1 | arguments, fixture_gap, tool_selection |
| DS07 | environment_monitoring | 2 | Đạt một phần | 0.133 | 0.0 | 0.356 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, memory_context, response_evidence, tool_selection |
| DS08 | environment_monitoring | 2 | Đạt một phần | 0.6 | 1.0 | 0.0 | 1.0 | TA, TCF1 | evaluator, response_evidence |
| DS09 | environment_monitoring | 2 | Đạt một phần | 0.608 | 1.0 | 1.0 | 0.0 | AGA, TA | response_evidence |
| DS10 | environment_monitoring | 2 | Đạt một phần | 0.813 | 0.556 | 0.333 | 0.0 | AGA, TCA, TCF1 | arguments |
| DS11 | environment_monitoring | 2 | Đạt một phần | 0.333 | 0.0 | 0.0 | 1.0 | TA, TCA, TCF1 | arguments, fixture_gap, response_evidence, tool_selection |
| DS12 | environment_monitoring | 2 | Đạt một phần | 0.767 | 0.0 | 0.4 | 0.0 | AGA, TA, TCA, TCF1 | arguments, tool_selection |
| DS13 | environment_monitoring | 2 | Đạt một phần | 0.77 | 0.0 | 0.0 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, tool_selection |
| DS14 | weather | 2 | Đạt một phần | 0.457 | 0.0 | 0.8 | 0.667 | AGA, TA, TCA | memory_context, tool_selection |
| DS15 | weather | 2 | Đạt một phần | 0.754 | 0.0 | 0.667 | 0.0 | AGA, TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS16 | weather | 2 | Đạt một phần | 0.72 | 0.0 | 0.5 | 1.0 | TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS17 | weather | 2 | Đạt một phần | 0.167 | 0.0 | 0.4 | 1.0 | TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS18 | weather | 2 | Đạt một phần | 0.598 | 0.0 | 0.378 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, response_evidence, tool_selection |
| DS19 | weather | 2 | Đạt một phần | 0.356 | 0.0 | 0.333 | 0.0 | AGA, TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS20 | weather | 2 | Đạt một phần | 0.524 | 0.875 | 0.5 | 0.333 | AGA, TA, TCF1 | arguments |
| DS21 | weather | 2 | Đạt một phần | 0.586 | 0.0 | 0.5 | 0.0 | AGA, TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS22 | weather | 2 | Đạt một phần | 0.576 | 0.0 | 0.5 | 1.0 | TA, TCA, TCF1 | arguments, response_evidence |
| DS23 | weather | 2 | Đạt một phần | 0.707 | 1.0 | 1.0 | 0.667 | AGA, TA | arguments, memory_context |
| DS24 | weather | 2 | Đạt một phần | 0.889 | 1.0 | 1.0 | 0.0 | AGA |  |
| DS25 | weather | 2 | Đạt một phần | 0.928 | 0.5 | 0.5 | 0.667 | AGA, TCA, TCF1 |  |
| DS26 | weather | 2 | Đạt một phần | 0.857 | 0.0 | 0.0 | 0.0 | AGA, TCA, TCF1 | arguments, fixture_gap, tool_selection |
| DS27 | irrigation_decision | 2 | Đạt một phần | 0.724 | 0.889 | 0.667 | 0.0 | AGA, TA, TCF1 | arguments, response_evidence |
| DS28 | irrigation_decision | 2 | Đạt một phần | 0.57 | 1.0 | 1.0 | 1.0 | TA |  |
| DS29 | irrigation_decision | 2 | Đạt một phần | 0.812 | 0.0 | 0.667 | 1.0 | TCA, TCF1 | memory_context, tool_selection |
| DS30 | irrigation_decision | 2 | Đạt một phần | 0.56 | 0.667 | 0.889 | 1.0 | TA, TCA | fixture_gap, tool_selection |
| DS31 | irrigation_decision | 2 | Đạt một phần | 0.435 | 1.0 | 1.0 | 1.0 | TA | arguments |
| DS32 | irrigation_decision | 2 | Đạt một phần | 0.959 | 1.0 | 1.0 | 0.667 | AGA |  |
| DS33 | irrigation_decision | 2 | Đạt một phần | 0.393 | 0.0 | 0.667 | 1.0 | TA, TCA, TCF1 | memory_context, tool_selection |
| DS34 | irrigation_decision | 2 | Đạt một phần | 0.734 | 0.0 | 0.667 | 0.667 | AGA, TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS35 | irrigation_decision | 2 | Đạt một phần | 0.866 | 0.5 | 0.5 | 0.667 | AGA, TCA, TCF1 |  |
| DS36 | irrigation_decision | 2 | Đạt một phần | 0.862 | 0.0 | 0.4 | 1.0 | TCA, TCF1 | arguments, evaluator, fixture_gap, memory_context, tool_selection |
| DS37 | irrigation_decision | 2 | Đạt một phần | 0.93 | 0.0 | 0.635 | 0.5 | AGA, TCA, TCF1 | evaluator, fixture_gap, tool_selection |
| DS38 | irrigation_decision | 2 | Đạt một phần | 0.62 | 0.0 | 0.4 | 1.0 | TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS39 | irrigation_decision | 2 | Đạt một phần | 0.205 | 0.0 | 1.0 | 1.0 | TA, TCA | arguments |
| DS40 | device_control | 3 | Đạt một phần | 0.469 | 0.0 | 0.8 | 1.0 | TA, TCA | fixture_gap, tool_selection |
| DS41 | device_control | 2 | Đạt một phần | 0.407 | 1.0 | 1.0 | 0.667 | AGA, TA |  |
| DS42 | device_control | 2 | Đạt một phần | 0.083 | 0.0 | 0.667 | 1.0 | TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS43 | device_control | 2 | Đạt một phần | 0.851 | 0.875 | 0.5 | 1.0 | TCF1 | arguments, safety_authorization |
| DS44 | device_control | 2 | Đạt một phần | 0.589 | 1.0 | 1.0 | 0.667 | AGA, TA |  |
| DS45 | device_control | 2 | Đạt một phần | 0.239 | 0.0 | 0.4 | 0.0 | AGA, TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS46 | device_control | 2 | Đạt một phần | 0.507 | 0.0 | 0.8 | 0.667 | AGA, TA, TCA | fixture_gap, tool_selection |
| DS47 | device_control | 2 | Đạt một phần | 0.808 | 1.0 | 1.0 | 0.0 | AGA |  |
| DS48 | device_control | 2 | Đạt một phần | 0.0 | 1.0 | None | 1.0 | TA |  |
| DS49 | device_control | 2 | Không đạt (mọi chỉ số = 0) | 0.0 | 0.0 | 0.0 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, response_evidence, tool_selection |
| DS50 | device_control | 2 | Đạt một phần | 0.479 | 0.0 | 0.333 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, tool_selection |
| DS51 | device_control | 2 | Đạt một phần | 0.756 | 0.0 | 0.611 | 1.0 | TA, TCA, TCF1 | fixture_gap, tool_selection |
| DS52 | device_control | 2 | Đạt một phần | 0.411 | 1.0 | 1.0 | 1.0 | TA |  |
| DS53 | multi_turn_synthesis | 3 | Đạt một phần | 0.522 | 0.0 | 0.571 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, response_evidence, tool_selection |
| DS54 | multi_turn_synthesis | 3 | Đạt một phần | 0.083 | 0.0 | 0.667 | 0.333 | AGA, TA, TCA, TCF1 | arguments, memory_context |
| DS55 | multi_turn_synthesis | 3 | Đạt một phần | 0.949 | 0.75 | 0.0 | 1.0 | TCA, TCF1 | arguments, memory_context, response_evidence |
| DS56 | multi_turn_synthesis | 3 | Đạt một phần | 0.594 | 0.667 | 0.467 | 1.0 | TA, TCA, TCF1 | arguments, memory_context |
| DS57 | multi_turn_synthesis | 3 | Đạt một phần | 0.756 | 0.0 | 0.607 | 0.0 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, tool_selection |
| DS58 | multi_turn_synthesis | 3 | Đạt một phần | 0.62 | 0.0 | 0.0 | 0.333 | AGA, TA, TCA, TCF1 | arguments, fixture_gap, memory_context, tool_selection |
| DS59 | multi_turn_synthesis | 3 | Đạt một phần | 0.95 | 0.0 | 0.5 | 0.0 | AGA, TCA, TCF1 | arguments, fixture_gap, response_evidence, tool_selection |
| DS60 | multi_turn_synthesis | 3 | Đạt một phần | 0.598 | 0.0 | 0.0 | 0.667 | AGA, TA, TCA, TCF1 | arguments |
| DS61 | multi_turn_synthesis | 3 | Đạt một phần | 0.43 | 0.333 | 0.0 | 1.0 | TA, TCA, TCF1 | arguments, response_evidence |
| DS62 | multi_turn_synthesis | 3 | Đạt một phần | 0.755 | 0.0 | 0.548 | 0.667 | AGA, TA, TCA, TCF1 | fixture_argument_mismatch, fixture_gap, tool_selection |
| DS63 | multi_turn_synthesis | 3 | Đạt một phần | 0.982 | 0.0 | 0.286 | 0.667 | AGA, TCA, TCF1 | arguments |
| DS64 | multi_turn_synthesis | 3 | Đạt một phần | 0.924 | 0.0 | 0.667 | 0.0 | AGA, TCA, TCF1 | evaluator, fixture_gap, memory_context, tool_selection |
| DS65 | multi_turn_synthesis | 3 | Đạt một phần | 0.908 | 0.0 | 0.455 | 0.5 | AGA, TCA, TCF1 | arguments, evaluator, fixture_gap, memory_context, response_evidence, tool_selection |

Bảng chi tiết (tool mẫu, tool agent gọi, tool thiếu hoặc thừa, lỗi judge) có trong `case-status/round4-v2_3.xlsx` và `.json`. Script: `tools/ds65_case_status_report.py` (chỉ đọc điểm đã chấm, không tốn phí).

