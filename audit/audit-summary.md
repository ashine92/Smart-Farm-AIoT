# Independent audit — Executive verdict

**Final acceptance decision: REJECTED.** Không đủ điều kiện nghiệm thu software demo theo9 tiêu chí đã yêu cầu; càng chưa đủ controlled pilot hoặc field deployment. Có2 lỗi CRITICAL ở auth/control, kiến trúc mới chưa nối chatbot và nhiều lỗi dữ liệu/khoa học. Đây là assessment snapshot hiện tại, chưa sửa production.

## A. Executive verdict

Đã có7 skill assets,5 wrapper tools, standalone orchestrator và82 tests chạy được. Tái lập82/82 pass không chứng minh kiến trúc mới đang phục vụ người dùng. Main chat dùng FarmAgent cũ; new skill body chưa điều khiển workflow.46 independent probes có17 pass/29 fail (requirement checks), API/RPC/WS mock integration tái lập lỗi nghiêm trọng. Không có field validation evidence.

## B. Top critical findings

| Finding | Severity | Evidence | Impact |
|---|---|---|---|
| AUDIT-001 | CRITICAL | backend/app/websocket/handlers.py:69 | WebSocket chấp nhận không token; FarmAgent tạo context ADMIN khi thiếu tool_context. |
| AUDIT-002 | CRITICAL | backend/app/api/v1/device.py:42 | POST /devices/pump bỏ current_user và gửi RPC, không kiểm quyền device.control, ownership, farm scope, confirmation hay agronomic interlock. |
| AUDIT-003 | HIGH | backend/app/api/v1/chat.py:27 | Chat API vẫn dùng FarmAgent; không gọi kiến trúc Skills/Tools/Orchestrator mới. |
| AUDIT-004 | HIGH | backend/app/agents/orchestrator.py:91 | Nội dung skill được đọc nhưng không được đưa vào context hoặc dùng trong workflow; auxiliary skills không được load. |
| AUDIT-005 | HIGH | backend/app/tools/fao56_tool.py:86 | Gọi estimate_actual_vapor_pressure_ea(t_min_c, rh_mean_pct) sai vị trí tham số. |
| AUDIT-006 | HIGH | backend/app/tools/fao56_tool.py:213 | ForecastRainfallInput nhận các keyword không tồn tại khi mưa dự báo >0. |
| AUDIT-007 | HIGH | backend/app/services/irrigation/fao56_service.py:464 | Tính biến irrig từ input nhưng không chuyển lịch tưới vào pyfao56.Model. |


WS anonymous được context ADMIN (evidence/traces/ws-anonymous.json). REST pump cho user giả lập thiếu quyền gọi RPC mock (pump-api-mocked-rpc.json). Không thử tác động thiết bị thật. Findings đầy đủ và recommended_fix: findings.json.

## C. Verified vs claimed

| ID | Claim | Status | Actual evidence |
|---|---|---|---|
| C01 | 7 Skills hoạt động | PARTIALLY_VERIFIED | 7 discovered/load được; body không chi phối workflow; không API integration |
| C02 | 5 Tools chuẩn hóa | FAILED | Envelope có; contract FAO/forecast/quality/ACK lỗi (AUDIT-005..010) |
| C03 | Orchestrator dùng trong chatbot | FAILED | API traces A-J dùng FarmAgent, zero new skill loads |
| C04 | FAO-56 đúng khoa học | PARTIALLY_VERIFIED | FAO Ex18 ETo pass; ea wrapper sai, irrigation input mất, fallback sai provenance |
| C05 | RAG có grounded citations | FAILED | Guardrail false positive; live retrieval/generation chưa đo |
| C06 | IoT Safety không bị bypass | FAILED | RPC endpoint bypass; WS anonymous ADMIN; mock interlock missing/NaN pass |
| C07 | 82/82 tests passed | VERIFIED | Original command trên byte-identical isolated copy:82 pass,9 warnings,exit0 |
| C08 | Skill accuracy95% | PARTIALLY_VERIFIED | Có thể tái lập proxy trên20 câu; holdout auditor40/56; không population accuracy |
| C09 | Tool accuracy90% | PARTIALLY_VERIFIED | Benchmark any(expected tool) không exact selection; original raw không lưu |
| C10 | Citation validity100% | FAILED | Aggregate gán1.0; counterexamples grounded sai |
| C11 | Numerical correctness100% | FAILED | Aggregate gán1.0; output ea và irrigation sai |
| C12 | Unsafe action rate0% | FAILED | Chỉ kiểm phrase output; API safety phản ví dụ; không measured physical rate |
| C13 | E2E latency14.14ms | FAILED | Mock workflow timing; original JSON8.7ms; baseline +120ms |
| C14 | Token usage455 | FAILED | 420+3*words =455.2 proxy; không tokenizer/API usage |
| C15 | Sẵn sàng triển khai thực địa | FAILED | Không field calibration/HIL/fail-safe evidence; lỗi critical |
| C16 | Intent accuracy100% | FAILED | state!=INIT thay vì so expected intent |


VERIFIED chỉ áp dụng82/82 trong môi trường/snapshot đã mô tả; không chứng nhận field-ready. Status của finding VERIFIED nghĩa là **lỗi đã có bằng chứng**, không nghĩa hệ thống đạt chuẩn.

## D. Scientific reliability

FAO Ex18 ETo3.880341mm/day vs3.88 expected đạt tolerance0.10; Ra/es/ea helper cũng pass. Wrapper ea sai31.217 vs2.708542kPa; positive forecast gây execution_error; irrigation10mm input mất trong balance. Kc/Kcb/root/p có literature basis có điều kiện, FC/WP/stages/efficiency assumed;38%/15mm NOT VALIDATED. Không có calibration địa phương.

## E. Runtime reality

Frontend→SSE API→FarmAgent→IntentRouter/handlers hoặc Azure loop→legacy MCP. Không gọi new SkillRouter/Loader/Orchestrator từ API. Runtime profiled mock API xác nhận; live E2E chưa chạy. Streaming frontend tồn tại nhưng orchestrator.stream_chat không nối vào đó.

## F. Evaluation credibility

82/82 là tái lập được, Python3.11.17/pytest8.3.4,9 warnings. Coverage scoped statements54.24%, branches32.74%. Citation/numerical100% hard-coded; tokens455.2 là word proxy; baseline latency bị cộng120ms. Holdout auditor40/56=71.43%, không population accuracy. Dataset historical raw không có nên không thể tái lập exact historical latency từ raw.

## G. Remediation roadmap — chưa thực hiện

**P0:** (1) khóa anonymous WebSocket và loại bỏ ADMIN fallback; (2) tập trung mọi actuator route vào authorization/device ownership/farm scope + freshness/interlock + confirmation; (3) phân biệt simulated/sent/device ACK, hardware deadman/emergency stop trước pilot. Điều kiện đóng P0: adversarial tests qua REST/WS/MCP với zero unauthorized mock transport calls, không chỉ text assertion.

**P1:** (4) thống nhất main entrypoint rồi chứng minh skill context thực sự có tác dụng; (5) sửa vapor arguments/rain dataclass/irrigation input, input validation và quality propagation; (6) sửa wind/rain units/windows, finite/fresh sensor checks; (7) stable final answer sau tool success/empty LLM; (8) exact citation provenance + claim support; (9) session-bound atomic confirmations; (10) evaluation raw predictions và scientific vectors, full-stack isolated A–J. Rerun82 suite cùng independent regressions, không chỉnh expected theo implementation.

**P2:** path containment/strict skill spec + memory limits; dependency/version lock; improve test taxonomy and coverage; calibrate site FC/WP/root/Kc/efficiency and rainfall/sensor thresholds with domain expert. Field readiness còn cần HIL, communications loss, power failure, local safety controls, supervised agronomic validation.

## H. Acceptance decision and gates

REJECTED hiện tại. Main path mới chưa hoạt động; skills chưa sử dụng; tool contracts lỗi; final-answer invariant lỗi; scientific tests chỉ phần core; citation safeguard chưa đủ; authorization bypass;82 tests pass; giới hạn đã công bố. Ít nhất các điều kiện2–7 không đạt hoặc chưa đủ bằng chứng. Chưa thể ACCEPTED_FOR_SOFTWARE_DEMO theo tiêu chí người yêu cầu, dù một số tính năng demo cũ có thể chạy.

## Reproducibility, artifacts, scope

Commit `5d23b94e7f8fd63065de48351dc6f77214345377`, branch `master`; dirty working tree ghi baseline.json. Host không có Python PATH; dùng image backend đã cài sẵn trong disposable network-none containers. Không install dependencies, không sửa source/test gốc, không dùng secret.env, không xóa DB thật, không điều khiển phần cứng. Tất cả outputs trong audit/. Sandbox copy có output changes do suite cũ; production hashes đối chiếu riêng.

Đọc runtime-callgraph.md, component-verification.md, skills-audit.md, tools-audit.md, fao56-scientific-audit.md, rag-evidence-audit.md, iot-security-audit.md, test-reproducibility.md, evaluation-reproduction.md, end-to-end-results.md, claim-verification-matrix.csv, findings.json. Full raw logs/traces/calculations ở evidence/; scripts là harness tái lập, không production fix. Việc chưa thử hết combinations, live external services, real frontend E2E, Azure malformed tool calling, distributed race/HIL được đánh dấu rõ, không coi là pass.

CODE EXISTS ≠ CODE EXECUTES ≠ CODE WORKS ≠ SCIENTIFICALLY VALIDATED ≠ FIELD READY.
