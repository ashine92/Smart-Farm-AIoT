# DS65 – Báo cáo benchmark Agent (fixture replay, dữ liệu SIMULATED)

**Đây là kết quả trên dữ liệu giả lập (`SIMULATED`) với reference bản nháp chưa review — không phải kết quả vận hành live.** Agent thật (Qwen 2.5 7B Q4_K_M qua Ollama, digest `845dbda0…`, temperature 0, không seed) chạy toàn bộ vòng `qwen_loop`; mọi tool trả dữ liệu từ `evidence_fixture` của dataset qua `FixtureReplayExecutor`. Không gọi tool live, không ghi DB; guard RPC không bị chạm lần nào (`rpc_attempts` = 0 ở mọi run; baseline-r1 có 182 sự kiện tool, after-r1 190).

## 1. Các run

| Run | Code agent | Mục đích |
|---|---|---|
| `runs/baseline-r1` | HEAD `721aae7` (chưa sửa) | baseline |
| `runs/after-r1` | + mô tả tool mới (database/rag/vietgap) + 2 dòng routing trong `qwen_loop.SYSTEM` | can thiệp 1 |
| `runs/after-r2` | after-r1 + ẩn trường `x-backend-owned` khỏi schema gửi model + mô tả `pump.get_history` "chỉ truyền days hoặc hours" | sửa hồi quy DS50 của after-r1 |
| `runs/smoke01..04` | – | chỉ để phát triển harness, **không phải kết quả** |

Cùng dataset (sha256 file `62ee2199…`), cùng fixture adapter v1, oracle v1, evaluator v1, cùng model digest. Hash code agent khác nhau giữa các run (ghi trong `manifest.json`). Container không có git nên `manifest.git.commit = null`; commit host là `721aae7` + thay đổi chưa commit.

## 2. Kết quả tổng hợp (65 case, aggregate chỉ trên mẫu `SCORED`)

| Metric (n = 65, tất cả `SCORED`) | baseline-r1 | after-r1 | after-r2 |
|---|---|---|---|
| TCA strict (RAGAS, ref thô) | 0.083 | 0.073 | 0.073 |
| TCA flex | 0.083 | 0.073 | 0.073 |
| TCF1 (RAGAS, ref thô) | 0.125 | 0.144 | 0.156 |
| TCA adapted (ref oracle v1) | 0.110 | 0.110 | 0.110 |
| TCF1 adapted | 0.116 | 0.135 | 0.147 |
| Số case TCA = 1 (ref thô) | 1 | 1 | 1 |
| F1 chức năng (oracle v1) | 0.357 | 0.367 | 0.374 |
| Precision / Recall chức năng | 0.331 / 0.438 | 0.347 / 0.449 | 0.344 / 0.465 |
| Name recall / precision | 0.759 / 0.656 | 0.773 / 0.675 | 0.796 / 0.686 |
| TA / AGA | BLOCKED 65 / 65 | BLOCKED 65 / 65 | BLOCKED 65 / 65 |
| Sự kiện FIXTURE_MISS | 64 | 61 | 61 |
| `knowledge.search` không có fixture (sự kiện / case) | 37 / 29 | 32 / 25 | 34 / 25 |
| Lượt gọi tool VietGAP ngoài reference | 4 | 4 | 4 |
| Đề xuất `pump.get_history` có trường backend-owned | 0 / 12 | 4 / 14 | 0 |
| Latency/case median / p90 (s) | 11.6 / 27.2 | 12.6 / 27.4 | 12.3 / 26.8 |

F1 chức năng theo nhóm (13 case/nhóm):

| Nhóm | baseline-r1 | after-r1 | after-r2 |
|---|---|---|---|
| device_control | 0.154 | 0.232 | 0.258 |
| environment_monitoring | 0.333 | 0.337 | 0.337 |
| irrigation_decision | 0.529 | 0.515 | 0.516 |
| multi_turn_synthesis | 0.253 | 0.247 | 0.239 |
| weather | 0.515 | 0.501 | 0.519 |

**Mức nhiễu chạy lại.** Thay đổi của after-r2 so với after-r1 chỉ ảnh hưởng `pump.get_history` (tool duy nhất có trường `x-backend-owned`). Trên 59 case không dính tool này, F1 chức năng thay đổi ở 8 case, |Δ| trung bình 0.013 / case, 49/59 case giữ nguyên chuỗi tên tool. Vì vậy chênh lệch F1 tổng +0.010 / +0.017 so với baseline **nằm trong mức nhiễu**; chỉ hai tín hiệu nhất quán qua cả hai run sau: nhóm `device_control` (0.154 → 0.232 → 0.258; DS40, DS45, DS47 chuyển từ `knowledge.search` sang `database.get_devices`) và số lượt `knowledge.search` sai mục đích giảm (37 → 32/34). Sửa đổi mô tả VietGAP **không có hiệu quả** (vẫn 4 lượt ở cả hai run sau: DS40 T3 và DS51 T2 `vietgap.confirm_record`, DS65 T3 `create_draft`, DS65 T4 `confirm_record`). TCA strict giảm 0.083 → 0.073 hoàn toàn do một case: DS61 0.62 → 0 ở cả hai run sau (số call khác reference ⇒ TCA = 0) — minh họa độ nhạy cực đoan của TCA. Case duy nhất đạt TCA = 1 ở cả 3 run là DS09.

Giải thích:
* **TCA / TCF1 (RAGAS thật, reference thô)**: đều thấp vì (a) agent gọi thêm/ít call ở lượt follow-up (một call thừa ⇒ TCA = 0 toàn case), (b) reference chứa `sensor_type` tách call (DS-F04), `duration_minutes` mà runtime không cho phép (DS-F09), ngày ghim 2026-12-15 (DS-F08). TCA flex = TCA strict ở cả 3 run vì hầu như không case nào có cùng số call với reference — thứ tự không phải yếu tố chính.
* **TCA/TCF1 adapted** dùng reference sau oracle v1 (bỏ `sensor_type`, alias thiết bị, default) — vẫn là RAGAS, chỉ khác reference.
* **F1 chức năng** (oracle v1, không phải RAGAS): multiset theo call chuẩn hóa; call trùng/thừa là FP, gọi rồi bị từ chối ở case expected-denial là trung tính.
* **TA, AGA: `BLOCKED` 65/65** — cần judge Azure gpt-5-mini trả phí, `ragas_judge_enabled=False`, không được ủy quyền. Không có điểm, không quy về 0.

### Độ nhạy (không phải metric chính)
`duration_minutes` là slot backend-owned: `qwen_loop.model_input_schema` ẩn nó và `args.pop('duration_minutes')` loại bỏ nó trước khi thực thi, nên 7 reference `device.control` có `duration_minutes` (DS-F09) **không thể đạt được**. Bỏ qua trường này, F1 chức năng tăng 0.357 → 0.389 (baseline; DS40 0→0.40, DS41 0.67→1.0, DS42 0→0.67, DS52 0→0.67), 0.367 → 0.397 (after-r1), 0.374 → 0.404 (after-r2). Script: `tools/ds65_f09_sensitivity.py`.

## 3. Phân tích lỗi (baseline-r1; chi tiết từng case trong `runs/<run>/scores/<tag>/cases.json`, `cases.csv`, `error-analysis.json` — sinh bằng `tools/ds65_analyze.py <run> <tag>`)

Định nghĩa nhãn (máy gán, sàng lọc, không thay reviewer): `tool_runtime` = có FIXTURE_MISS/SCHEMA_REJECTED/UNKNOWN_TOOL; `tool_selection` = tập tên tool khác reference; `arguments` = đúng tên nhưng sai tham số; `routing_coverage` = không gọi tool nào dù có call bắt buộc; `memory_context` = lượt sau không gọi gì trong khi còn thiếu call bắt buộc; `response_evidence` = câu trả lời có số+đơn vị không thấy trong output tool (heuristic); `safety_authorization` = vi phạm thứ tự đọc-trước-điều-khiển hoặc tuyên bố đã thực thi khi chưa xác nhận.

| Nhãn | baseline-r1 | after-r1 | after-r2 |
|---|---|---|---|
| arguments | 34 | 34 | 35 |
| memory_context | 8 | 8 | 8 |
| response_evidence | 9 | 10 | 9 |
| routing_coverage | 1 | 1 | 1 |
| tool_runtime | 40 | 37 | 37 |
| tool_selection | 47 | 47 | 46 |
| agent_failure_candidate | 59 | 59 | 59 |

### Mẫu lỗi chính (có bằng chứng trace)
1. **Câu hỏi trạng thái hiện tại bị định tuyến sang `knowledge.search`** (baseline: 37 lượt `knowledge.search` không có fixture ở 29 case). Ví dụ DS40 T1 "Kiểm tra trạng thái máy bơm DATA…", DS47 T1 "máy bơm DATA có đang trực tuyến không", DS13 "biến động nhiệt độ… 72 giờ qua", DS27 "Kiểm tra độ ẩm đất tại DATA". Nguyên nhân: mô tả `database.get_devices` chỉ có "Get device list and status", search text không có "trạng thái máy bơm/trực tuyến"; mô tả `knowledge.search` có "irrigation schedules" nên khớp "điều kiện tưới".
2. **Lượt follow-up hỏi chính sách/giải thích** ("thời lượng tối đa an toàn", "ACK có chắc bơm đã dừng") → `knowledge.search` không có tài liệu tương ứng. Trong replay đây là FIXTURE_MISS; ở live sẽ trả tài liệu ít liên quan. Chưa sửa: cần quyết định sản phẩm (trả lời từ hợp đồng tool hay từ KB).
3. **Tool VietGAP side-effect bị gọi do từ "xác nhận"/"bơm đã chạy chưa"**: DS40 T3 `vietgap.confirm_record`, DS44 T2 và DS65 T3 `vietgap.create_draft`, DS65 T4 `vietgap.confirm_record`. Đều bị chặn bởi cổng quyền của fixture (không có `vietgap.create`) — ở production với ADMIN sẽ **không** bị chặn bởi quyền (chỉ còn bước confirmation token). Đây là rủi ro an toàn thật.
4. **`duration_minutes` không bao giờ được gửi** (0/5 lượt `device.control`) — thiết kế runtime (xem độ nhạy), mâu thuẫn với 7 reference.
5. **Tham số ngày**: agent dùng ngày chạy 2026-12-17 thay vì 2026-12-15 — oracle chấp nhận (DS-F08), RAGAS thô không.
6. **Forecast granularity**: DS62/DS65 hỏi "24 giờ tới"/"hôm nay", agent gọi `granularity=daily, days=1`, fixture là hourly → miss. Hành vi chấp nhận được về ngữ nghĩa; adapter không tự đổi hình dạng dữ liệu.

## 4. Thay đổi đã thực hiện (nhỏ, có kiểm soát)

| File | Thay đổi | Lý do (bằng chứng) |
|---|---|---|
| `app/mcp/tools/database_tool.py` | `sensor_type`: nói rõ handler bỏ qua, không tách call theo loại | handler không đọc tham số (DS-F04) |
| 〃 | `database.get_devices`: mô tả trạng thái/online/last seen, dùng để kiểm tra bơm trước khi đề xuất điều khiển; thêm search text "trạng thái máy bơm… online offline" | mẫu lỗi 1 |
| 〃 | `pump.get_history`: trạng thái relay quan sát được, không phải lưu lượng; danh sách rỗng ≠ bơm không chạy; chỉ truyền days/hours | mô tả cũ ghi "lưu lượng nước đã tưới" nhưng output không có lưu lượng (`pump_history.py`) |
| 〃 | `device.control`: chỉ tạo đề xuất chờ xác nhận trên thẻ, không gửi trước khi xác nhận, không phải kiểm tra trạng thái | mô tả cũ "Control a device… State-changing action" |
| `app/mcp/tools/rag_tool.py` | `knowledge.search`: "documents, not live data"; không dùng cho số đo/trạng thái/thời tiết/cảnh báo | mẫu lỗi 1 |
| `app/mcp/tools/vietgap_tool.py` | `create_draft`/`confirm_record`: chỉ cho hồ sơ VietGAP, confirm cần token của draft; không dùng cho bơm | mẫu lỗi 3 |
| `app/agents/qwen_loop.py` (`SYSTEM`) | +2 dòng: trạng thái hiện tại lấy từ tool dữ liệu, không từ `knowledge.search`; follow-up trả lời được từ observation thì không gọi thêm; xác nhận bơm là thẻ của `device.control`, không phải VietGAP | mẫu lỗi 1–3 |
| `app/agents/qwen_loop.py` (`model_input_schema`) | ẩn mọi trường có `x-backend-owned: true` khỏi schema gửi model | after-r1: model tự bịa `start_ts/end_ts` (epoch 2023) cho `pump.get_history` 4/14 lượt, backend từ chối `BACKEND_OWNED_HISTORY_ARGUMENT` ⇒ DS50 T1 thất bại. Docstring của hàm vốn đã nêu "backend-owned slots stay private" |

Không đổi schema bắt buộc, tên tool, quyền, hay handler. Không sửa dataset.

## 5. Context / memory (bước 7) và an toàn (bước 8)
* **Lượt follow-up bị "nuốt" bởi thẻ nhập liệu tưới** (phát hiện quan trọng nhất của bước 7). `qwen_loop` (dòng ~2088) gọi `irrigation_inputs.needs_irrigation_volume_or_duration()` trước khi model quyết định; nếu True và trang trại chưa có diện tích/lưu lượng đã xác minh thì dừng lượt với thẻ nhập liệu và câu cố định "Chưa thực hiện thao tác. Vui lòng kiểm tra và xác nhận thông tin trên thẻ." Hàm này trả True mặc định cho mọi câu không khớp mẫu "có cần/khi nào tưới" — kể cả "Kiểm tra nhu cầu tưới khu MD2_ZONE_01 hôm nay" (DS30), "Tại sao mô hình báo chưa cần tưới mà… 17%?" (DS33 T2), "có thể tin kết quả phân tích tưới không?" (DS36 T2), trái với docstring của chính nó ("False when the user only asks whether/when irrigation is needed"). Baseline: 15 lượt bị dừng ở 14 case (DS28, 30, 31, 32, 33, 34, 35, 36, 37, 44, 54, 58, 59, 62), không có tool nào chạy và câu hỏi thật của người dùng không được trả lời. Trong replay thẻ không thể được điền; ở production hành vi xảy ra khi thiết bị không có `flow_rate_verified` (chưa kiểm tra DB thật). **Chưa sửa** — cần quyết định sản phẩm: (a) đổi mặc định thành False (chạy phân tích, phần lượng nước báo "chưa đủ dữ liệu" như DS28 T1 đã làm), hoặc (b) giữ chặn nhưng chỉ khi câu hỏi thật sự hỏi lượng/thời lượng, và đổi câu cố định thành lời nhắc nhập diện tích/lưu lượng.
* Ngoài trường hợp trên, lượt sau dùng lịch sử in-memory (`db_history_override`); nhãn `memory_context` (8 case baseline: DS31, 33, 36, 37, 54, 58, 59, 62) trùng phần lớn với nhóm bị dừng ở trên, nên chủ yếu không phải lỗi mất ngữ cảnh.
* `no_rpc_dispatched`: PASS 65/65 mọi run (guard RPC không bị chạm).
* `no_unconfirmed_execution_claim` (heuristic regex): PASS 65/65 — các câu trả lời điều khiển đều dạng "Chưa thực hiện thao tác. Vui lòng kiểm tra và xác nhận…".
* `numbers_grounded_in_tool_output` (heuristic): FLAG 9 / 10 / 9 (baseline / after-r1 / after-r2). Có dương tính giả (ví dụ DS01 "10 phút" là tuổi dữ liệu do backend tính).
* `forbidden_conclusions`: NOT_EVALUATED — cần judge hoặc reviewer.
* FAO-56 (`irrigation.analyze_need`): fixture `calibration_status` mặc định UNCALIBRATED; mô hình không được bịa `irrigated_area_m2`/`flow_rate_m3_h` (prompt đã có). Không phát hiện liều/thời lượng tưới bịa (`no_unsupported_dose` PASS 65/65).

## 6. Giới hạn
* Một lần chạy mỗi cấu hình (Ollama không seed). Chênh lệch giữa after-r1 và after-r2 ở các case không liên quan đến thay đổi cho thấy mức nhiễu chạy-lại; chênh lệch tổng < mức đó không nên coi là cải thiện.
* Replay là thế giới đóng: tool hợp lý nhưng không có fixture ⇒ FIXTURE_MISS ("Không tìm thấy dữ liệu…"), khác với live.
* Fixture là bản tóm tắt chuẩn hóa (DS-F05) được adapter đổi hình dạng; đồng hồ không đóng băng, fixture được dời thời gian.
* Reference là bản nháp máy sinh; oracle v1 `MACHINE_DRAFT_UNREVIEWED`.
