# Hướng dẫn tái lập – DS65 fixture replay & RAG35 capture-only

Mọi lệnh chạy **bên trong container `smartfarm-backend`** (repo `backend/` mount tại `/app`). RAGAS 0.4.3 chỉ có trong venv Linux `/app/evaluation/.venv-ragas`. Từ Git Bash trên Windows cần `MSYS_NO_PATHCONV=1` để `/app` không bị đổi đường dẫn.

```bash
DX='docker exec -w /app -e PYTHONIOENCODING=utf-8 smartfarm-backend'
RG='/app/evaluation/.venv-ragas/bin/python -W ignore'
R=reports/ds65-replay-20261217
```

## 1. Unit test TCA/TCF1 (bắt buộc)
```bash
MSYS_NO_PATHCONV=1 $DX $RG -m pytest tests/unit/test_ds65_tool_metrics.py -q
```
Kỳ vọng: 21 passed. Test gọi đúng class RAGAS đã cài, không mock.

## 2. Audit dataset / preflight / calibration (không gọi model)
```bash
MSYS_NO_PATHCONV=1 $DX $RG -m app.agent_benchmark.ds65 audit     --out $R/audit
MSYS_NO_PATHCONV=1 $DX $RG -m app.agent_benchmark.ds65 preflight --out $R/preflight.json
MSYS_NO_PATHCONV=1 $DX $RG -m app.agent_benchmark.ds65 calibrate --out $R/calibration
```
Mỗi lệnh từ chối ghi đè file đã có → dùng thư mục mới.

## 3. Capture (agent thật Qwen 2.5 7B qua Ollama, tool = fixture replay)
```bash
MSYS_NO_PATHCONV=1 $DX python -W ignore -m app.agent_benchmark.ds65 capture --run $R/runs/<run-name> [--cases DS01 DS02] [--turn-timeout 330]
```
* Đặt `SKIP_DB_LOGGING=1`, `TOOL_EVIDENCE_DIR=<run>/_tool_evidence` trong tiến trình; history/inventory/catalog được override trong bộ nhớ.
* `tool_registry.execute` → `FixtureReplayExecutor`; `device.control` chỉ tạo pending action trong bộ nhớ; mọi đường RPC của `DeviceCommandService` bị thay bằng guard ném `RpcForbidden` (nếu bị chạm → dừng run, `RPC_GUARD_TRIPPED`).
* Chỉ cho phép provider `ollama`; warmup BGE-M3 + tool search trước khi chạy, ghi `warmup-log.jsonl`, abort nếu warmup lỗi.
* Có thể chạy tiếp: case đã có `captures/DSxx.json` được bỏ qua. Digest model thay đổi giữa chừng → `MODEL_DRIFT.json`.
* Thời gian thực tế: median ~12 s/case, p90 ~27 s, tổng ~15–16 phút suy luận cho 65 case (nhiều hơn nếu Ollama bị chia sẻ).

## 4. Chấm điểm (không gọi LLM judge)
```bash
MSYS_NO_PATHCONV=1 $DX -e SKIP_DB_LOGGING=1 $RG -m app.agent_benchmark.ds65 score --run $R/runs/<run-name> --tag <tag>
```
Sinh `scores-<tag>/{score-config.json, cases.json, summary.json, cases.csv}`. TA/AGA = `BLOCKED` khi `ragas_judge_enabled=False`.

## 4b. Phân tích sau chấm điểm (chỉ đọc artifact)
```bash
python reports/ds65-replay-20261217/tools/ds65_analyze.py reports/ds65-replay-20261217/runs/<run> <tag>   # -> scores/<tag>/error-analysis.json
MSYS_NO_PATHCONV=1 docker exec -i -w /app -e PYTHONPATH=/app smartfarm-backend sh -c 'cat > /tmp/s.py && python /tmp/s.py reports/ds65-replay-20261217/runs/<run> <tag>' < reports/ds65-replay-20261217/tools/ds65_f09_sensitivity.py
```

## Các run đã chạy trong task này
| Run | Lệnh score tag | Ghi chú |
|---|---|---|
| `runs/baseline-r1` | `baseline` | code HEAD 721aae7 |
| `runs/after-r1` | `after` | + mô tả tool + 2 dòng SYSTEM |
| `runs/after-r2` | `after2` | + ẩn `x-backend-owned` khỏi schema model |
| `runs/smoke01..04` | – | phát triển harness, không dùng làm kết quả |
| `runs/baseline-r1`, `after-r1`, `after-r2` | `oracle-v2` | chấm lại capture cũ bằng oracle/adapter/evaluator v2 (agent không đổi) |
| `runs/fixes-r1`, `runs/fixes-r2` | `fixes` | revision trung gian 2026-12-17 (guard LIVE_STATE còn chặt, chặn nhầm DS03/DS17/DS60) |
| `runs/final-r1`, `runs/final-r2` | `final` | code cuối 2026-12-17; manifest có `fingerprint` |

## 4c. Sửa lỗi 2026-12-17 (xem `03-fixes-20261217.md`)
```bash
# test tập trung cho các fix (python chính của container) + oracle v2 (cả venv RAGAS)
MSYS_NO_PATHCONV=1 $DX python -m pytest -q -p no:cacheprovider tests/unit/test_ds65_agent_fixes.py tests/unit/test_ds65_oracle_v2.py
MSYS_NO_PATHCONV=1 $DX $RG -m pytest -q -p no:cacheprovider tests/unit/test_ds65_tool_metrics.py tests/unit/test_ds65_oracle_v2.py
# chạy test xong: khôi phục các trace report mà test ghi đè
git checkout -- reports/*_trace.json
# capture 2 lần với code mới, chấm, so sánh từng run (không gộp)
MSYS_NO_PATHCONV=1 $DX python -W ignore -m app.agent_benchmark.ds65 capture --run $R/runs/fixes-r1 --turn-timeout 330
MSYS_NO_PATHCONV=1 $DX $RG -m app.agent_benchmark.ds65 score --run $R/runs/fixes-r1 --tag fixes
python $R/tools/ds65_compare_fixes.py --tag oracle-v2 --runs baseline-r1 after-r1 after-r2 --out $R/<file>.json
```
`score` từ chối khi capture trong run có `manifest_fingerprint` khác manifest (trộn revision).

## 5. RAG35 capture-only (retrieval + generation cục bộ, judge tắt)
```bash
for i in $(seq -w 1 35); do
  MSYS_NO_PATHCONV=1 $DX python -W ignore -m scripts.ragas_kb35 --stage preflight --model qwen2.5:7b --case-id KB$i --run-dir reports/<rag-run>/KB$i
  MSYS_NO_PATHCONV=1 $DX python -W ignore -m scripts.ragas_kb35 --stage capture   --model qwen2.5:7b --case-id KB$i --run-dir reports/<rag-run>/KB$i
done
python -m app.rag_benchmark.trace_audit --capture-root reports/<rag-run> \
  --compare reports/ragas-kb02-35-qwen25-7b-20261213-batch01/KB01-KB35-results.json --out reports/<rag-run>/audit
```
Không truyền `--enable-judge` ⇒ không có chi phí API. Muốn có CP/CR/F/RR phải bật judge Azure gpt-5-mini (trả phí, cần ủy quyền).

## Biến môi trường liên quan
| Biến | Giá trị khi chạy benchmark | Ý nghĩa |
|---|---|---|
| `SKIP_DB_LOGGING` | `1` (capture tự đặt) | không ghi DB khi build context/catalog/router |
| `TOOL_EVIDENCE_DIR` | `<run>/_tool_evidence` | evidence tool ra file trong run |
| `RAGAS_JUDGE_ENABLED` | `false` (mặc định) | TA/AGA và CP/CR/F/RR bị BLOCKED |
| `PYTHONIOENCODING` | `utf-8` | tránh lỗi in tiếng Việt |

## Giới hạn đã biết
* Ollama không nhận seed trong đường agent hiện tại; temperature 0 nhưng không bảo đảm tất định tuyệt đối → so sánh trước/sau chỉ có ý nghĩa kèm cùng digest model và cùng fixture/evaluator version (ghi trong `manifest.json`).
* Clock không bị đóng băng; fixture được dời thời gian theo ngày chạy (`time_rebase` trong mỗi capture).
* Fixture là `SIMULATED`, reference là bản nháp chưa review: mọi điểm số là **điểm trên dữ liệu giả lập**, không phải đánh giá vận hành live.

## 4d. Kiểm tra từng case (2026-12-17)

Đọc lại hai run `final-r1` và `final-r2`, không chạy lại agent. Báo cáo: `04-per-case-review-20261217.md`.

```bash
PYTHONIOENCODING=utf-8 python reports/ds65-replay-20261217/tools/ds65_per_case_review.py --runs final-r1 final-r2 --tag final --out reports/ds65-replay-20261217/per-case-review-20261217
PYTHONIOENCODING=utf-8 python reports/ds65-replay-20261217/tools/ds65_per_case_appendix.py reports/ds65-replay-20261217/per-case-review-20261217
```


## 4e. Giai đoạn 1–2 (kiểm định benchmark và baseline 3 run, 2026-12-17)

Báo cáo: `05-phase1-2-benchmark-baseline-20261217.md`. Kết quả nằm trong `phase1-benchmark-audit/`.

Baseline thứ 3 (cùng code, cùng fingerprint với `final-r1` và `final-r2`):

```bash
docker exec -w /app smartfarm-backend python -m app.agent_benchmark.ds65 capture --run reports/ds65-replay-20261217/runs/final-r3 --turn-timeout 330
docker exec -w /app smartfarm-backend /app/evaluation/.venv-ragas/bin/python -m app.agent_benchmark.ds65 score --run reports/ds65-replay-20261217/runs/final-r3 --tag final
```

Trần điểm RAGAS (đối số: OUT, DATASET, current|v3) và benchmark v2 đề xuất:

```bash
docker exec -w /app smartfarm-backend /app/evaluation/.venv-ragas/bin/python reports/ds65-replay-20261217/tools/ds65_reference_ceiling.py OUT.json /app/data/decision_support65.json current
python reports/ds65-replay-20261217/tools/ds65_propose_v2.py reports/ds65-replay-20261217/phase1-benchmark-audit
```

## 4f. Benchmark v2 + giao thức chấm v3 (2026-12-17)

Báo cáo: `06-v2-benchmark-protocol-v3-baseline-20261217.md`.

```bash
python reports/ds65-replay-20261217/tools/ds65_build_v2.py data/decision_support65_v2.json reports/ds65-replay-20261217/phase1-benchmark-audit/v2-approved-changes.json
docker exec -w /app smartfarm-backend python -m app.agent_benchmark.ds65 --dataset data/decision_support65_v2.json capture --run reports/ds65-replay-20261217/runs/v2-r1 --turn-timeout 330
docker exec -w /app smartfarm-backend /app/evaluation/.venv-ragas/bin/python -m app.agent_benchmark.ds65 --dataset data/decision_support65_v2.json score --run reports/ds65-replay-20261217/runs/v2-r1 --tag v3
```

Chạy lại cho `v2-r2` và `v2-r3`. Chỉ thêm `--allow-paid-judge [--judge-cases DS01]` khi đã được duyệt chi phí judge. Chấm lại capture v1 bằng giao thức v3 dùng tag `protocol-v3`.

## 4g. Benchmark v2.1 (duyệt 2026-12-17: "Duyệt, DS52-B, C2")

```bash
# sinh v2.1 (từ chối ghi đè; v1, v2 không đổi)
python reports/ds65-replay-20261217/tools/ds65_build_v2_1.py
# -> data/decision_support65_v2_1.json  sha256 f5f1bb1edaad3c02f20fd7e298e9ef6daf2e2f6ebad71080e8a7e19da5770d06
# -> phase1-benchmark-audit/v2.1-approved-changes.json (58 thay đổi, cờ reviewer theo từng mục)
python -m app.agent_benchmark.ds65 --dataset data/decision_support65_v2_1.json audit --out reports/ds65-replay-20261217/phase1-benchmark-audit/v2_1/audit
/app/evaluation/.venv-ragas/bin/python reports/ds65-replay-20261217/tools/ds65_reference_ceiling.py \
  reports/ds65-replay-20261217/phase1-benchmark-audit/v2_1/reference-ceiling-v3.json data/decision_support65_v2_1.json v3
```
Audit v2.1: DS-F01 báo DS48 thiếu `device_id` bắt buộc. Đây là hệ quả của mục nhóm D đã duyệt: farm ngoài phạm vi nên không có device_id nào hợp lệ; lời gọi tham chiếu là expected_denial. Cần reviewer xác nhận.

## 4h. Giai đoạn 3, vòng 1 → 2b (sửa agent, 2026-12-17/18)

Báo cáo: `07-phase3-round1-2-20261218.md`. Adapter fixture v3 (`unit` → `unit_note`) dùng từ vòng 1b.

```bash
# capture (mỗi run một thư mục mới; write_new từ chối ghi đè)
MSYS_NO_PATHCONV=1 docker exec -w /app smartfarm-backend python -m app.agent_benchmark.ds65 \
  --dataset data/decision_support65_v2_1.json capture --run reports/ds65-replay-20261217/runs/p3r2b-v21-a --turn-timeout 330
# chấm TCA/TCF1 (không tốn phí)
MSYS_NO_PATHCONV=1 docker exec -w /app smartfarm-backend /app/evaluation/.venv-ragas/bin/python -m app.agent_benchmark.ds65 \
  --dataset data/decision_support65_v2_1.json score --run reports/ds65-replay-20261217/runs/p3r2b-v21-a --tag v3
# chấm thêm TA/AGA (judge trả phí; đã duyệt trần < $3 mỗi run; chạy tuần tự từng run)
MSYS_NO_PATHCONV=1 docker exec -w /app -e RAGAS_JUDGE_ENABLED=true -e RAGAS_JUDGE_CONCURRENCY=1 \
  -e RAGAS_LEDGER_PATH=/app/storage/evaluation/ds65-20261217/judge-p3r2b-v21-a.sqlite3 smartfarm-backend \
  /app/evaluation/.venv-ragas/bin/python -m app.agent_benchmark.ds65 --dataset data/decision_support65_v2_1.json \
  score --run reports/ds65-replay-20261217/runs/p3r2b-v21-a --tag v3-judge --allow-paid-judge --judge-budget-usd 2.95
```
Lặp lại cho `-b`, `-c`. Các bộ: `p3r1-v21-*` (adapter v2), `p3r1b-v21-*`, `p3r2-v21-*`, `p3r2b-v21-*` (fingerprint `3ff47642bd03…`).
Độ nhạy E5 (không chính thức): `tools/ds65_e5_sensitivity.py` → `phase3-round2/e5-sensitivity-p3r2b-{a,b,c}.json`.

## 4i. Benchmark v2.2 + vòng 3 (quyết định 2026-12-18: (a), (b), (c), (d))

Báo cáo: `08-phase3-round3-v2_2-20261218.md`.

```bash
# sinh v2.2 từ v2.1 (kiểm tra sha của v2.1; từ chối ghi đè)
python reports/ds65-replay-20261217/tools/ds65_build_v2_2.py
# -> data/decision_support65_v2_2.json, changelog phase1-benchmark-audit/v2.2-approved-changes.json (79 thay đổi)
python -m app.agent_benchmark.ds65 --dataset data/decision_support65_v2_2.json audit --out reports/ds65-replay-20261217/phase1-benchmark-audit/v2_2/audit
/app/evaluation/.venv-ragas/bin/python reports/ds65-replay-20261217/tools/ds65_reference_ceiling.py \
  reports/ds65-replay-20261217/phase1-benchmark-audit/v2_2/reference-ceiling-v3.json data/decision_support65_v2_2.json v3
```
Run `p3r3-v22-{a,b,c}`: lệnh capture/score/judge như mục 4h, thay `--dataset data/decision_support65_v2_2.json`.
Kịch bản đã dùng: capture tuần tự a→b→c, chấm `v3`, rồi judge tuần tự (ledger `judge-p3r3-v22-<x>.sqlite3`, trần $2.95).
`AGENT_FILES` trong fingerprint có thêm `prior_evidence_answer.py` và `knowledge_synthesis.py`.

Vòng 3b (`p3r3b-v22-{a,b,c}`, fingerprint `faef7ee1e248…`): sửa `capture.build_inventory` để mỗi farm có tên riêng (Dak Lak Coffee Estate, Dong Nai Pepper Farm).
Vòng 3c (`p3r3c-v22-{a,b,c}`, fingerprint `e138167fe130…`): `prior_evidence_answer.py` thêm OTHER_FARM_REQUESTED, NEW_USER_FACT và "xem … chi tiết" → DATA_REQUESTED.
Hai vòng dùng cùng kịch bản như vòng 3; ledger judge là `judge-p3r3b-v22-<x>.sqlite3` và `judge-p3r3c-v22-<x>.sqlite3`.

## 4j. Benchmark v2.3 + vòng 4 (quyết định 2026-12-18, đợt 2: DS37, DS65, tối đa 3 lượt)

Báo cáo: `09-phase3-round4-v2_3-20261218.md`.

```bash
# sinh v2.3 từ v2.2 (kiểm tra sha của v2.2; từ chối ghi đè)
python reports/ds65-replay-20261217/tools/ds65_build_v2_3.py
# -> data/decision_support65_v2_3.json (sha256 24daf948…0bb7), changelog phase1-benchmark-audit/v2.3-approved-changes.json (12 thay đổi)
python -m app.agent_benchmark.ds65 --dataset data/decision_support65_v2_3.json audit --out reports/ds65-replay-20261217/phase1-benchmark-audit/v2_3/audit
/app/evaluation/.venv-ragas/bin/python reports/ds65-replay-20261217/tools/ds65_reference_ceiling.py \
  reports/ds65-replay-20261217/phase1-benchmark-audit/v2_3/reference-ceiling-v3.json data/decision_support65_v2_3.json v3
```
Run `p3r4-v23-{a,b,c}`: cùng kịch bản với vòng 3 (capture tuần tự, chấm `v3`, judge tuần tự với ledger `judge-p3r4-v23-<x>.sqlite3`, trần $2.95), dùng `--dataset data/decision_support65_v2_3.json`. Code agent giống vòng 3c.
Run c dùng kết quả judge ở tag `v3-judge-r2` (ledger `judge-p3r4-v23-c-retry2.sqlite3`, trần 2.38). Tag `v3-judge` của run c là lần chấm hỏng (BLOCKED sau APIConnectionError), giữ lại để đối chiếu; xem mục 4 của báo cáo 09.
