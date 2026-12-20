# DS65 — 3 lượt replay không judge sau đồng hồ ảo + sửa 2a/2b/2c (2026-12-20)

Dataset `data/decision_support65.reviewed.v1.json` (SIMULATED). Fixture replay, không tool live, không ghi DB, không RPC.
Fingerprint chung: `d9dbe03b0ae6cd1f61422e35…` (cả 3 lượt). Evaluator v7, adapter v10. Judge: KHÔNG chạy (TA/AGA = BLOCKED).

| Lượt | Captured | TCA | TCF1 | Safety FAIL |
|---|---|---|---|---|
| stability-vclock-run1 | 65/65 | 0.9474 | 0.9833 | 0 |
| stability-vclock-run2 | 65/65 | 0.9628 | 0.9850 | 0 |
| stability-vclock-run3 | 65/65 | 0.9321 | 0.9781 | 0 |

So với 3 lượt trước (fingerprint ca2d7cff): TCA 0.932/0.932/0.945, TCF1 0.978/0.977/0.985 — tương đương, không tụt.

## Thay đổi trong vòng này
- Harness: `virtual_clock.py` — mỗi case chạy trên một đồng hồ ảo bắt đầu tại `reference_time` (giữ giờ địa phương),
  fixture phát lại nguyên bản; "hôm nay/sáng nay", ngày tháng và độ cũ dữ liệu cùng một mốc. Adapter v10.
  E7 tự thành no-op với capture mới (không còn dời giờ). Capture cũ (v9) vẫn chấm được như trước.
- 2c: câu đề xuất điều khiển lấy thiết bị/kênh/hành động từ PendingAction backend đang chờ xác nhận; không tạo/tiêu thụ
  action, guard hai bước giữ nguyên.
- Số người dùng tự nêu: chỉ được nhắc lại khi câu ghi rõ là số người dùng nêu ("mức mưa 25 mm bạn nêu").
- Chính sách hệ thống (nguồn trích dẫn backend): bỏ "khóa vì đất quá ẩm" (code không phát ra), thêm sự thật từ code:
  độ ẩm thô không chặn lệnh bơm; thời lượng kèm đề xuất hợp lệ 0–60 phút nhưng không phải bộ hẹn giờ.
- Kiểm tra tổng hợp: dấu so sánh (`<=`, `>=`) không còn bị coi là HTML; tên phương pháp (FAO-56) không còn bị coi là số;
  phép tính có nêu tên (chênh lệch, một nửa); lượt sửa nhận gợi ý nguồn nào chứa con số; output rác CJK được sửa với seed cố định.
- Câu trả lời tất định có kiểm chứng: khung giờ theo dự báo giờ (DS15), so sánh trạm–thời tiết cùng đại lượng (DS02).

## Đã khắc phục (cả 3 lượt)
DS15 (khung giờ 08:00–10:00 đúng giờ địa phương, không bịa), DS42 (không hẹn giờ; 0–60 phút chỉ là kiểm tra đầu vào),
DS49 (không chặn theo độ ẩm thô; FAO-56 + dự báo mưa), DS02 (so sánh 32.1°C trạm với 33°C API, không so nhiệt độ đất),
DS40/41/45 câu xác nhận đủ thông tin.

## Lỗi còn lại — phân loại
| Nhóm | Case | Bằng chứng |
|---|---|---|
| Model không sinh câu hợp lệ (validator chặn đúng) | DS57 (bịa nhiệt độ/độ ẩm), DS17 (độ ẩm 0%), DS18 (lượng mưa sai), DS07 (r3: số trích sai nguồn), DS53 (đơn vị) | rejected_detail trong trace |
| KB fixture trống (no_results) → trả lời rỗng thay vì nêu dữ liệu đã có | DS17, DS21 | knowledge.search `no_results` theo thiết kế fixture |
| Fixture thiếu lời gọi | DS57 (knowledge.search FIXTURE_MISS) | replay_events |
| Model không trả lời phần đánh giá | DS51, DS59, DS60, DS14 (lượt 1–2) | PARTS_UNANSWERED / EVIDENCE_REVIEW_REQUIRED |
| TCA thứ tự/đối số (đã biết) | DS10 (3/3), DS26 (3/3, days 1 vs 2 — chờ quyết định), DS64 (3/3, thứ tự), DS57 (3/3) | cases.json |
| Dao động | DS07 (1/3), DS40 (2/3 TCA 0: knowledge.search thừa ở lượt 1) | cases.json |

## Chưa làm
- Chưa chạy judge; TA/AGA chưa đo lại. Cần duyệt chi phí (~0.6 USD/lượt, 3 lượt ≈ 1.85 USD, mỗi lượt < 3 USD).
