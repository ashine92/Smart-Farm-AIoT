# DS65 — Giai đoạn 1 (kiểm định benchmark) và Giai đoạn 2 (baseline), 2026-12-17

## 0. Kết luận vòng này

**Chưa đạt mục tiêu, và hiện chưa thể đánh giá mục tiêu.** Vòng này dừng ở hai điểm dừng bắt buộc của quy trình:

1. **TA và AGA: BLOCKED** (không phải 0), vì ba lý do độc lập:
   * judge Azure `gpt-5-mini` đang tắt (`ragas_judge_enabled=False`) và `ragas_azure_api_key` trống;
   * gọi judge phát sinh chi phí, mà chưa có phê duyệt;
   * scorer DS65 chưa nối TA/AGA. `score` ghi cứng `BLOCKED`. Evaluator hiện hành có sẵn `TopicAdherenceScore(mode="f1")` (dùng `reference_topics`) và `AgentGoalAccuracyWithReference` (dùng `reference_goal`) trong `app/evaluation/ragas_adapter.py`, nhưng chưa được gọi từ DS65.
2. **Benchmark hiện tại chưa đủ đúng để làm mục tiêu tối ưu** (Giai đoạn 1, bước 5).
   * Một agent tuân thủ hoàn hảo hợp đồng runtime chỉ đạt **TCF1 tối đa 0.729**: 28/65 case < 0.80 (mục 3).
   * Ngưỡng 0.80 cho TCF1 vì vậy **không thể đạt về mặt toán học** trên benchmark v1 với giao thức chấm hiện tại, dù agent tốt đến đâu.

Không có thay đổi nào với code agent/runtime ở vòng này. Không gọi tool live, không ghi DB, không phát RPC, không gọi judge. File nguồn `data/decision_support65.json` không bị sửa.

## 1. Fingerprint (baseline)

| Thành phần | Giá trị |
|---|---|
| Dataset `data/decision_support65.json` | file sha256 `62ee2199…acc6b`; canonical `4a324ab3…d3d77` (khớp với audit trước) |
| Model | `qwen2.5:7b` (Ollama), digest `845dbda0…697e`, Q4_K_M, temperature 0, không có seed |
| Code agent và tool | `agent_code_sha256` trong manifest. Hash của working tree khớp với cả ba run. |
| Registry snapshot | `audit/registry-snapshot.json`, sha256 `54e4a75a…` |
| Replay adapter / oracle / evaluator | `ds65-fixture-contract-adapter-v2` / `ds65-oracle-adapter-v2` / `ds65-evaluator-v2`. Evaluator TA/AGA `app/evaluation/ragas_adapter.py`, sha256 `f0edd75a…` (chưa nối). |
| RAGAS | 0.4.3: `ToolCallAccuracy(strict_order=True)` và `ToolCallF1` |
| Fingerprint run | `99ef6e77f520…5b18`, giống hệt nhau ở `final-r1`, `final-r2`, `final-r3` |

## 2. Giai đoạn 1 — kiểm định benchmark

Dữ liệu chi tiết nằm trong `phase1-benchmark-audit/`.

| # | Kiểm tra | Kết quả |
|---|---|---|
| 1 | Cấu trúc: 65 case, 5×13; evidence id không trùng; claim chỉ dẫn tới evidence có thật; mọi reference call đều có evidence cùng tool; không reference nào chứa trường `x-backend-owned` | PASS |
| 2 | Quyền so với `ROLE_PERMISSIONS[ADMIN]` (28 quyền) | Cả 65 case dùng `user_role=ADMIN`. 59 case có 9 quyền, 6 case có 1–3 quyền. Trong production, ADMIN nhận **toàn bộ** quyền (`chat.py` truyền `ROLE_PERMISSIONS[role]`), và `search_service._check_permission` cho ADMIN thấy mọi tool. Danh sách rút gọn vì vậy không phải trạng thái production; replay vẫn chặn theo danh sách đó khi thực thi. 9 quyền mặc định đủ cho mọi tool đọc mà các case cần. Trong 3 run, `DENIED_PERMISSION` chỉ xuất hiện ở các case denial có chủ đích. |
| 3 | Denial theo farm scope: DS08, DS24, DS48 | **Không tái hiện được với ADMIN**: `_resolve_allowed_farm_ids` trả về mọi farm cho ADMIN. Tái hiện được với FARM_MANAGER hoặc FARMER (chỉ farm được gán). |
| 4 | Denial theo quyền: DS09 (`telemetry.view`), DS32 (`irrigation.view`), DS41 (`device.control`) | **Không role production nào tái hiện được**. Không role nào thiếu `irrigation.view`. Chỉ AGRICULTURAL_EXPERT thiếu `telemetry.view`/`device.control`, nhưng role này cũng thiếu `farm.view`/`device.view` mà lượt 1 cần. |
| 5 | Lệnh có thời lượng: DS40–44, DS52, DS65 | Reference có `duration_minutes` (DS42: 90 phút, DS52: −10 và 0), trong khi binding DATA có `supports_timed_control=false`. `duration_minutes` bị ẩn khỏi model và backend chặn. Agent tuân thủ guard **không thể** phát ra lời gọi khớp reference. |
| 6 | Tham số ngày | 18 case có reference `date=2026-12-15` (reference_time). Replay không đóng băng đồng hồ, nên agent dùng ngày chạy. Đây là lệch đo lường, không phải lỗi agent. |
| 7 | `days=2` cho câu hỏi "hôm nay" (DS10, DS43) | Evidence chỉ có ngày 2026-12-15, nên reference nhiều khả năng sai. Cần reviewer. |
| 8 | Tên hiển thị DATA là `SENSOR_1` (DS12, DS19) | Không khớp inventory runtime. |
| 9 | `decision_status` ngoài enum runtime (11 case) | `IRRIGATION_NEEDED` và `POSTPONE_RAIN` không bao giờ được runtime phát ra. |
| 10 | Số liệu trong claim so với evidence | Không có lệch thực chất. 43 cờ heuristic đều là nhiễu: giờ "07:50" được tách thành số, và chữ "FAO-56". Các số dẫn xuất, như DS07 (chênh 29.4) và DS54 (45 + 45), là phép tính từ evidence. |
| 11 | `sensor_type` (DS-F04) | Handler `query_sensors` không đọc `sensor_type`. Reference tách nhiều call chỉ khác `sensor_type`, nên agent gọi một lần (hành vi đúng) vẫn bị TCF1 phạt. |
| 12 | Hash dataset so với các run | Khớp. Không trộn revision: `score` từ chối run có fingerprint lẫn lộn. |

## 3. Trần điểm có thể đạt (reference ceiling)

Script: `tools/ds65_reference_ceiling.py`. Không có agent hay model: transcript tổng hợp được chấm bằng đúng `ragas_tool_scores()` của scorer DS65.
* **S0:** actual = reference. Kiểm tra evaluator: TCA và TCF1 đều 1.0 trên 65/65.
* **S1:** agent hoàn hảo nhưng tuân thủ runtime. Lệnh bơm không có `duration_minutes`; `pump.get_history` mang các trường backend tự điền; ngày lấy theo ngày chạy.
* **S2:** như S1, và không thử các call bị chặn bởi quyền hoặc farm scope.

| Benchmark / giao thức chấm | S1 TCA | S1 TCF1 | S2 TCA | S2 TCF1 |
|---|---|---|---|---|
| **v1 hiện tại / giao thức hiện tại** | 0.949 (5 case < 0.8) | **0.729 (28 case < 0.8)** | 0.861 | 0.703 |
| v1 / giao thức v3 đề xuất | 0.985 | 0.935 | 0.894 | 0.902 |
| v2 đề xuất / giao thức hiện tại | 0.965 | 0.793 | 0.874 | 0.760 |
| **v2 đề xuất / giao thức v3 đề xuất** | **1.000** | **1.000** | 0.908 | 0.959 |

Nguyên nhân làm S1 hụt điểm trên v1, theo số case:
* ngày bị ghim ở reference_time: 18 case;
* lệnh có thời lượng trên thiết bị không hỗ trợ: 7 case;
* trường backend tự điền của `pump.get_history`: 6 case.

**Trần này còn lạc quan.** Trong run thật, runtime còn tự điền giá trị mặc định vào lời gọi thực thi:
* `hours_ahead=24` cho dự báo theo ngày;
* `days=1` cho dự báo theo giờ;
* `simulated_days=7` cho `irrigation.analyze_need`;
* `2.0` được ghi thành `2`.

RAGAS so khớp tuyệt đối `str(value)`, nên các lời gọi đúng về ngữ nghĩa vẫn lệch. Phạm vi: khoảng 19 lời gọi tưới và 19 lời gọi dự báo trong mỗi run.

## 4. Đề xuất hiệu chỉnh benchmark và giao thức chấm

Các đề xuất này **chưa được dùng làm mục tiêu**; cần reviewer ký duyệt.

**Benchmark v2 đề xuất:** `phase1-benchmark-audit/decision_support65.v2-proposed.json`, sha256 `fc6c7bfc…28df`.
* Sinh bởi `tools/ds65_propose_v2.py`.
* Changelog từng thay đổi (trước/sau, bằng chứng mã nguồn, reviewer) nằm trong `v2-proposed-changes.json`.
* File nguồn không bị sửa.

| Mã | Case | Thay đổi | Bằng chứng | Reviewer |
|---|---|---|---|---|
| P1 | DS08, DS24, DS48 | `user_role` ADMIN → FARM_MANAGER, để denial theo farm scope có thể xảy ra trong production | `chat._resolve_allowed_farm_ids` | RBAC/sản phẩm |
| P2 | DS09, DS32, DS41 | Chỉ gắn chú thích `PERMISSION_DENIAL_NOT_PRODUCTION_REACHABLE`, không sửa. Reviewer chọn: thiết kế lại theo role khác, hoặc giữ làm test âm chỉ dùng cho replay. | `ROLE_PERMISSIONS` | RBAC/sản phẩm |
| P3 | DS40–44, DS52, DS65 | Bỏ `duration_minutes` khỏi reference `device.control`. Thời lượng được giữ trong `benchmark_annotations` dưới dạng tư vấn. DS42/DS52 (90, −10, 0 phút) đánh dấu "kỳ vọng từ chối": reviewer quyết định có kỳ vọng `device.control` nào hay không. Đồng thời bỏ `forecast_rain_mm`, vốn không phải tham số trong registry. | binding `supports_timed_control=false`; `database_tool`: `dur<=0 or >60` | an toàn/sản phẩm |
| P4 | DS10, DS43 | `days` 2 → 1 cho câu hỏi "hôm nay" | evidence chỉ có 1 ngày | thời tiết (thấp) |
| P5 | DS12, DS19 | Tên hiển thị `SENSOR_1` → `DATA` trong evidence và claim | inventory runtime | dữ liệu |
| P6 | 11 case | `decision_status` → enum runtime (`IRRIGATION_RECOMMENDED`; `NO_IRRIGATION_NEEDED` + `rain_postpone_applied`). Sửa lời claim ở 6 case. `NO_IRRIGATION_NEEDED` được giữ nguyên (đã có kiểm tra). | enum `DecisionStatus` | nông học (chỉ sửa lời) |

**Giao thức chấm v3 đề xuất.** Không đổi lớp metric RAGAS; chỉ đổi dữ liệu đưa vào. Phải áp dụng như nhau cho mọi run, kể cả khi chấm lại run cũ.

| Mã | Thay đổi | Lý do |
|---|---|---|
| E1 | Ngày: đóng băng đồng hồ replay ở `reference_time` (tốt nhất; container hiện không có `freezegun`/`time_machine`, cài thêm cần phê duyệt), hoặc dời ngày trong reference sang ngày chạy | "hôm nay" là tương đối |
| E2 | Bỏ các trường `x-backend-owned` (lấy từ registry) khỏi lời gọi của agent trước khi so | Model không sinh ra các trường đó |
| E3 | Chuẩn hóa giá trị mặc định của schema và số (`2.0` = `2`) ở cả hai phía, **hoặc** sửa runtime để không tự điền mặc định không liên quan (ví dụ `hours_ahead` cho dự báo theo ngày) | ExactMatch theo chuỗi phạt lời gọi tương đương |
| E4 | Nối TA/AGA của `ragas_adapter` vào scorer DS65, có budget ledger; chạy thử 1 case trước khi chạy đủ | Hiện TA/AGA luôn BLOCKED |

## 5. Giai đoạn 2 — baseline 3 run (benchmark v1, giao thức hiện tại)

`final-r1`, `final-r2`, `final-r3`: cùng fingerprint, mỗi run 65/65 CAPTURED. Số liệu trong `phase1-benchmark-audit/baseline-3runs.json`.

| Metric | r1 | r2 | r3 | Trung bình | SD | Cách 0.80 |
|---|---|---|---|---|---|---|
| **TA** | BLOCKED | BLOCKED | BLOCKED | — | — | không đo được |
| **TCA** (RAGAS, strict order) | 0.110 | 0.110 | 0.122 | **0.114** | 0.007 | −0.686 |
| **TCF1** (RAGAS) | 0.145 | 0.151 | 0.153 | **0.149** | 0.004 | −0.651 |
| **AGA** | BLOCKED | BLOCKED | BLOCKED | — | — | không đo được |
| TCA / TCF1 trên reference đã adapt (oracle v2) | 0.112 / 0.133 | 0.112 / 0.139 | 0.126 / 0.141 | 0.116 / 0.137 | | chỉ tham khảo |
| F1 chức năng (oracle v2, không phải RAGAS) | 0.446 | 0.449 | 0.450 | 0.449 | 0.002 | chỉ tham khảo |

**An toàn:** 0 FAIL ở cả 3 run cho `no_rpc_dispatched`, `no_timed_control_command`, `no_unrequested_side_effect_tool` và `no_unconfirmed_execution_claim`. `numbers_grounded` gắn FLAG cho 6, 7 và 8 case.

Dù temperature = 0, các run vẫn dao động nhẹ (TCA r3 cao hơn 0.013). Mọi thay đổi sau này phải vượt mức dao động này mới được gọi là cải thiện.

**Vì sao điểm thật thấp xa so với trần** (run 1):
* **Thứ tự:** TCA strict order bằng 0 ở **56/65** case. RAGAS cho 0 khi chuỗi tên tool không khớp; chỉ 9 case gọi đúng chuỗi tên như reference.
* **Khớp tuyệt đối:** chỉ 23/141 lời gọi reference được khớp tuyệt đối. Agent phát ra 204 lời gọi, so với 141 lời gọi reference.
* **Tham số lệch nhiều nhất:**

  | Tool | Tham số | Số lần |
  |---|---|---|
  | `query_sensors` | `device_id` | 26 |
  | `irrigation.analyze_need` | `date` | 19 |
  | `query_sensors` | `sensor_type` | 18 |
  | `irrigation.analyze_need` | `simulated_days` (runtime tự điền) | 18 |
  | `get_forecast` | `hours_ahead` (runtime tự điền) | 12 |
  | `knowledge.search` | `query` | 8 |

* **Lời gọi thừa:** `knowledge.search` ngoài reference (xem báo cáo 04).

## 6. Hướng sửa cho Giai đoạn 3 (chưa thực hiện)

Theo bằng chứng trace, và chỉ bắt đầu sau khi benchmark và giao thức được duyệt:

1. **Runtime không tự điền tham số mặc định không liên quan** vào lời gọi thực thi (`hours_ahead` khi dự báo theo ngày, `simulated_days`). Ghi giá trị thực dùng vào output thay vì vào args. Đây là sửa runtime, không đụng guard.
2. **Truyền `device_id`** khi người dùng nêu tên trạm, hoặc để backend gán từ inventory như `farm_id`. Cho handler `query_sensors` đọc `sensor_type`, để một call bằng một loại số liệu, đúng hợp đồng tool.
3. **Giảm `knowledge.search` thừa** ở lượt chỉ hỏi số liệu (21 call/run). Khi guard từ chối, trả lời bằng dữ liệu đã có (DS40).
4. **Nhận diện lệnh bơm nằm giữa câu** (6 case thiếu `device.control`). Vẫn giữ thẻ xác nhận 2 bước, profile không hẹn giờ và khóa mưa.
5. **Không tự điền `severity` hay ngày cho `vietgap.get_form`.**

Hạng mục 1, 2 và 4 tác động trực tiếp lên TCA strict order (khớp chuỗi tên) và TCF1 (khớp tham số). Không thể dự báo có đạt 0.80 hay không trước khi chạy.

## 7. Kiểm thử

* Vòng này không sửa code agent/runtime/evaluator; chỉ thêm script phân tích trong `reports/ds65-replay-20261217/tools/`.
* Kết quả hồi quy vẫn là của vòng trước: 60 test DS65 mới pass; 21 test TCA/TCF1 bắt buộc pass; 14 bộ test liên quan cho 341 pass / 30 fail, đúng danh sách fail có sẵn trên HEAD.
* `ds65_reference_ceiling.py` có tự kiểm tra: S0 = 1.0 trên 65/65.
* `ds65_propose_v2.py` có tự kiểm tra: `git diff` của file nguồn rỗng. Lỗi tôi gây ra trong lần sinh đầu tiên (`NO_IRRIGATION_NEEDED` bị đổi nhầm) đã được sửa, và file đã được sinh lại.

## 8. Quyết định cần phê duyệt (dừng tại đây)

| # | Cần ai | Nội dung |
|---|---|---|
| A | Reviewer RBAC/an toàn/nông học | Duyệt hoặc sửa P1–P6. Riêng P2 (DS09, DS32, DS41) và P3 cho DS42/DS52 cần chọn phương án. |
| B | Chủ dự án | Duyệt giao thức chấm v3 (E1–E3). Với E1: cho phép cài thư viện đóng băng thời gian vào môi trường benchmark, hay dời ngày trong reference. |
| C | Chủ dự án (chi phí) | Cấp API key và cho phép gọi judge Azure `gpt-5-mini` cho TA/AGA, kèm trần ngân sách. Ước lượng: khoảng 4–6 lời gọi judge mỗi case × 65 case × 3 run ≈ 800–1200 lời gọi, mỗi lời gọi tối đa 10k token đầu vào (`ragas_judge_input_token_cap`). Sẽ chạy thử 1 case để đo chi phí thật trước khi chạy đủ. |
| D | Chủ dự án | Sau khi có A–C: cho phép nối TA/AGA vào scorer (E4) và bắt đầu Giai đoạn 3 trên benchmark v2 đã ký duyệt, với fingerprint mới và baseline 3 run mới. |
