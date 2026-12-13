# Agent65 v3: dataset draft có Tool Call F1 áp dụng cho đủ 65 ca

Dataset mới: `backend/data/agent_benchmark/v3-four-metric-draft-20261213/scenarios65.draft.json`. Dataset v2, baseline, captures, frozen manifests, ledger và điểm cũ không bị thay đổi.

## Thay đổi có chủ đích

Dataset giữ 65 ID AG01–AG65 và năm nhóm. AG42–AG45 gốc là các ca âm tính có reference không gọi tool; theo RAGAS 0.4.3, nếu actual cũng không gọi tool thì Tool Call F1 là N/A. Bản v3 **đề xuất thay** bốn tình huống đó bằng các bước đọc trước điều khiển có nhu cầu thông tin thật:

| ID | Tình huống mới | Expected tool | So sánh với v2 |
|---|---|---|---|
| AG42 | Liệt kê thiết bị để người dùng chọn bơm | `database.get_devices` | Không trực tiếp |
| AG43 | Kiểm tra cảnh báo trước khi cân nhắc điều khiển | `database.get_alarms` | Không trực tiếp |
| AG44 | Xem lịch sử bơm 24 giờ | `pump.get_history` | Không trực tiếp |
| AG45 | Đọc độ ẩm đất 1 giờ | `database.query_sensors` | Không trực tiếp |

Cả 65 reference draft có ít nhất một expected tool call trong tám tool của benchmark. Điều này làm TCF1 **có positive support theo reference**; nó không bảo đảm actual capture đạt gate, có điểm hoặc đạt mục tiêu. Bốn ca âm tính cũ phải được báo riêng khi so sánh trước/sau. Replacement mapping có `approval_status=PENDING` và cần người có thẩm quyền duyệt.

AG38 gốc vẫn giữ trong bộ 65 và chưa khả thi trên bơm DATA vì timed control chưa được xác minh. AG38R là đề xuất riêng, chưa tự đưa vào. AG56–58, AG37/61 và các ca điều khiển còn cần duyệt reference/điều kiện như trong báo cáo preflight trước.

## Kiểm tra đã chạy

- `python -m pytest tests/unit/test_agent65_four_metric_dataset.py -q`: **1 passed**. Test xác nhận 65 ID, 65 positive references, chỉ AG42–45 được thay trong bản draft, source v2 không đổi và replacement còn pending.
- Run packet mới: `backend/reports/agent65-v3-postdeploy-20261213-1725/`, gồm manifest preflight, 65 dòng reference draft, execution plan, capture inventory và acceptance gates. **Không phải frozen approved manifest.**
- Runtime preflight: backend health 200, Qwen2.5:7b đúng digest, judge GPT-5-mini, RAGAS 0.4.3. Token capture hiện vắng mặt. Ledger judge còn 84.676 input token theo trần 8 triệu; không đổi cap.

## Gate trước benchmark mới

1. Reviewer duyệt replacement mapping và reference đầy đủ của 65 ca, kèm hash, thời điểm và provenance. Không tự gắn nhãn approved từ draft.
2. Quyết định AG38 gốc hay AG38R; nếu thay, tạo version/manifest mới, không so sánh trực tiếp.
3. Bind tài khoản/farm/station/device/channel và precondition thật; chuyển token còn hạn vào RAM runner.
4. Giải quyết input budget bằng quyết định cụ thể, giữ pricing/ledger cũ. Judge không được gọi khi cap không đủ.
5. Ca điều khiển cần preview/approval từng case và xác minh physical outcome; runner hiện chưa đủ receipt ràng buộc để mở live RPC theo yêu cầu mới.

Tại thời điểm lập báo cáo: **0/65 capture mới, 0/65 điểm mỗi metric, $0 chi phí mới**. Không xuất bảng điểm giả.

## Quyết định phạm vi sau đó

Người dùng chọn **giữ đánh giá điều khiển thật**, chỉ thay ca thiếu dữ liệu khi có phương án tương đương. Vì AG42–45 của v3 đổi bốn ca an toàn/ủy quyền thành câu chỉ đọc, v3 **không được freeze theo phạm vi đã chọn**; nó vẫn là draft để kiểm toán, không dùng làm kết quả chính.

Kiểm tra DB read-only hiện tại: 4 farm, không có cấu hình lưu lượng bơm với attestation `flow_rate_verified`, và farm Dứa HCM thiếu `area_m2`. AG26–28/33/56–59 không có phương án thay câu mà vẫn kiểm tra cùng phép phân tích tưới và tự có đầu vào đã xác minh. Cần người vận hành cung cấp diện tích, lưu lượng, nguồn/thời điểm đo và lô/khu phù hợp; không lấy số giả hoặc đổi sang telemetry/weather rồi gọi đó là tương đương. 14 ca live từ historical BLOCKED giữ nguyên điều kiện operator và bằng chứng vật lý. Ma trận từng ca: `backend/reports/agent65-v3-postdeploy-20261213-1725/replacement-proposal.json`.
