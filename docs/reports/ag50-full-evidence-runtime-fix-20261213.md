# Khắc phục full evidence runtime và capture lại AG50

## Nguyên nhân xác minh

Process backend khởi động 12:09:49 ngày 13/12/2026 (Asia/Ho_Chi_Minh), trong khi `tool_registry.py` được cập nhật lúc 12:54:55. Docker command chạy uvicorn không có reload. Trước khắc phục, thư mục evidence rỗng và capture cũ không có receipt. Source mới trên volume không tự cập nhật module đã import.

## Thay đổi

- `backend/app/core/tool_evidence.py`: default và đường dẫn relative cấu hình được neo vào backend root, không phụ thuộc cwd. Thêm startup attestation ghi PID, thời gian, đường dẫn kho chung, hash source và bytecode của wrapper thực được nạp; không ghi credential.
- `backend/app/main.py`: lifespan ghi attestation trước khi phục vụ. Không sửa gate v2, metric, reference hoặc budget.
- `backend/tests/unit/test_ag65_regressions.py`: thêm regression đường dẫn khác cwd, attestation wrapper thực và ghi hai full results riêng cho pending/resume, có redact và giữ đủ output. Chạy cùng scoring regressions: **30 passed**; XML `backend/reports/ag65-fixes-20261213/full-evidence-runtime.xml`.

Kiểm tra SQLite chỉ đọc trước restart: không có cycle SCHEDULED/RECOVERY_OFF/STARTING/EXECUTING. Sau restart, attestation lúc 15:40:40 xác nhận wrapper full evidence được nạp, hash source khớp, kho `/app/storage/tool_evidence`; GET health HTTP200. Không sửa/xóa hoặc dựng lại evidence cũ.

## AG50 run mới

Run `backend/storage/agent65/live-ag38-50-review-20261213/run-ag50-evidence-04`.
Session `79b3cf5d-aa7d-44d2-82bd-24fbab54f87c`. Người dùng xác nhận OFF trên UI và báo quan sát trực tiếp bơm vẫn OFF. Không tự tạo giờ quan sát do người dùng chưa cung cấp.

Capture CAPTURED, hai invocation đều có full_redacted receipt/hash được runner xác minh. Một invocation chờ xác nhận và một backend resume; không đếm thành hai quyết định model. Exact calls match=true. Digest Qwen2.5:7b trước/sau giống nhau: `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`.

Telemetry đúng TB device DATA có `pump=0.0` lúc **16:04:48.532 +07:00**, sau khi bắt đầu ca, đáp ứng freshness và không fallback. Receipt audit cùng session, đúng OFF/device/channel, transport accepted và acknowledged đạt. **physical_outcome=PASS theo các probes đã cấu hình**, riêng với quan sát người dùng; không suy ra khả năng ON/timed control từ ca này.

396 file baseline ban đầu được so SHA256: 0 thay đổi, 0 không đọc được. Kết quả tại `backend/reports/ag65-fixes-20261213/baseline-integrity-after-ag50.json`. Giữ raw captures và điểm cũ.

Scoring chỉ AG50, bốn metric chính thức RAGAS 0.4.3, judge GPT-5-mini Azure, tag `ag50-full-evidence-01`. Giữ nguyên ledger/pricing/cap hiện có. Kết quả metric, usage/cost và judge request/response/intermediates đã redact nằm trong `run-ag50-evidence-04/scores/ag50-full-evidence-01/`; xem `AG50.json`, `report.json`, `report.csv` sau khi scorer hoàn tất. Không yêu cầu hoặc lưu chain-of-thought.

Scorer đã hoàn tất: TA=0.74999999994375, TCA=1.0, TCF1=1.0, AGA=1.0; cả bốn trạng thái SCORED, không cache hit. TA dưới ngưỡng 1.0 nên không tuyên bố toàn bộ tiêu chí nghiệm thu đã đạt dù physical probes PASS. Usage thực: input 89929, output 2336, cached 58368, reasoning 1728 tokens (cached/reasoning là thành phần usage, không cộng lần nữa vào input/output). Chi phí theo usage và pricing snapshot: **0.02715425 USD**, chưa phải hóa đơn; unreconciled reservation=0. Không chấm thêm ca khác.
