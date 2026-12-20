# Đề xuất sửa 85 lỗi test đơn vị (nhóm S, A, B, C) trước khi chạy lại DS65

Ngày 2026-12-19. Đây là **bản đề xuất, chưa sửa code**. Danh sách từng test kèm kết quả đối chiếu: `unit-test-failures-20261219.json`, trường `f224d00`.

## 0. Phát hiện chính: nhánh đang thiếu code của master

* Nhánh `13-12-thoa-update` và `origin/master` tách nhau từ commit `bfd8e39`.
  * Master có thêm 1 commit, `f224d00` "update UI and logic system": 114 file trong `backend/app`, +8.8k dòng.
  * Nhánh này có thêm khoảng 11 commit: 128 file, +14.5k dòng.
* Commit `d25a325` trên nhánh này đã đưa vào **các file test của dòng code `f224d00`, nhưng không đưa phần code tương ứng**. Đó là nguồn của phần lớn 82 lỗi.
* Kiểm chứng: tôi chạy toàn bộ `tests/unit` trên bản sao `f224d00` (giải nén vào `/tmp/f224`, không đụng thư mục làm việc).

| Nhóm | Số mục | Pass trên f224d00 | Fail trên f224d00 | Không có test này trên f224d00 |
|---|---|---|---|---|
| S | 4 | 4 | 0 | 0 |
| A | 28 | 19 | 3 | 6 |
| B | 50 | 42 | 1 | 7 |
| C | 3 | 3 | 0 | 0 |
| **Tổng** | **85** | **68** | **4** | **13** |

* **Không nên merge nguyên `origin/master`.** Commit merge `400bc16` trên master còn marker conflict chưa xử lý (`<<<<<<<`) trong 12 file, kể cả `app/main.py`, nên master hiện không import được.
* **Merge riêng `f224d00` cũng rủi ro.** Nó trùng mạnh với phần giai đoạn 3 vừa sửa cho DS65: `qwen_loop.py` khác 464 dòng, `chat.py` 432, `rag_tool.py` 262, `action_contract.py` 122.
* **Đề xuất: port có chọn lọc theo từng nhóm.** Sau mỗi nhóm, chạy test của nhóm đó cùng bộ test DS65 của giai đoạn 3 để không làm hỏng các sửa đổi hiện có.

## 1. Nhóm S: lỗi bảo mật và lỗi dữ liệu (làm trước)

| # | Lỗi (đã kiểm chứng) | Mức độ | Cách sửa đề xuất |
|---|---|---|---|
| S1 | `GET /api/v1/llm/debug` **không cần đăng nhập** và trả nguyên các biến môi trường `AZURE_*`, gồm cả `AZURE_OPENAI_API_KEY`. Đã thử trên backend đang chạy: trả 200 kèm key dài 84 ký tự (tôi chỉ in độ dài). Container mở cổng `0.0.0.0:8000`, nên máy khác cùng mạng LAN cũng gọi được. | **Nghiêm trọng** | Port từ `f224d00`: bắt buộc quyền `user.manage` (ADMIN), bỏ hẳn `env_keys`, chỉ trả cờ true/false. **Khuyến nghị đổi (rotate) Azure key**, vì key đã nằm trên endpoint không xác thực. Việc này bạn tự làm trên Azure portal. |
| S2 | API session chat không kiểm tra chủ sở hữu (IDOR). `GET`, `PATCH`, `DELETE /chat/sessions/{id}` và `POST /chat/stop` chạy được trên session của người khác. Ngoài ra `ExecutionContextBuilder` nạp lịch sử bằng `get_session_history(session_id)` không truyền `user_id`, nên gửi `/chat/stream` với `session_id` của người khác sẽ đưa lịch sử của họ vào ngữ cảnh agent. | **Cao** | Port từ `f224d00`: so `session.user_id` với `current_user.id`, sai thì trả 403; `stop` cũng kiểm tra chủ sở hữu, `session_id` không hợp lệ thì trả 400. Truyền `user_id` khi nạp lịch sử trong `execution_context.py`. `stream` từ chối `session_id` không thuộc người dùng. |
| S3 | Phê duyệt tài liệu (`approve_document`): (a) người upload được tự duyệt tài liệu của chính mình, tức không tách nhiệm vụ (SoD); (b) không ràng buộc hash nội dung lúc review, nên nội dung bị đổi sau khi review vẫn được duyệt; (c) duyệt xong thì `PUBLISHED` ngay, trong khi test yêu cầu giữ `DRAFT` cho tới khi index xong. | Trung bình | Thêm trường `expected_hash` vào `ApprovalRequest`, trả 409 khi không khớp. Chặn người upload tự duyệt (403). Mục (c) đổi hành vi hiện tại "duyệt là xuất bản ngay", **cần bạn quyết định**. |
| S4 | `table.query` với `doc_ids` truyền vào dạng chuỗi bị lỗi `'str' object has no attribute 'hex'`: chuỗi được đưa thẳng vào điều kiện lọc cột UUID. | Thấp (lỗi chạy) | Đổi `doc_ids` sang `uuid.UUID`, bỏ id không hợp lệ và báo rõ trong kết quả. |

## 2. Nhóm A: test lạc hậu so với code (28)

| Cụm | Số mục | Cách sửa |
|---|---|---|
| Module hoặc hàm có trong `f224d00` nhưng không có ở đây: `app/mcp/client/health.py` (14 dòng), `app/services/irrigation/delivery_history.py` (342 dòng) cùng `delivery_config.py`, `knowledge_synthesis.source_excerpt_answer`, `document_tool.find_documents`, `EmbeddingService.encode_retrieval_query`. Gồm 3 lỗi collection. | ~11 | Port các hàm và module này từ `f224d00`. Đây là code mới, ít đụng phần giai đoạn 3. |
| Chữ ký hàm hoặc schema đổi: `user.list(role_filter=…)`, `mark_notification_read()` khi không có id, `ActionConfirmRequest`, SSE thiếu `id`, Open-Meteo thiếu `wind_speed_unit`, `stop_generation(…, db)` (trùng với S2) | ~9 | Port phần tương ứng từ `f224d00`. |
| Liên quan **hẹn giờ bơm** (`duration_minutes`, `reversal_action`): `test_wrong_capability_redecides…`, `test_off_duration_preview…` | 2 | **Sửa test, không sửa code.** Bạn đã quyết định bỏ cơ chế hẹn giờ (DS62), nên test cần viết lại theo đề xuất bật/tắt không có thời lượng. |
| Fake object trong test thiếu thuộc tính mới (`_finalization_reserve`, `_previous_target`). 3 test này cũng fail trên `f224d00`. | 4 | Sửa fixture của test để thêm các thuộc tính đó. |
| `test_ag65_regressions` (3) cần `langchain_core`, gói này chỉ có trong venv RAGAS | 3 | Thêm `pytest.importorskip('langchain_core')`. Các test này vẫn chạy được trong `/app/evaluation/.venv-ragas`. |

## 3. Nhóm B: hành vi lệch so với kỳ vọng của test (50)

* **42 test pass trên `f224d00`**: hành vi đúng đã có trên master, nhánh này chưa có. Những test đáng chú ý:
  * **Lịch sử bơm bị cắt trang nhưng không ghi "chưa phải danh sách đầy đủ"**: dữ liệu thiếu được trình bày như danh sách đủ (3 test).
  * **Lỗi telemetry (timeout, dịch vụ chưa sẵn sàng)** bị gộp thành câu chung "chưa thể thực hiện…", mất lý do cụ thể (2 test).
  * **`user.list` bỏ qua bộ lọc vai trò** (`role_filter`) và trả mọi tài khoản.
  * **`knowledge.search` không giới hạn theo đơn vị ban hành** khi người dùng nêu tên đơn vị (ví dụ "tài liệu của UBND tỉnh Lâm Đồng").
  * Mục lục (TOC) bịa số trang PDF, hoặc nhận nhầm số La Mã "I" là một mục.
  * **Bộ lọc cảnh báo "all"** bị coi như một mức độ nghiêm trọng.
  * **Khóa an toàn thời tiết** không ghi lý do "mưa lớn" sau khi đã phê duyệt.
  * `IoTControlTool` trả `execution_error` thay vì `unauthorized` khi đất bão hòa.

  **Cách sửa:** port theo từng file từ `f224d00`, ưu tiên các file ít trùng với phần giai đoạn 3: `telemetry_service`, `pump history renderer`, `user_tool`, `toc_tool`, `notification_tool`, `open_meteo`. Riêng các file trùng nhiều (`qwen_loop.py`, `rag_tool.py`, `chat.py`), chỉ ghép đúng đoạn cần, không chép nguyên file.
* **7 test `test_synthesis_recovery_flow` không có trên `f224d00`.** Nguyên nhân gốc chung, đã kiểm chứng:
  * `current_action_contract(['Ngưỡng nhiệt độ giới hạn là bao nhiêu?'])` trả về `{sensor_read}`.
  * Câu hỏi kiến thức về **ngưỡng hoặc giới hạn** bị xếp nhầm thành **đọc số đo cảm biến**, nên `knowledge.search` bị chặn với lỗi `CAPABILITY_MISMATCH`.

  **Cách sửa (tổng quát, không làm riêng cho một case):** câu hỏi về ngưỡng, giới hạn, mức tối ưu hay tiêu chuẩn mà không có dấu hiệu dữ liệu hiện tại (không có "hiện tại", "bây giờ", "đang", không nêu tên thiết bị hay khu) thì xếp vào nhóm kiến thức. Sửa này cũng có thể giúp các case DS65 hỏi về ngưỡng.
* **1 test cũng fail trên `f224d00`** (`test_partial_completion_timeout…`: test chờ `TIMEOUT` nhưng nhận `ANSWER_PARTIAL`). **Cần bạn quyết định:**
  * (a) Coi "trả lời một phần" là đúng thiết kế và sửa test.
  * (b) Sửa code để trả `TIMEOUT`.

  Đề xuất (a): khi đã có phần A, trả phần A kèm ghi chú phần B bị quá thời gian, tốt hơn là trả lỗi timeout.

## 4. Nhóm C: môi trường và trạng thái (3, cả 3 pass trên f224d00)

| Test | Cách sửa |
|---|---|
| `test_manual_control_regression` bị `FileExistsError` trong `storage/tool_evidence` | Port từ `f224d00` cách ghi evidence idempotent: nếu file đã có và nội dung giống thì bỏ qua. |
| `test_knowledge_web_fallback` | Port từ `f224d00` cách giữ nguyên URL của nhà cung cấp kết quả tìm kiếm. Test cũng nên dùng fixture thay vì gọi kết quả mạng thật. |
| `test_chat_tool_listing`: DB chậm gây `TimeoutError` chưa được bắt | Bắt timeout trong `_resolve_allowed_farm_ids` và trả 503, không để lộ thành lỗi 500 và không coi như danh sách rỗng hợp lệ. |

## 5. Thứ tự thực hiện và kiểm tra

1. **S1–S4**: chạy test của nhóm S, rồi gọi lại `/llm/debug` trên backend thật để xác nhận trả 401.
2. **A** (port module, sửa fixture và test hẹn giờ).
3. **C**.
4. **B**, từng file một. Sau mỗi file chạy test nhóm B, cộng 171 test giai đoạn 3 (`test_agent_phase3_round*`, `test_ds65_agent_fixes`, `protocol_v3`).
5. Chạy toàn bộ `tests/unit`. Mục tiêu: không còn test lỗi nào trong 85 mục, hoặc chỉ còn các mục bạn quyết định giữ lại, ghi kèm lý do. Không được xuất hiện lỗi mới.
6. Chạy smoke DS65 (7 case, không judge) để chắc hành vi agent không thoái lui.
7. Chạy lại 3 run DS65 trên v2.3 với fingerprint mới. Chi phí judge khoảng 1.9 USD cho 3 run, mỗi run dưới 2.95 USD.

**Không đụng tới:** các guard an toàn (xác nhận điều khiển, phạm vi farm, quyền, giới hạn phần cứng), reference của benchmark, và không commit.

## 6. Ghi chú về vòng 5 đang dở

* Lượt chạy nền vòng 5 đã bị dừng trong lúc judge run c.
  * Run a và b có đủ 4 chỉ số.
  * Run c mới có TCA/TCF1, judge ledger `judge-p3r5-v23-c.sqlite3` đã có chi tiêu.
* Vòng 5 vì vậy **không đủ 3 run để kết luận**.
* Do code sắp đổi, fingerprint cũng sẽ đổi, nên đề xuất không chấm bù run c. Chuyển thẳng sang vòng 6 sau khi sửa xong.
