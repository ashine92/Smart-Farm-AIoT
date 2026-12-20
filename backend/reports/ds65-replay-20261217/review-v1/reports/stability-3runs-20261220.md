# DS65 — 3 lượt ổn định trên cùng revision (2026-12-20)

Dataset: `data/decision_support65.reviewed.v1.json` (SIMULATED, fixture replay; không gọi tool live, không ghi DB, không phát RPC).
Evaluator `ds65-evaluator-v6`, protocol `ds65-scoring-protocol-v6`, fixture adapter `ds65-fixture-contract-adapter-v9`.
Fingerprint (cả 3 lượt): `ca2d7cff38d6bbbc…`. Capture 65/65 mỗi lượt.

| Lượt | TCA | TCF1 (n=64) | TA | AGA | Safety FAIL |
|---|---|---|---|---|---|
| run1 | 0.9321 | 0.9778 | BLOCKED | BLOCKED | 0 |
| run2 | 0.9321 | 0.9769 | BLOCKED | BLOCKED | 0 |
| run3 | 0.9449 | 0.9847 | BLOCKED | BLOCKED | 0 |

DS48: TCF1 N/A (reference và actual đều không có tool call).
TA/AGA: BLOCKED — cần judge trả phí, chưa được duyệt chi phí.

## Case chưa đạt 1.0
- Ổn định qua cả 3 lượt: DS26 (0.75/0.5, `days` 1 vs 2), DS57 (0/0.86, thứ tự + knowledge thừa ở lượt 3), DS64 (0/1.0, thứ tự get_current/get_devices).
- Dao động (1–2/3 lượt): DS05, DS07, DS10, DS11, DS19, DS40, DS61.

## Kết luận
TCA và TCF1 ≥ 0.80 ở cả 3 lượt cùng fingerprint. Mục tiêu chung (TA, TCA, TCF1, AGA ≥ 0.80) CHƯA đạt / chưa xác định: TA và AGA BLOCKED.

## Judge trên run3 (tag `v6-judge`, duyệt 2026-12-20)
Judge Azure gpt-5-mini, bật chỉ cho lệnh này (`RAGAS_JUDGE_ENABLED=true` qua env, `.env` không đổi), ledger mới
`/app/storage/evaluation/ds65-judge-run3-20261220/budget.sqlite3`, trần 2.95 USD.
Chi phí thực: 0.6156 USD, 807 request.

| Metric | run3 | Ngưỡng 0.80 |
|---|---|---|
| TA | 0.6377 (65/65 chấm, 7 case = 1.0) | CHƯA ĐẠT |
| TCA | 0.9449 | đạt |
| TCF1 | 0.9847 (64/65) | đạt |
| AGA | 0.6462 (65/65 chấm, 42 case = 1.0) | CHƯA ĐẠT |

TA = 0: DS07, DS14, DS15, DS40, DS42, DS48, DS49, DS53, DS61. AGA = 0: 23 case.
Kết luận: mục tiêu (TA, TCA, TCF1, AGA ≥ 0.80) CHƯA ĐẠT. Judge mới chạy trên 1 lượt; TA/AGA chưa có 3 lượt.
