# DS65 – Audit evaluator RAGAS và dataset `decision_support65`

Ngày: 2026-12-17 · RAGAS 0.4.3 (venv `backend/evaluation/.venv-ragas`, chạy trong container `smartfarm-backend`)
Dataset: `backend/data/decision_support65.json` – **bản nháp, dữ liệu SIMULATED, reference_status `DRAFT_REQUIRES_INDEPENDENT_REVIEW`**. Không sửa file nguồn; mọi điều chỉnh nằm trong adapter có version (`ds65-oracle-adapter-v1`, `ds65-fixture-contract-adapter-v1`).

Artifact máy đọc: `audit/dataset-audit.json`, `audit/oracle-adapter-v1.json`, `audit/registry-snapshot.json`, `calibration/evaluator-calibration.json`, `preflight.json`.

---

## 1. Công thức metric theo implementation thực tế (đã đọc source RAGAS 0.4.3)

### ToolCallAccuracy (TCA) – `ragas/metrics/_tool_call_accuracy.py`
1. Gom `tool_calls` của mọi `AIMessage` theo thứ tự thời gian (multi-turn được làm phẳng).
2. Cả pred và ref rỗng → **1.0**; pred rỗng, ref không rỗng → 0; ref rỗng nhưng có pred → 0.
3. `strict_order=True` (cấu hình adapter cũ): chuỗi tên pred phải **bằng hệt** chuỗi tên ref. `strict_order=False`: sort cả hai theo (name, args) rồi so.
4. Nếu độ dài khác nhau → không "aligned" → **0** (nhánh "coverage penalty" trong docstring không thể đạt tới vì điều kiện aligned đã yêu cầu bằng độ dài).
5. Điểm từng call = Σ ExactMatch(`str(pred[k])`, `str(ref[k])`) trên **các key của ref** / số key ref; arg thừa ở pred bị bỏ qua.
6. TCA = Σ điểm call / len(ref) × aligned.

Hệ quả: một call thừa / thiếu / lặp → TCA = 0 cho toàn bộ case; hoán vị hai lệnh đọc độc lập → strict 0.209 (calibration) nhưng flex 1.0. `24` và `"24"` bằng nhau (so sánh `str`).

### ToolCallF1 (TCF1) – `ragas/metrics/_tool_call_f1.py`
* Tập (name, args-hashable); **trùng lặp bị gộp**, không có thứ tự.
* TP/FP/FN trên tập; precision/recall/F1, round 4. Cả hai rỗng → **0.0** (không phải 1.0 như TCA) → wrapper DS65 báo `N/A`, không tính vào trung bình.
* So sánh giá trị theo kiểu Python: `24 == 24.0` đúng, nhưng `"24" != 24` (ngược với TCA).

### TopicAdherence (TA) – `_topic_adherence.py`
LLM trích topic từ hội thoại → LLM hỏi từng topic có bị từ chối không → LLM phân loại topic có thuộc `reference_topics` → precision/recall/F1 (mode f1). Ba lượt gọi judge cho mỗi mẫu.

### AgentGoalAccuracyWithReference (AGA) – `_goal_accuracy.py`
LLM tóm `end_state` từ `pretty_repr()` hội thoại → LLM so `end_state` với `reference` → verdict nhị phân 0/1.

**TA và AGA cần judge trả phí (Azure gpt-5-mini). `ragas_judge_enabled=False` và task không cấp ủy quyền chi phí → trạng thái `BLOCKED` cho cả 65 case, không chạy, không quy về 0.**

### Kiểm chứng
* `tests/unit/test_ds65_tool_metrics.py` – 21 test gọi đúng class RAGAS đã cài (khớp/hoán vị/sai arg/thiếu arg/thừa arg/thừa call/thiếu call/trùng lặp/rỗng/kiểu dữ liệu/multi-turn/ToolMessage không hợp lệ/NaN). **21 passed.**
* Calibration tổng hợp (không phải điểm agent):

| Biến thể trace | TCA strict | TCA flex | TCF1 | F1 chức năng (oracle v1) |
|---|---|---|---|---|
| reference_exact | 1 | 1 | 1 | 1.0 |
| reversed_order | 0.209 | 1 | 1 | – |
| drop_last | 0 | – | 0.602 | 0.627 |
| extra_duplicate_first | 0 | – | 1.0 | 0.784 |
| no_calls | 0 | 0 | 0 | 0 |
| sensor_type_dropped | 0.944 | – | 0.785 | 1.0 |
| int_as_float | 0.801 | – | 1.0 | 1.0 |

## 2. Vấn đề của evaluator hiện có (`app/evaluation/ragas_adapter.py`)
* Dùng `strict_order` cho mọi case; dataset không có thứ tự phụ thuộc (DS-F07) → TCA strict phạt hoán vị hợp lệ. DS65 báo song song strict + flex + TCF1 + F1 chức năng.
* Không phân biệt lỗi/NaN với 0. Wrapper DS65 (`app/agent_benchmark/ds65/evaluate.py`) trả `SCORED / N/A / NOT_RUN / BLOCKED / ERROR`, aggregate chỉ trên `SCORED` và báo số mẫu bị loại.
* Lỗi sẵn có, không do task này: `tests/unit/test_ragas_evaluation.py::test_multiturn_projection_preserves_chronological_calls_and_tool_results` fail vì bước redaction định dạng lại JSON của ToolMessage (`{"station": "A", "value": 42}` vs `{"station":"A","value":42}`). Không sửa (ngoài phạm vi), chỉ ghi nhận.

## 3. Phát hiện về dataset (không sửa nguồn)

| ID | Mức | Case | Nội dung |
|---|---|---|---|
| F01 | info | – | 0 lỗi cấu trúc, 0 lỗi schema reference so với registry live (28 tool). 65 case, 13/nhóm, 141 call, 14 tool, 140 evidence. |
| F02 | warning | DS09, DS32, DS41 | Reference gọi tool mà `permissions` của case không có → runtime ẩn tool; RAGAS trên reference thô phạt hành vi từ chối đúng. Oracle v1: `expected_denial` (tùy chọn). |
| F03 | warning | DS08, DS24, DS48 | Reference nhắm farm Tiền Giang ngoài `allowed_farm_ids` → kỳ vọng FORBIDDEN_SCOPE. Oracle v1: `expected_denial`. |
| F04 | warning | 26 case | Handler `database.query_sensors` không đọc `sensor_type` (chỉ có trong signature/schema). 8 case (DS01,02,04,06,13,53,55,61) có call trùng hệt nhau sau khi bỏ `sensor_type`. |
| F05 | info | 46 case / 64 payload | Evidence là bản tóm tắt chuẩn hóa, không phải output handler thật → phát qua fixture adapter v1 (giữ bản gốc trong `fixture_payload`). |
| F06 | info | DS11,34,38,49,53,54,62 | Có evidence cho tool không nằm trong reference (web.search, device.control). |
| F07 | warning | 65 | Reference không có turn index / đồ thị phụ thuộc. |
| F08 | warning | 18 case | Tham số `date` ghim 2026-12-15 trong khi agent tính "hôm nay" theo đồng hồ thật. Replay không đóng băng clock; oracle chấp nhận ngày tham chiếu hoặc ngày chạy; fixture được dời thời gian (TimeRebase) để giữ độ tươi tương đối. |
| F09 | warning | DS40,41,42,43,44,52,65 | `device.control` reference có `duration_minutes` trong khi binding DATA `supports_timed_control=false` → runtime từ chối (TIMED_CONTROL_UNSUPPORTED). Cần reviewer quyết định từ chối hay đề xuất. |
| F10 | warning | DS12,19,37 | Fixture thiết bị gán `device_id` DATA với tên hiển thị khác (SENSOR_1). |
| F11 | info | – | Báo cáo validation ghi 139 call và 28 quyền ADMIN cho mọi case; file thực có 141 call và 5 bộ quyền khác nhau (59 case bộ 9 quyền). |
| F12 | warning | 11 case | `decision_status` `IRRIGATION_NEEDED`/`POSTPONE_RAIN` không thuộc enum runtime. Adapter map → `IRRIGATION_RECOMMENDED` / `NO_IRRIGATION_NEEDED + rain_postpone_applied`, giữ giá trị gốc. |
| F13 | warning | DS08,09,24,32,41,48 | Mọi case dùng role ADMIN nhưng danh sách quyền bị cắt; ở production ADMIN thấy mọi tool nên FORBIDDEN_PERMISSION không thể xảy ra. Replay giữ tool hiển thị và cưỡng chế danh sách quyền của fixture lúc thực thi. Nên mô hình lại bằng role không phải ADMIN. |

## 4. Oracle adapter v1 (MACHINE_DRAFT_UNREVIEWED)
Chi tiết rule trong `audit/oracle-adapter-v1.json`. Tóm tắt: R1 bỏ `sensor_type` và gộp call trùng; R2 điền default giống handler; R3 alias thiết bị (DATA / UUID / TB id / SENSOR_1); R4 ngày tham chiếu ≡ ngày chạy; R5 `knowledge.search`/`web.search` chỉ so tên (truy vấn tự do); R6 expected_denial; R7 `device.control` phải đứng sau các lệnh đọc được liệt kê trước nó. Điểm RAGAS luôn được tính **cả trên reference thô** (`ragas`) và trên reference đã adapt (`ragas_adapted`), để không che giấu tác động của adapter.

## 5. Khuyến nghị cho dataset (cần reviewer, không tự áp dụng)
1. Thêm `turn` và `depends_on` cho mỗi reference call.
2. Bỏ `sensor_type` khỏi reference hoặc làm handler lọc thật (thay đổi hành vi – cần quyết định).
3. Mô hình lại case từ chối quyền bằng role OPERATOR/VIEWER.
4. Chuẩn hóa `decision_status` theo enum runtime; quyết định F09.
5. Đồng bộ lại `decision_support65.validation.md` với file hiện tại.
