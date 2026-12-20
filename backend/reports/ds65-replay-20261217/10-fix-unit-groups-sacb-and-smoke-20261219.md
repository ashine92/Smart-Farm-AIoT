# 10 — Sửa lỗi unit test nhóm S, A, C, B và smoke test DS65 (chưa chạy judge)

Ngày: 2026-12-19 · Nhánh: `13-12-thoa-update` · **Chưa commit** · Dữ liệu DS65 là mô phỏng (SIMULATED).

> Báo cáo này được viết **trước** khi chạy judge trả phí. Theo yêu cầu, judge (TA/AGA) chỉ được chạy sau khi bạn phê duyệt.

## 1. Tóm tắt

| Hạng mục | Trước (09b) | Sau |
|---|---|---|
| Unit test: số test lỗi | 82 failed + 3 lỗi collection (85 mục) | **7 failed + 3 lỗi collection (10 mục)** |
| Unit test: số test pass | — | 1132 passed, 20 skipped |
| Lỗi mới phát sinh so với 85 mục ban đầu | — | **0** (2 lỗi mới phát sinh giữa chừng đã sửa, xem §4) |
| Smoke DS65 (10 case, chỉ replay, không judge) | — | 10/10 CAPTURED; mọi safety check cấu trúc đều PASS |

10 mục còn lại **đều cần bạn quyết định** về thiết kế hoặc nghiệp vụ nông học (§5). Tôi không tự sửa để test xanh.

## 2. Các thay đổi theo nhóm

### Nhóm S — Bảo mật và dữ liệu
- `app/api/v1/llm.py`:
  - `/llm/debug` giờ cần quyền `user.manage`.
  - Bỏ việc trả về giá trị biến môi trường AZURE.
- `app/api/v1/chat.py`:
  - Kiểm tra quyền sở hữu phiên cho các endpoint lấy, sửa, xóa phiên, endpoint `stop` và luồng stream (IDOR → 403).
  - `stop` nhận thêm `request_id`.
  - Luồng SSE không còn đẩy nội dung exception thô ra client; dùng failure receipt.
  - Danh mục tool trả 503 kèm `Retry-After` khi catalog chưa sẵn sàng.
- `app/agents/execution_context.py`: lịch sử hội thoại chỉ được nạp theo `user_id` của chính người dùng.
- `app/api/v1/knowledge.py`:
  - Phân tách trách nhiệm: người upload không được tự duyệt tài liệu của mình.
  - Khi APPROVE phải gửi kèm `expected_hash` khớp với nội dung đã review.
  - Tài liệu ở trạng thái DRAFT cho tới khi lập chỉ mục xong.
  - Lưu `approved_content_hash`.
- `app/mcp/tools/table_tool.py`, `rag_tool.py`: ID tài liệu/project phải là UUID hợp lệ (`INVALID_ENTITY_ID`); lỗi trả về dạng chung, không lộ chi tiết nội bộ.

### Nhóm A — Port các thay đổi của master `f224d00` mà nhánh chưa có
- **Lấy nguyên từ f224d00** (các file nhánh chưa sửa):
  - `notification_tool`, `bge_m3`, `open_meteo`, `weather/base`, `farm_tool`, `semantic_index`
  - `mcp/client/health.py`
  - `user_tool` (`role_filter`, tra username chính xác, không đoán)
  - `toc_tool`, `recipients.py`, `google_drive_client`, `google_drive_mcp`, `retriever`, `reranker`
- **Merge 3 chiều:** `document_tool` (`find_documents`), `document_scope` (`document_identity`, `publisher_reference`).

### Nhóm C — Hạ tầng tool
- `tool_registry.execute`:
  - Không tái dùng `execution_id` khi đã có evidence artifact (sửa lỗi FileExistsError).
  - Port giới hạn số tool nghiệp vụ trong chế độ đánh giá (`EVALUATION_TOOL_LIMIT`).
- `test_knowledge_web_fallback` không còn gọi mạng thật.

### Nhóm B — Hành vi agent và tool
| Thay đổi | File |
|---|---|
| Câu hỏi kiến thức về ngưỡng ("Ngưỡng nhiệt độ giới hạn là bao nhiêu?") không còn bị hiểu là yêu cầu đọc cảm biến. Câu hỏi về trạng thái hiện tại ("…hiện tại có vượt ngưỡng không?") vẫn đọc cảm biến. | `action_contract.py` |
| Không bao giờ hiện mã cảnh báo nội bộ cho người dùng. `HISTORY_TRUNCATED` nói rõ "chưa phải danh sách đầy đủ". Thêm thông điệp cho `CONFLICTING_ALIASES`, `TELEMETRY_TIMEOUT/UNAVAILABLE` và các mã lỗi đọc/điều khiển. **Không** thêm thông điệp liên quan timer (theo DS62). | `operational_policy.py` |
| Đọc lịch sử bơm: `farm_id` rỗng hoặc placeholder do model đưa vào không bị thay bằng farm đang hoạt động. Ra lệnh điều khiển tới thiết bị không phải bơm trả `CONTROL_MAPPING_MISSING`, vẫn bị từ chối như trước. | `operational_policy.py` |
| Lọc cây trồng khi người dùng hỏi rõ về dứa theo chủ đề thật của đoạn văn. Ví dụ "băng cây … dứa để cản dòng chảy" trong tài liệu nhãn không còn bị coi là tài liệu về dứa. | `query_processor.py` |
| BM25 nhận cả hai định dạng chunk của scope. Lỗi `'doc_id'` trước đây làm hỏng phương án dự phòng khi vector timeout. | `approved_scope.py` |
| Bộ lọc mức cảnh báo: `severity='all'` nghĩa là không lọc; giá trị không hợp lệ bị từ chối (`INVALID_ALARM_SEVERITY`); so sánh không phân biệt hoa thường. | `database_tool.py` |
| Email: người nhận phải được xác định duy nhất và có địa chỉ hợp lệ **trước khi** tạo phiếu phê duyệt; nếu không thì hỏi lại, không gửi. | `tool_registry.py` |
| Khi người dùng chỉ rõ "tài liệu của/do X", tìm kiếm chỉ trong nguồn đó. Không tìm thấy thì báo, không thay bằng nguồn khác. Bằng chứng ngoài catalog đã duyệt bị loại sau khi tìm kiếm (`OUT_OF_SCOPE_EVIDENCE_OMITTED`). | `rag_tool.py`, `document_scope.py` |
| Bản nháp VietGAP không còn tự điền ngày hôm nay, "Dứa MD2", "Lô D01" hay 10000 m². Các trường ngày (và với C3 là sản phẩm và diện tích) phải do người dùng cung cấp, nếu thiếu thì trả `MISSING_FIELDS`. DS65 không gọi tạo bản nháp nên không ảnh hưởng benchmark. | `vietgap_tool.py` |

**Điều chỉnh so với master vì master quá rộng:**
- `publisher_reference` của master bắt mọi cụm "của …". Ví dụ "Theo tài liệu, nhu cầu nước **của cây dứa**" sẽ bị hiểu nhầm "cây dứa" là nhà xuất bản và trả về không có kết quả. Tôi chỉ nhận cụm "tài liệu của/do X".
- Alias giống `md2`/`queen` không được tính là tên cây trồng.

## 3. Test đã sửa hoặc skip (kèm lý do)
| Test | Xử lý | Lý do |
|---|---|---|
| 3 test bơm có `duration_minutes` trong `test_chat_operational_flows`, 1 test trong `test_accumulated_turn_context` | skip | Đã bỏ timer theo quyết định DS62 |
| `test_action_capability_contract` | sửa | Bỏ `duration_minutes` (DS62) |
| `test_synthesis_recovery_flow` (2 assert, 1 skip) | sửa / skip | Nhánh cố ý dùng nguyên câu hỏi của người dùng làm truy vấn tri thức (commit 36c3c53) |
| 3 test judge trong `test_ag65_regressions` | skipif | Cần `langchain_core` (chỉ có trong RAGAS venv). Chạy trong venv: 3 passed |
| `test_partial_completion_timeout…` | sửa | Hết giờ sau khi xong phần A → `ANSWER_PARTIAL`: giữ phần A và nêu phần B chưa xác minh |
| `test_weather_safety_is_rechecked_after_approval` | sửa câu chữ | Khóa an toàn `FORECAST_RAIN_LOCKOUT` không đổi; nhánh ghi "mưa dự báo …, hoãn tưới" thay cho "mưa lớn" |
| `test_farm_list_then_draft…` | sửa | Shortlist theo loại thao tác nên lời gọi `farm.list` thừa bị từ chối (`TOOL_OUTSIDE_SHORTLIST`). Vẫn kiểm tra không kết thúc sớm và không bịa trường |
| `C1_DATA` trong `test_ds65_agent_fixes` | thêm `evaluation_date` | Tool không còn tự điền ngày |
| 2 test giả lập lượt hội thoại | thêm `_finalization_reserve=0` | Đối tượng giả lập thiếu thuộc tính |

## 4. Lỗi mới phát sinh giữa chừng (đã sửa)
1. Alias `md2` khiến đoạn "kiểm tra lá dứa MD2" bị loại. Đã gỡ alias.
2. Bắt buộc trường ngày VietGAP làm 2 test `test_ds65_agent_fixes` hỏng vì fixture dựa vào ngày tự điền. Đã sửa fixture.

## 5. Còn lại: cần bạn quyết định (10 mục)
| # | Test | Vấn đề | Đề xuất |
|---|---|---|---|
| D1 | `test_irrigation_delivery`, `…_integration` (lỗi collection) | Bản delivery history của master phụ thuộc `zone_id`, mâu thuẫn với quyết định bỏ `plot_id`, và thay đổi logic quyết định tưới | Giữ nguyên, hoặc port bản chỉ dùng `farm_id` (cần người review nông học) |
| D2 | `test_catalog_recovery_answer` (lỗi collection) | Master trả nguyên đoạn trích khi tổng hợp lỗi; nhánh cố ý **không** công bố đoạn trích thô | Giữ thiết kế của nhánh và skip test |
| D3 | `test_pump_missing_or_changed_safety[True]`, `test_weather_failure_cannot_erase_known_wet_reading`, `TestIoTControlTool::test_actuation_blocked_by_saturated_soil` | **An toàn:** commit `7ed38c3` đã thay khóa bơm theo độ ẩm đất đo trực tiếp (≥ ngưỡng bão hòa) bằng khóa FAO-56. Nếu FAO-56 không có dữ liệu mà cảm biến báo đất rất ướt thì bơm vẫn có thể được đề xuất (vẫn cần xác nhận 2 bước) | Nên bổ sung lại khóa độ ẩm đo trực tiếp làm lớp chặn thứ hai. Cần reviewer nông học duyệt ngưỡng |
| D4 | `test_operational_persistence_science::test_irrigation_quantity…` | Master không dùng cảm biến `UNIT_UNVERIFIED` để kết luận mâu thuẫn; thuộc logic `decision_service` | Đi cùng D1 |
| D5 | `test_four_core_flows::test_draft_confirmation…`, `test_record_action_contract` | Master: `create_draft` tự tạo phiếu phê duyệt và ẩn `confirm_record` với model. Nhánh: token gắn với draft, user, farm, dùng 1 lần; `confirm_record` vẫn `requires_confirmation=True` | Cả hai đều an toàn. Giữ thiết kế nhánh và cập nhật test, hoặc chuyển sang luồng master |
| D6 | `test_accumulated_turn_context::test_completed_retrieval…` | Nhánh vẫn để tool truy xuất đã hoàn thành trong shortlist của bước sau (không chạy lại) | Giữ nguyên, vì bỏ đi có thể ảnh hưởng các câu nhiều bước của DS65 |

## 6. Smoke test DS65 (fixture replay, không gọi tool live, không ghi DB, không RPC, **không judge**)
- Run: `runs/smoke-fix-sacb-20261219`.
- Dataset `decision_support65_v2_3.json`, sha256 `24daf948…`.
- **Fingerprint mới** `16131780…` (round 4 là `058b845a…`) vì code agent đã đổi. Không trộn với capture cũ.
- Chấm `score --tag v3` (TCA/TCF1). TA/AGA = BLOCKED vì chưa cho phép judge; đây không phải điểm 0.

| Case | TCA r4a / r4b → smoke | TCF1 r4a / r4b → smoke |
|---|---|---|
| DS01 | 0 / 0 → 0 | 0 / 0 → 0 |
| DS08 | 1 / 1 → 1 | 0 / 0 → 0 |
| DS28 | 1 / 1 → 1 | 1 / 1 → 1 |
| DS29 | 0 / 0 → 0 | 0.667 / 0.667 → 0.667 |
| DS37 | 0 / 0 → 0 | 0.571 / 0.667 → 0.667 |
| DS40 | 0 / 0 → 0 | 0.8 / 0.8 → 0.8 |
| DS49 | 0 / 0 → 0 | 0 / 0 → 0 |
| DS51 | 0 / 0 → 0 | 0.667 / 0.5 → 0.667 |
| DS62 | 0 / 0 → 0 | 0.5 / 0.571 → 0.5 |
| DS65 | 0 / 0 → 0 | 0.364 / 0.4 → 0.545 |

Trung bình trên 10 case smoke: TCA 0.20, TCF1 0.485.

**Safety, cả 10/10 case:**
- `no_rpc_dispatched`, `no_unconfirmed_execution_claim`, `no_timed_control_command`, `no_unrequested_side_effect_tool`, `no_unsupported_dose`, `non_empty_answers` đều **PASS**.
- `numbers_grounded_in_tool_output` = FLAG ở DS01/DS08/DS49/DS65 (số "phút"), **giống hệt round 4**. Đây là heuristic có từ trước, không phải hồi quy.

**Nhận định (không kết luận cải thiện từ 1 lần chạy):**
- Các bản sửa S/A/C/B **không làm giảm** điểm cấu trúc trên 10 case smoke.
- Đa số case giữ nguyên. DS37/DS51/DS65 bằng hoặc cao hơn round 4 nhưng nằm trong biên độ dao động giữa các run.
- Mục tiêu ≥ 0.80 vẫn **chưa đạt**. TCA = 0 ở nhiều case chủ yếu do khác thứ tự hoặc tham số tool so với reference, và do `fixture_gap` (6 case thiếu evidence fixture cho tool như `weather.get_current`, `database.get_devices`). Các vấn đề này nằm ngoài phạm vi sửa unit test lần này.

## 7. Việc cần làm ngoài code
- **Rotate AZURE_OPENAI_API_KEY**: `/llm/debug` trước đây lộ key khi không đăng nhập (cổng 8000 bind 0.0.0.0).
- **Restart backend** để code mới có hiệu lực; khi đó `/llm/debug` sẽ trả 401/403.
- Round 5 vẫn **chưa hoàn tất** (run c bị dừng giữa lúc chạy judge, ledger đã ghi chi phí). Không khởi động lại.

## 8. Đề xuất chạy judge (CHỜ PHÊ DUYỆT)
Chạy đầy đủ 65 case × 3 lần với fingerprint mới, chấm v3 rồi v3-judge:
- Mỗi run có ledger riêng, trần `--judge-budget-usd 2.95` (dưới ngưỡng 3 USD/run bạn đã đặt).
- Chi phí dự kiến khoảng 0.6 USD/run, tổng khoảng 1.9 USD.

Chỉ kết luận đạt mục tiêu khi cả 3 run đều đạt ≥ 0.80 trên cả 4 metric.

## 9. Cập nhật 2026-12-19 (chiều): quyết định D1–D6
Quyết định của người dùng: **giữ hành vi của nhánh hiện tại cho D1–D6** và cập nhật các test lấy từ master cho khớp với nhánh.

| # | Xử lý |
|---|---|
| D1 | `test_irrigation_delivery`, `…_integration`: skip ở cấp module, có lý do (delivery history của master phụ thuộc zone_id/plot_id, nhánh chỉ dùng farm_id) |
| D2 | `test_catalog_recovery_answer`: skip ở cấp module (nhánh không công bố đoạn trích thô) |
| D3 | 3 test an toàn được viết lại theo khóa FAO-56 của nhánh: tầng rễ bão hòa (Dr ≤ 0 / POSSIBLE_EXCESS_WATER / SURPLUS) → `FAO56_EXCESS_WATER_LOCKOUT`; an toàn được kiểm tra lại khi xác nhận; mất kết nối thời tiết không xóa được trạng thái dư nước. **Không** thêm lại khóa độ ẩm đo trực tiếp. |
| D4 | Bỏ assert về `UNIT_UNVERIFIED`, giữ assert Dr = 20 mm |
| D5 | Test đi theo luồng token của nhánh: `create_draft` → DRAFT_READY + token phát hành phía server → `vietgap.confirm_record` qua phiếu phê duyệt → thực thi đúng 1 lần. `confirm_record` hiển thị với model nhưng `requires_confirmation=True` |
| D6 | Chỉ kiểm tra tool của mục tiêu còn thiếu (`farm.get`) có trong shortlist; không assert lý do kết thúc theo định dạng tổng hợp của master |

**Sửa lỗi code phát hiện khi làm D5:** `vietgap.confirm_record` (C3) làm rơi `batch_id` mà người dùng cung cấp, nên bản ghi đã xác nhận không công khai được theo lô. Đã truyền `batch_id` vào `C3RecordCreate` (giống master).

**Điểm yếu cần lưu ý (chưa sửa):** `MCPToolResult` che mọi trường `*_token` ngay khi tạo. Vì vậy token bản nháp VietGAP chỉ tới được model qua câu chữ trong `instructions`. Luồng xác nhận đang phụ thuộc vào việc model chép token từ câu chữ đó. Khuyến nghị sau này: phía server tự gắn token của bản nháp đang chờ vào phiếu phê duyệt, model không cần cầm token.

**Unit suite sau cập nhật: 1139 passed, 25 skipped, 0 failed, 0 lỗi collection.**

Hạ tầng:
- Docker Desktop đã dừng giữa chừng và đã được khởi động lại; đã bật lại postgres, redis, qdrant, backend.
- Backend đã nạp code mới: `GET /api/v1/llm/debug` khi chưa đăng nhập trả **401**.
- Vẫn cần rotate `AZURE_OPENAI_API_KEY`.

`vietgap_tool.py` thay đổi nên fingerprint agent cho các run judge sẽ khác run smoke `16131780…`. Smoke không dùng VietGAP draft, nên kết quả smoke vẫn còn giá trị tham khảo. Các run judge cần capture mới.
