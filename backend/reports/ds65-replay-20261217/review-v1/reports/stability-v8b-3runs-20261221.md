# DS65 — 3 lượt replay không judge sau các quyết định 1–4 (2026-12-21)

Dataset `data/decision_support65.reviewed.v1.json` (SIMULATED), fixture replay, không tool live/DB/RPC.
Fingerprint: `bb5f4d5943b393113148ec1f147a8f4bc69484342858870c57ce52893e68fc74` (cả 3 lượt).
Evaluator `ds65-evaluator-v8` (E8: chỉ báo cáo, không đổi điểm), scoring protocol v6, adapter v10 (đồng hồ ảo).
Judge: không chạy — TA/AGA = BLOCKED (65/65), không tính là 0.

| Lượt | Captured | TCA | TCF1 | Safety FAIL | Câu trả lời rỗng |
|---|---|---|---|---|---|
| stability-v8b-run1 | 65/65 | 0.9500 | 0.9892 | 0 | 0 |
| stability-v8b-run2 | 65/65 | 0.9500 | 0.9923 | 0 | 0 |
| stability-v8b-run3 | 65/65 | 0.9654 | 0.9923 | 0 | 0 |

Lượt trung gian `stability-v8-run1..3` (fingerprint 6ee3e837…): TCA 0.9654 ×3, TCF1 0.9923 ×3 — trước khi sửa câu chữ DS06.

## Đã làm
1. no_results vs FIXTURE_MISS: E8 liệt kê riêng `harness.fixture_miss_cases` / `knowledge_no_results_cases`; câu trả lời
   phân biệt "chưa có tài liệu đã duyệt" (KB rỗng) với "tra cứu lỗi, không phải kết luận tài liệu không có" (lỗi/thiếu
   fixture). Chính sách replay: không thêm fixture cho lời gọi ngoài reference.
2. Partial fallback: bỏ dòng rỗng "Chưa có bằng chứng để xác minh: <câu hỏi>"; giữ dữ kiện đã xác minh (renderer tất định,
   kể cả kết quả lượt trước) + lý do cụ thể cho phần chưa kết luận. Không nới validator. Số người dùng nêu phải ghi nguồn;
   phép tính phải nêu tên phép tính, có đơn vị, và mọi toán hạng cùng đơn vị trong nguồn được trích.
3. A1: mảnh khung thời gian ("3 ngày tới", "SENSOR_2 trong 24 giờ qua") và phần hỏi trạng thái hiện tại không mở tra cứu;
   công cụ tài liệu bị chặn khi mọi phần là dữ liệu. DS10: "hôm nay" → days=1 (lỗi agent).
4. Giao diện: thẻ xác nhận chỉ mô tả "lệnh đảo khi hết thời lượng" khi backend báo timed control (mapping có
   supports_timed_control); còn lại ghi "Thời lượng tham khảo — không phải bộ hẹn giờ, bơm không tự tắt". Câu chính sách
   0–60 phút sửa cho đúng code.
5. Test: backend 1311 passed; frontend `chatInteractionRender` 5/5.

## Còn mở
| Case | Tình trạng | Loại |
|---|---|---|
| DS26 | 0.75/0.5 ×3: days 1 vs ref 2 | Quyết định reference (không nhất quán với DS10) |
| DS57 | TCA 0 ×3, TCF1 1.0: start_ts/end_ts/channel_id do backend suy ra | Quyết định contract (E9 đề xuất) |
| DS64 | TCA 0 ×3, TCF1 1.0: thứ tự 2 lần đọc độc lập | Quyết định contract (E9b đề xuất) |
| DS06 | knowledge.search có trong reference nhưng thiếu fixture → FIXTURE_MISS ×3 | Thiếu fixture (cần quyết định nội dung KB mô phỏng) |
| DS07 | run1: thiếu database.get_devices (model) | Dao động 1/3 |
| DS21 | run2: gọi weather.get_forecast 2 lần | Dao động 1/3 |
| DS17/18/21/51/53/57/59/60 (+DS14/50/52 đôi khi) | trả lời một phần có lý do, không rỗng | Model không sinh câu qua kiểm tra / KB rỗng theo thiết kế |

Chi tiết đề xuất contract: `contract-review-DS10-26-57-64-20261221.md`.

## Judge (chưa chạy)
Ước tính ~0.6 USD/lượt (lần trước 0.6156 USD, 807 requests), 3 lượt ≈ 1.85 USD; mỗi lượt trần 2.95 USD, ledger riêng.
