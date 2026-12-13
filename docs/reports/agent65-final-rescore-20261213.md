# Lượt chấm cuối trên capture đã khóa

Đã xử lý đủ65 ca, không capture mới, không phát RPC. Không phải đánh giá65 ca mới sau deploy. Dataset/reference/capture/baseline cũ không bị sửa. AG38R tách riêng và chưa chấm.

## Kết quả và coverage

| Metric | Có điểm /65 | Trung bình điểm hợp lệ | BLOCKED |
|---|---:|---:|---:|
| Topic Adherence |1/65|0.9523809523|64|
| Tool Call Accuracy |43/65|0.7112403101|22|
| Tool Call F1 |43/65|0.1705418605|22|
| Agent Goal Accuracy |1/65|1.0|64|

43 ca có capture hoàn tất kiểm tra checksum/digest/reference binding. Trong đó42 là legacy frozen reference, chỉ chấm cấu trúc TCA/F1 và ghi rõ reference_basis; không coi đây là bộ reference v2 đã được duyệt lại. Chỉ AG50 có approved v2 frozen reference cùng full-redacted evidence receipt được đối chiếu hash/tool/arguments. TA/AGA của42 capture legacy bị chặn;22 ca không có capture hoàn tất bị chặn toàn bộ. Không dựng transcript/tool output thiếu hoặc đổi metric lỗi thành0. Không có metric ERROR trong lượt này.

AG50: TA0.9523809523, TCA1, TCF1=1, AGA1. Sử dụng cùng capture cũ, physical_outcome PASS là bằng chứng của lần capture trước, không phải quan sát thiết bị mới. Điểm TA khác lượt trước không chứng minh agent cải thiện; không gọi thêm judge để chọn điểm đẹp hơn.

## Cấu hình/accounting

RAGAS0.4.3; Qwen2.5:7b theo digest trong capture. Judge GPT-5-mini Azure deployment hiện có. Ledger `/app/storage/evaluation/ragas-web-20261210/budget.sqlite3`, pricing `/app/reports/ragas-web-20261210/pricing.json` giữ nguyên. Input cap10000/request, concurrency2, SDK retries0,429 retries0, không tự retry metric. Các request nội bộ của metric khác nhau không phải retry.

15 request judge thực, chỉ cho AG50. Usage input97325, output2061, cached87680, reasoning1472 tokens. Cached/reasoning là thành phần usage, không cộng lại vào input/output. Cost theo usage và snapshot: **0.02845325 USD**, không phải hóa đơn; unreconciled reserved0. Chi phí/usage theo ca và nhóm có trong JSON/Excel; không phân bổ giả chi phí sang metric khi ledger chỉ quy thuộc ca.

## Artifact

- `backend/reports/agent65-final-rescore-20261213/manifest.json`: cấu hình, source hashes, gate và retry policy.
- `capture-inventory.json`: kiểm kê metadata nguồn.
- `cases/AG01.json` đến `AG65.json`: điểm/status/lý do, source capture, actual/reference, transcript đã redact, usage/cost.
- `audit/`: judge request/response và structured metric intermediate đã redact; không lưu chain-of-thought.
- `results.json`: đủ65 ca và summary từng nhóm, raw metrics; không canonicalize để tăng điểm.
- `outputs/agent65-final-rescore-20261213/results.json` và `agent65-final-results.xlsx`: bản bàn giao. Excel có Summary, Cases, Metrics, Calls, Usage, GroupUsage, Review, Replacements, Limits. Cells thiếu điểm để trống, status/lý do ở cột riêng; JSON dùng null.

Muốn có đủ TA/AGA cho65 ca cần reference v2 được duyệt và capture mới đầy đủ cho các ca thiếu, với điều kiện thật và UI/operator cho ca điều khiển. Không thể thu được đủ260 điểm hợp lệ bằng chấm lại những artifact hiện có mà vẫn giữ gate.
