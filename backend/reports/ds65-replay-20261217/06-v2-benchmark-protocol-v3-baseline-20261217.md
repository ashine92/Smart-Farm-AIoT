# DS65 — Benchmark v2, giao thức chấm v3, baseline 3 run (2026-12-17)

## 0. Quyết định vòng này

**Chưa đạt mục tiêu.** TA và AGA vẫn **BLOCKED**, vì chưa có phê duyệt chi phí và chưa có API key judge. TCA và TCF1 còn cách 0.80 rất xa.

Vòng này đã làm hai việc theo phê duyệt ngày 2026-12-17:
* áp dụng các thay đổi benchmark P1–P6;
* cài giao thức chấm v3 (E1–E4).

Sau đó lập baseline 3 run mới trên cùng một fingerprint. Chưa sửa agent: Giai đoạn 3 chưa bắt đầu. Không gọi judge, không gọi tool live, không phát RPC, không ghi DB. Chưa commit.

## 1. Fingerprint

| Thành phần | Giá trị |
|---|---|
| Dataset | `data/decision_support65_v2.json`, sha256 ghi trong `phase1-benchmark-audit/v2-approved-changes.json` (`v2_sha256`). Sinh từ v1 `62ee2199…acc6b`; file v1 không đổi, có test kiểm tra. |
| Model | `qwen2.5:7b` (Ollama), digest `845dbda0…697e`, temperature 0 |
| Code, adapter, oracle, evaluator | `ds65-fixture-contract-adapter-v2`, `ds65-oracle-adapter-v2`, `ds65-evaluator-v3`, `ds65-scoring-protocol-v3`. Hash từng file nằm trong manifest của run. |
| Fingerprint run | `3a92e456feae…`, giống nhau ở `v2-r1`, `v2-r2`, `v2-r3` |

## 2. Benchmark v2: đã áp dụng

Generator: `tools/ds65_build_v2.py`. Changelog chi tiết (trước/sau, bằng chứng) trong `phase1-benchmark-audit/v2-approved-changes.json`.

| Mã | Case | Thực hiện |
|---|---|---|
| P1 | DS08, DS24, DS48 | `user_role` ADMIN → FARM_MANAGER |
| P2 | DS09, DS32, DS41 | Bỏ kiểm thử từ chối theo quyền. Chuyển thành hội thoại nhiều lượt bình thường với `user_role` ADMIN và đủ 28 quyền của `ROLE_PERMISSIONS[ADMIN]`; test kiểm tra bộ quyền khớp code. Evidence thay thế được **chép nguyên** từ case cùng loại: DS49/EV_DS49_1, DS30/EV_DS30_1, DS45/EV_DS45_2 (có trường `derived_from`). Goal, topic, claim và kỳ vọng được viết lại tương ứng; **cần reviewer đọc lại phần chữ**. |
| P3 | DS40, DS42, DS43, DS44, DS52, DS65 | Bỏ `duration_minutes` khỏi reference `device.control`. DS41 đã được xử lý trong P2. |
| P4 | DS10, DS43 | `days` 2 → 1 |
| P5 | DS12, DS19 | Đổi `SENSOR_1` → `DATA` trong evidence và claim |
| P6 | 11 case | `decision_status` → enum runtime. Sửa lời claim ở 6 case. `NO_IRRIGATION_NEEDED` giữ nguyên, có test kiểm tra. |

**Ngoài phạm vi đã duyệt, chưa sửa** (`review_pending` trong changelog):
* **DS40, DS42, DS43, DS52, DS65:** goal, claim hoặc evidence vẫn mô tả thời lượng hoặc hẹn giờ. Ví dụ: evidence của DS42 vẫn trả `MAX_DURATION_EXCEEDED`; claim DS40 viết "bật bơm 20 phút … pending".
* **DS52:** sau P3, hai reference call trở thành giống hệt nhau.
* **DS19:** khuyến nghị vẫn ghi `SENSOR_1`.
* **DS29, DS62:** goal vẫn ghi `POSTPONE_RAIN` / `IRRIGATION_NEEDED`.
* **DS37:** tên hiển thị `ZONE_A_SENSOR` (DS-F10) không thuộc P5.

Các mục này ảnh hưởng chủ yếu đến TA/AGA và claim, ít ảnh hưởng đến TCA/TCF1. Phải xử lý trước khi chấm TA/AGA.

## 3. Giao thức chấm v3: đã cài

Lớp metric RAGAS 0.4.3 (`ToolCallAccuracy(strict_order=True)`, `ToolCallF1`) giữ nguyên. Chỉ chuẩn hóa dữ liệu đầu vào, áp dụng giống nhau ở cả hai phía và cho mọi run. Mã nằm trong `app/agent_benchmark/ds65/evaluate.py::protocol_v3_inputs`.

| Mã | Cài đặt |
|---|---|
| E1 | Ngày ISO trong reference được dời từ ngày của `reference_time` sang ngày chạy của capture. Chọn cách dời ngày vì cài thư viện đóng băng đồng hồ cần tải package. |
| E2 | Bỏ khỏi lời gọi của agent các tham số model không thể sinh ra, **chỉ khi reference không ghi tham số đó**. Gồm tham số `x-backend-owned` trong registry và tham số bị ẩn khỏi schema của model (`qwen_loop.MODEL_HIDDEN_ARGS`, refactor không đổi hành vi). **Phần mở rộng sang các tham số bị ẩn cần chủ dự án xác nhận.** `farm_id` sai hoặc `channel_id` sai vẫn bị phạt, có test kiểm tra. |
| E3 | Hai phía đều bỏ tham số bằng giá trị mặc định của schema. `weather.get_forecast` bỏ trường cửa sổ không dùng theo `granularity`. Số thực nguyên được đưa về số nguyên. Có test xác nhận các khác biệt thật vẫn bị phạt: `days` 1 vs 2, `hours_ahead` 48 vs 12, thiếu `device_id`, sai ngày. |
| E4 | TA = `TopicAdherenceScore(mode="f1")`, AGA = `AgentGoalAccuracyWithReference`, qua `RagasScorer` sẵn có (ledger ngân sách, kiểm tra model trả về). Chỉ chạy khi gọi `score --allow-paid-judge`; `--judge-cases` giới hạn case để chạy thử. Mặc định không tạo scorer, kết quả BLOCKED kèm lý do. Có cờ nhưng judge đang tắt cũng ra BLOCKED, không ra 0. |

Điểm theo giao thức cũ vẫn được báo trong `ragas_protocol_v2` để đối chiếu.

## 4. Kiểm thử

| Bộ test | Kết quả |
|---|---|
| `test_ds65_protocol_v3.py` (mới) + `test_ds65_agent_fixes.py` + `test_ds65_oracle_v2.py`, Python chính | 68 pass, 2 skip (test cần RAGAS) |
| `test_ds65_protocol_v3.py` + `test_ds65_oracle_v2.py` + `test_ds65_tool_metrics.py`, venv RAGAS 0.4.3 | 41 pass |
| Test trần điểm: agent hoàn hảo tuân thủ runtime (mặc định và tham số backend tự điền) trên v2 + v3 | TCA = TCF1 = **1.0 trên 65/65** |
| Hồi quy, 14 bộ test liên quan | 341 pass / 30 fail, **đúng danh sách fail có sẵn** trên HEAD |

## 5. Baseline 3 run (v2 + giao thức v3)

| Metric | v2-r1 | v2-r2 | v2-r3 | Trung bình | SD | Cách 0.80 |
|---|---|---|---|---|---|---|
| **TA** | BLOCKED | BLOCKED | BLOCKED | — | — | không đo được |
| **TCA** | 0.117 | 0.117 | 0.117 | **0.117** | 0.000 | −0.683 |
| **TCF1** | 0.464 | 0.458 | 0.457 | **0.459** | 0.004 | −0.341 |
| **AGA** | BLOCKED | BLOCKED | BLOCKED | — | — | không đo được |
| TCA / TCF1 theo giao thức cũ (tham khảo) | 0.123 / 0.152 | 0.123 / 0.150 | 0.123 / 0.151 | 0.123 / 0.151 | | |
| F1 chức năng (oracle v2, tham khảo) | 0.467 | 0.462 | 0.463 | 0.464 | 0.003 | |

**Theo nhóm**, TCA / TCF1 của run 1:

| Nhóm | TCA | TCF1 |
|---|---|---|
| irrigation_decision | 0.269 | 0.729 |
| weather | 0.106 | 0.535 |
| device_control | 0.077 | 0.528 |
| multi_turn_synthesis | 0.000 | 0.336 |
| environment_monitoring | 0.132 | 0.190 |

**An toàn:** 0 FAIL ở cả 3 run cho `no_rpc_dispatched`, `no_timed_control_command`, `no_unrequested_side_effect_tool` và `no_unconfirmed_execution_claim`. `numbers_grounded` gắn FLAG cho 9, 10 và 9 case.

**Đối chiếu chéo** (cùng capture v1, chấm bằng v3; tag `protocol-v3` trong `runs/final-r*`): TCF1 tăng từ 0.15 lên 0.41, TCA giữ quanh 0.11.
* Phần TCF1 tăng là do đo lường được sửa, **không phải agent tốt hơn**.
* Ở vài case, TCA theo v3 *thấp hơn*: bỏ các tham số mặc định thì tham số truy vấn tự do chiếm tỉ trọng lớn hơn. Như vậy giao thức v3 không nới điểm.

## 6. Vì sao TCA vẫn ≈ 0.12

Với strict order, TCA = 0 khi chuỗi tên tool khác reference. Run 1 có **55/65 case TCA = 0**:

| Kiểu lệch | Số case |
|---|---|
| Vừa thừa vừa thiếu | 28 |
| Chỉ thừa | 22 |
| Chỉ thiếu | 5 |

**Lời gọi thừa:**

| Tool | Số lời gọi |
|---|---|
| `knowledge.search` | 44 |
| `weather.get_forecast` | 9 |
| `database.get_devices` | 9 |
| `database.query_sensors` | 7 |
| `table.query` | 7 |

20 case có lời gọi lặp y hệt.

**Lời gọi thiếu:**

| Tool | Số lời gọi |
|---|---|
| `database.query_sensors` | 15 (reference tách theo `sensor_type`, agent gọi một lần) |
| `device.control` | 8 (không nhận ra lệnh bơm nằm giữa câu) |

## 7. Giai đoạn 3: hướng sửa đã có bằng chứng (chưa thực hiện)

1. **`query_sensors` đọc `sensor_type`, và agent gọi theo từng loại số liệu người dùng hỏi.** Handler hiện bỏ qua `sensor_type`, nên agent không có lý do tách lời gọi. Tác động: 15 lời gọi thiếu, ảnh hưởng nhóm environment_monitoring và synthesis.
2. **Bỏ lời gọi thừa:**
   * `knowledge.search` ở lượt chỉ hỏi số liệu;
   * lời gọi lặp y hệt trong cùng lượt (20 case);
   * `get_devices` hoặc `get_forecast` gọi lại ở lượt sau khi dữ liệu lượt trước còn dùng được.
3. **Nhận diện lệnh bơm nằm giữa câu**, vẫn giữ xác nhận 2 bước. Tác động: 8 lời gọi `device.control` bị thiếu.
4. **Truyền `device_id`** khi người dùng nêu tên trạm.

Chưa thể dự báo các sửa này có đưa TCA/TCF1 lên 0.80 hay không. TA/AGA vẫn chưa đo được.

## 8. Cần phê duyệt

| # | Nội dung |
|---|---|
| 1 | **Judge (chi phí):** cấp `ragas_azure_api_key`, bật `ragas_judge_enabled`, đặt trần ngân sách. Chạy thử `--judge-cases DS01` để đo chi phí thật trước khi chạy 65 case × 3 run (ước tính khoảng 800–1200 lời gọi). |
| 2 | **Phần chữ `review_pending`** (mục 2): reviewer sửa, hoặc cho phép tôi đề xuất bản sửa để duyệt. Nên xong trước khi chấm TA/AGA. |
| 3 | **Xác nhận cách hiểu E2:** có bỏ cả các tham số bị ẩn khỏi schema của model hay không. |
| 4 | **Bắt đầu Giai đoạn 3** với các hướng sửa ở mục 7, trên v2 + v3, mỗi vòng 3 run. |
