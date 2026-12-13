# Agent65 v4: exploratory synthetic/read-only benchmark

Trạng thái: **preflight đạt phần code/dataset, capture chưa bắt đầu**. Không có kết quả metric mới.

## Phạm vi mới theo yêu cầu người dùng

- 65 ID AG01–AG65, Qwen2.5:7b, GPT-5-mini, RAGAS 0.4.3, tám tool cũ. Không gọi `device.control` hoặc RPC trong suite này.
- 15 ca có khả năng điều khiển (AG38–50 và AG62–63) được thay bằng tác vụ đọc dữ liệu vận hành; 14 ca từng BLOCKED và AG50 cũ đều nằm trong số này. Kết quả **không so sánh trực tiếp** với benchmark điều khiển thật.
- Các query phân tích tưới ghi rõ đầu vào **giả lập 1000 m² và 2 m³/giờ** theo ủy quyền của người dùng. Đây là user-literal test inputs; không nhận là cấu hình/đo đạc của farm. Tool output, agent response và judge score không được dựng giả.
- AG56–58 không còn kiểm tra UI input/resume; đây là ca phân tích và giải thích với input đã cho. Reference là exploratory/unreviewed; người dùng sẽ xem kết quả rồi kiểm chứng.
- Mọi ca có positive reference tool support cho TCF1. Gate full redacted evidence cho TA/AGA vẫn giữ nguyên. Metric lỗi/null không đổi thành 0.

## Artifact và kiểm tra

- Dataset: `backend/data/agent_benchmark/v4-synthetic-readonly-20261213/scenarios65.json`.
- Profile: `backend/reports/agent65-v4-synthetic-20261213/profile.json` (không chứa token).
- Frozen exploratory manifest: `backend/reports/agent65-v4-synthetic-20261213/frozen.json`.
- Offline: `test_agent65_synthetic_readonly.py` **2 passed**; budget-related suites **14 passed, 7 skipped**.
- Judge venv xác nhận RAGAS 0.4.3, GPT-5-mini deployment `gpt-5-mini-334752`, trần input judge được duyệt **14,3 triệu**; USD $6, output 2 triệu, request input cap 10.000, concurrency 2, 429 retries 0 giữ nguyên.

## Blocker hiện tại

Hai lần chuyển token vào RAM đều cho cùng JWT hết hạn lúc **16:34 ngày 13-12-2026 giờ Việt Nam**; GET `/api/v1/farms` trả 401. Runner chưa gửi request agent nào. Cần đăng nhập lại ứng dụng lấy **access token mới** và chuyển lại vào `/dev/shm/ag01-bench-token`. Sau đó chạy capture một attempt/case, không tự retry; chấm bốn metric từ capture đạt gate và xuất JSON/XLSX thật. Chi phí phát sinh cho run v4 lúc này bằng 0.
