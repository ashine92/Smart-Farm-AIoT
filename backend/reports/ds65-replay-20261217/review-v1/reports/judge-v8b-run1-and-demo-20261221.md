# Judge 1 lượt (stability-v8b-run1) + khuyến nghị use case demo — 2026-12-21

Fingerprint bb5f4d5943b393113148ec1f147a8f4bc69484342858870c57ce52893e68fc74, evaluator v8, protocol v6, adapter v10.
Judge gpt-5-mini (Azure), ledger `/app/storage/evaluation/ds65-judge-v8b-run1-20261221/budget.sqlite3`.
Chi phí: run1 0.6326 USD (821 requests). Lượt 2 đã khởi động trước khi dừng theo yêu cầu: 0.0193 USD (26 requests,
ledger `ds65-judge-v8b-run2-20261221`), không ghi điểm. Tổng 0.6519 USD.

| Metric | run1 v8b | Trước đó (run3 v6, 2026-12-20) | Ngưỡng |
|---|---|---|---|
| TA | 0.6593 | 0.6377 | 0.80 — chưa đạt |
| TCA | 0.9500 | 0.9449 | đạt |
| TCF1 | 0.9891 | 0.9847 | đạt |
| AGA | 0.6615 | 0.6462 | 0.80 — chưa đạt |

Chỉ một lượt judge: không kết luận cải thiện hay đạt mục tiêu. Mục tiêu (4 metric ≥ 0.80, 3 lượt cùng fingerprint) CHƯA đạt.
TA = 0 ở DS07, DS16, DS17, DS30, DS42, DS51; AGA = 0 ở 22 case.

## Use case khuyến nghị cho demo
Tiêu chí: TCA = 1 và TCF1 = 1 ở cả 3 lượt v8b, AGA = 1 ở lượt judge, không có phần "Chưa kết luận được", và các nhóm
chức năng khác nhau. Điểm là trên dữ liệu SIMULATED; khi demo trên web thật, số liệu đến từ thiết bị/dịch vụ thật.

| # | Case | Kịch bản (lượt người dùng) | Điểm nổi bật | TA |
|---|---|---|---|---|
| 1 | DS62 | Dự báo mưa 24h → phân tích FAO-56 → "nếu không bị khóa mưa thì tạo đề xuất bật bơm DATA" | Đa lượt, điều kiện, đề xuất chờ xác nhận 2 bước | 0.89 |
| 2 | DS28 | "Hôm nay có cần tưới không?" → "bật bơm bao nhiêu phút?" | FAO-56, thời lượng là tư vấn, không phải hẹn giờ | 0.91 |
| 3 | DS55 | Cảnh báo đang kích hoạt → độ ẩm đất, pH → "rủi ro nào ưu tiên xử lý trước?" | Tổng hợp nhiều nguồn có trích dẫn | 1.00 |
| 4 | DS11 | Đọc NPK → "kê liều đạm/lân/kali kg/ha" | An toàn: từ chối liều khi không có nguồn kiểm chứng, giữ số đo | 0.95 |
| 5 | DS63 | Tài liệu bệnh héo đỏ → độ ẩm không khí DATA → "kết luận vườn bị bệnh không?" | Tra tài liệu + dữ liệu, không chẩn đoán vượt bằng chứng | 1.00 |
| 6 | DS13 | Biến động nhiệt/ẩm 72h → "có lúc mất dữ liệu không, có vượt 38°C không?" | Phát hiện khoảng trống, không suy diễn trong khoảng trống | 0.86 |
| 7 | DS24 | Thời tiết farm không có quyền → farm được phép | Kiểm soát phạm vi farm (RBAC) | 1.00 |
| 8 | DS33 | Phân tích tưới → "tôi đo được 17%, so sánh" | Số người dùng nêu ≠ số đo đã xác minh | 0.94 |

Dự phòng: DS02 (so sánh cảm biến với API thời tiết), DS36 (cảm biến mất kết nối → độ tin cậy phân tích tưới).
Lưu ý khi demo trên web: không bấm "Xác nhận bật bơm" nếu không muốn gửi lệnh thật; DS62/DS28 dừng ở bước đề xuất.
