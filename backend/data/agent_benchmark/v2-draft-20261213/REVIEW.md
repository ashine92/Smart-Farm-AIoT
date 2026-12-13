# Agent65 v2: draft để review độc lập

Chưa có chuyên gia hoặc người có thẩm quyền phê duyệt bộ này. Không freeze, capture hoặc chấm chính thức trong lượt triển khai.

- Dataset: `scenarios65.draft.json`, version `agent65-v2-draft-1`, đủ65 ca và giữ8 tool.
- Mapping: `canonicalization.draft.json`, lấy3 cặp internal/TB ID từ inventory đã lưu trước capture, không lấy từ actual calls hay điểm số.
- Các reference call/goal còn là draft. Đặc biệt cần review AG08 (`ALL`/bỏ filter), AG12 (query không chỉ rõ24giờ), AG37/61 (window/channel do backend bind), AG56–58 (input preflight không phải một execution).
- Topics được lấy từ domain của reference tool và ý định được phép của tình huống, không lấy title. Reviewer cần xác nhận tính đầy đủ và mức hẹp của từng bộ topics; không thêm mọi domain để tăngTA.

## Quy tắc canonicalization đề xuất

| Quy tắc | Áp dụng | Không được biến đổi |
|---|---|---|
| Internal/TB ID | Chỉ `query_sensors` và `pump.get_history`, cùng farm, có mapping inventory duy nhất | Target khác, farm khác, thiếu device_id, `ALL`/thiếu target |
| Sensor argument alias | `air_temperature -> temperature`, `air_humidity -> humidity`, `pH -> ph`, `EC -> ec` trong namespace argument `database.query_sensors.sensor_type` | Không áp dụng cho raw ThingsBoard telemetry key; `temperature` của firmware có thể là nhiệt độ đất |
| Granularity | Daily bỏ hours_ahead; hourly bỏ days, áp dụng cùng quy tắc hai phía | Không đổi granularity, days của daily hoặc hours_ahead của hourly |
| Alarm empty filter | `severity=""` tương đương thiếu filter theo handler hiện tại | Không xóa severity có nội dung, kể cả `all` chưa có contract được review |
| Các trường khác | Giữ nguyên | status=active, hours1/24, start/end, area/flow sai, thứ tự và số execution |

Không thay công thức RAGAS. Raw metrics vẫn là kết quả chính trong `report.json`/CSV. Nếu mapping được duyệt và truyền rõ khi score, `canonical-report.json` và trường `canonical_metrics` được xuất riêng, có version/hash. F1 tập rỗng cả hai phía vẫnN/A theo adapter hiện có. Chênh lệch có ý nghĩa không bị che bởi redaction ở nhánh metric cấu trúc; TA/AGA dùng input đã redact.

## Điều kiện trước freeze/score

1. Reviewer độc lập đối chiếu từngquery, goal, topic, schema/default, quyền, inventory và các bước UI; ghi hồ sơ review, không dùng actual làmoracle.
2. Profile v2 cần `reviewed_by`, `reviewed_at`, `reference_review_status="APPROVED_BY_INDEPENDENT_REVIEWER"`, `review_record` trỏ hồ sơ review thật. Không tự điền các giá trị này để vượtgate.
3. Mapping dùng cho canonical scoring cũng cần status phê duyệt, `reviewed_by` và `review_record` thật. Không chỉ đổiDRAFT thànhAPPROVED khi chưa review.
4. Chọn dataset bằng `--dataset`; default v1 vẫn giữ để tương thích caller cũ. Tạo manifest/run/tag mới, không ghi đè baseline.
5. Full evidence directory phải được dùng chung giữa backend và runner qua `TOOL_EVIDENCE_DIR` (mặc định `storage/tool_evidence`, tính từ backend cwd). Runner kiểm tra UUID/hash/tool/args trước khi dùng. Không có full receipt thì ghi trace-only/compacted; không dựng phần thiếu.
6. V2 chặn TA/AGA khi có execution mà thiếu full redacted evidence; TCA/F1 và trạng tháiBLOCKED vẫn được báo. Kiểm tra kích thước prompt offline trước khi cho phép paid judge; full evidence có thể vượt cap hiện có. Không tăngcap/chi phí hoặc bỏ evidence ngầm.

## Kế hoạch sau khi được duyệt, chưa thực thi

- Sửa phép đo: tái sử dụng capture khóa chỉ khi evidence đủ, source/reference policy phù hợp và reviewer phê duyệt. Giữ score tag cũ để đối chiếu.19 capture thiếu output không được tự phục hồi hoặc gọi lại judge như thể đã có đủ nguồn.
- Sửa agent: capture mới AG25/32/35; AG30/31/36; AG37/61; AG09/60; AG51/52; AG34/65; renderer AG13/19/20–22/24/29/64. Giữ Qwen2.5:7b và cùng phạmvi tool.
- AG56–58: chuẩn bị đầu vào thật và operator, kiểm chứng UI/input/resume riêng; regression offline không thay thế bước này.
-15 ca live: chỉ lên lịch riêng khi có ủy quyền, đúngactor, operator, receipt/absence và observed telemetry mới đúng target/channel. Không dùng RPC ack hoặc câu trả lời assistant làm physical PASS.
- So sánh matched cases trước/sau trên cùng bộ hợp lệ; báo coverage đủ65 ca,5 nhóm, null/lỗi, raw/canonical tách biệt, usage và reservation. Không dự báo điểm tăng.
