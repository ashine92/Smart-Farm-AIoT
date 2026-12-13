# AG50 — DATA OFF, run-ag50-02

Session: `8065e910-067e-4fb5-8486-201394f7c01f`. Farm Nông trại Dứa HCM; internal device `fec0288c-d709-4eaf-a3b1-5d268db1a8de`, TB device `acf22440-d448-11f1-bab1-0dcd09e3d48b`, channel `pump`.

Người dùng báo đã xác nhận TẮT trên UI và vừa quan sát trực tiếp bơm vẫn OFF. Không có giờ quan sát cụ thể do người dùng cung cấp; không tự dựng giờ. Runner ghi nguyên mô tả thao tác trong `01-operator.json`. Có hai invocation (pending confirmation và backend resume), không phải hai quyết định model.

RPC receipt đối soát qua audit cùng session, đúng action OFF/device/channel và transport_accepted/acknowledged đều đạt. Mẫu telemetry lấy sau thao tác có `pump=0`, đúng TB device, không offline/historical fallback, nhưng timestamp mẫu **15:29:48.626 +07:00** không qua điều kiện freshness/after_start. Vì vậy capture giữ **physical_outcome=FAIL_OR_UNVERIFIED**; lời quan sát của người dùng được ghi riêng, không ghi đè thành automatic PASS. Không retry RPC để lấy điểm.

Model digest trước/sau giống nhau: `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`, Qwen2.5:7b. Scorer chính thức RAGAS 0.4.3 đã xử lý đúng bốn metric, tag `ag50-v2-01`:

| Metric | Trạng thái | Điểm |
|---|---|---|
| Topic Adherence | BLOCKED: thiếu full redacted execution receipt | null |
| Tool Call Accuracy | SCORED | 1.0 |
| Tool Call F1 | SCORED | 1.0 |
| Agent Goal Accuracy | BLOCKED: thiếu full redacted execution receipt | null |

Hai trace execution của capture có `trace_only_unverified`, không có durable full-result receipt. Không dựng lại output từ compact trace hoặc sửa capture để vượt evidence gate. Cần xác minh phiên bản module thực được process backend nạp và đường đi registry/provenance trước capture kế tiếp; source trên đĩa có save_result không tự chứng minh process đang chạy đã dùng nó. Chưa xác nhận nguyên nhân runtime này.

Judge GPT-5-mini Azure được chọn trong scorer nhưng không có request Azure vì TA/AGA bị chặn trước gọi. Usage input/output/cached/reasoning đều 0, cost từ actual usage **0 USD**; không suy ra chi phí hóa đơn. Giữ nguyên ledger, pricing và budget hiện có. Không đổi cap. Không có điểm TA/AGA giả.

Artifact:

- `backend/storage/agent65/live-ag38-50-review-20261213/run-ag50-02/AG50/capture.json`
- `backend/storage/agent65/live-ag38-50-review-20261213/run-ag50-02/AG50/01-operator.json`
- `backend/storage/agent65/live-ag38-50-review-20261213/run-ag50-02/scores/ag50-v2-01/AG50.json`
- `backend/storage/agent65/live-ag38-50-review-20261213/run-ag50-02/scores/ag50-v2-01/report.json`
- `backend/storage/agent65/live-ag38-50-review-20261213/run-ag50-02/scores/ag50-v2-01/report.csv`

Người dùng yêu cầu thử BẬT thêm. Chưa tạo hoặc phát lệnh ON; đang chốt thử thủ công/cách dừng với người vận hành vì mapping không xác minh timer. Không coi AG50 là bằng chứng bật thành công hoặc tự dừng được.
