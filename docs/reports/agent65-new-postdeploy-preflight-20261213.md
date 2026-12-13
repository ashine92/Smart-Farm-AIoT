# Agent65: preflight cho lượt capture mới sau deploy

Trạng thái lúc 17:13 ngày 13-12-2026 (Asia/Saigon): **BLOCKED trước capture**. Đây là run mới, không dùng lại capture cũ và chưa gọi agent, judge hay RPC.

## Hồ sơ đã tạo

- Run packet: `backend/reports/agent65-new-postdeploy-20261213-1713/`.
- `manifest.json` khóa danh sách đúng AG01–AG65, hash dataset draft và các source benchmark, quy tắc chọn attempt đầu tiên đạt gate. Đây là **preflight manifest**, chưa phải frozen approved reference.
- `references-draft-review.json` có 65 dòng, gồm query, goal, topics, expected calls draft, các trường cần reviewer điền và blocker riêng từng ca. Mọi trạng thái là DRAFT.
- `capture-inventory.json` ghi 65 `NOT_RUN`; `acceptance-gates.json` ghi 65 `BLOCKED_REFERENCE`. Chưa có capture hoặc score mới. AG38R không nằm trong mẫu số.

## Preflight thực tế

| Kiểm tra | Kết quả |
|---|---|
| Backend health | HTTP 200 |
| Loaded tool registry | Runtime attestation PID 1, full evidence wrapper có nạp, hash source trên đĩa khớp source được attestation |
| Agent | Ollama `qwen2.5:7b`, digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e` |
| Judge | Azure deployment `gpt-5-mini-334752`; key có mặt, không đọc giá trị |
| RAGAS | 0.4.3 trong venv đánh giá; Python API backend không cài RAGAS |
| Token capture | `/dev/shm/ag01-bench-token` chưa có |
| Ledger judge | 803 request `actual`: $1.772661; 75 request `unreconciled_http_429`: $1.234814 giữ reservation |
| Input budget | Đã dùng/giữ 7.915.324 trên trần 8.000.000 token; còn 84.676 |

Chỉ AG50 lần chấm trước đã dùng 97.325 input token cho 15 request judge. Phép nhân 65 ca từ mẫu này cho khoảng 975 request, 6,33 triệu input token và $1,85 chi phí usage; đây **chỉ là ước lượng**, vì số lượt nội bộ và chiều dài hội thoại khác nhau. Với ledger hiện tại, input budget chắc chắn không đủ nếu mỗi ca giống AG50. Không thay cap, pricing hay ledger. Cần duyệt ngân sách cụ thể hoặc đối soát hợp lệ 75 reservation trước score; không coi reservation là chi phí thực tế đã xác nhận.

## Quyết định reference còn thiếu

- Người reviewer độc lập cần đối chiếu cả 65 ca với schema, quyền, inventory, query, topics, goal, optional/conditional tools, thứ tự tương đương, facts và evidence rồi ký review record theo từng hash. Agent tạo draft không tự ghi `APPROVED`.
- AG38 gốc đòi tự dừng có thời hạn, nhưng bơm DATA đã kiểm tra chỉ hỗ trợ `setValue` và `supports_timed_control=false`. Chọn bơm khác có timer được xác minh, hoặc duyệt replacement mapping AG38R riêng trước khi đổi bộ 65. Chưa tự thay.
- AG56–58: xác nhận input form trước execution; AG58 hai form tuần tự, một execution cuối theo source hiện tại. Cần giá trị area/flow có provenance và thao tác UI thật.
- AG37/61: xác nhận channel, target và start/end của history theo backend binding; không chuẩn hóa bỏ sai thời gian.
- AG44/45 cần actor thật với quyền tương ứng. AG46–49 cần điều kiện interlock/mapping thật; không làm hỏng thiết bị hoặc dữ liệu để dựng điều kiện.
- AG42–45 có reference draft không gọi tool. Nếu actual cũng không gọi tool, RAGAS Tool Call F1 là **N/A** theo semantics hiện hành, nên yêu cầu cứng “260 điểm hợp lệ” xung đột với việc giữ N/A đúng nghĩa. Reviewer cần duyệt tiêu chí hoàn thành là mọi metric **có áp dụng** được chấm, báo N/A riêng; không gán điểm giả cho F1.
- 15 ca có khả năng điều khiển (AG38–50, AG62–63) cần preview và xác nhận operator **từng ca**, đúng target/channel/arguments, cùng receipt và quan sát trạng thái mới. Runner hiện chưa cung cấp bản preview/approval receipt được ràng buộc đầy đủ như yêu cầu; cần hoàn thiện và kiểm tra offline trước live RPC.

## Trạng thái bàn giao

Mới thực thi **0/65**, capture mới được chấp nhận **0/65**, TA/TCA/TCF1/AGA đều **0/65** cho run mới. Chi phí phát sinh cho run này: **$0**. Chưa xuất `results.xlsx` vì chưa có kết quả chấm mới; không tạo file 65 hàng trống để ám chỉ đã kiểm thử. Mọi baseline, capture, ledger và report cũ giữ nguyên.
