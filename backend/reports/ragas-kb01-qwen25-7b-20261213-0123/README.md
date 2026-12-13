# KB01 — Qwen2.5:7b / GPT-5-mini

Chỉ chạy KB01: một lần truy xuất `knowledge.search`, một lần sinh câu trả lời Qwen và một lượt chấm bốn metric. Không chạy KB02–KB35, không web fallback, không chấm lại để thay đổi điểm.

## Kết quả thực tế

| Metric RAGAS | Điểm | Trạng thái | Ngưỡng đang cấu hình |
| --- | ---: | --- | ---: |
| Context Precision | 0.9999999999 | SCORED | 0.80 |
| Context Recall | 1.0 | SCORED | 0.90 |
| Faithfulness | 0.0 | SCORED | 0.95 |
| Response Relevancy | 0.8202141216362423 | SCORED | 0.85 |

Faithfulness và Response Relevancy không đạt ngưỡng. Faithfulness 0.0 là điểm do RAGAS/Judge trả về, không phải lỗi API được đổi thành 0; cả bốn metric có `cache_hit=false`, không có lỗi thực thi. Không có đủ dữ liệu để kết luận nguyên nhân chi tiết của Faithfulness 0.0: lần chạy này lưu identity/usage receipts, không lưu nội dung phản hồi trung gian của Judge. Không suy đoán hoặc sửa điểm. Đây là một ca thử đơn lẻ, không đại diện cho toàn bộ bộ 35 câu hoặc hiệu năng tổng quát của model.

## Model và bằng chứng

- Model yêu cầu và model Ollama trả về: `qwen2.5:7b`, 7.6B, GGUF Q4_K_M.
- Digest trước/sau capture: `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`.
- Judge thực tế: `gpt-5-mini-2025-08-07` (Azure deployment `gpt-5-mini-334752`). Không dùng GPT-5 đầy đủ làm Judge.
- Ba context: hai chunk của DOC-001 và một chunk của DOC-008. Tất cả được đối chiếu DB: active, không superseded, APPROVED/PUBLISHED, embedding completed; nội dung khớp chunk đã lập chỉ mục.
- Corpus 12 tài liệu được đối chiếu hash PDF/Markdown trước capture.
- Qwen nhận query và nội dung/title của các chunk thực tế; đáp án tham chiếu chỉ được đưa vào record chấm sau capture. Reference answer và reference-source quotes không được đưa vào prompt sinh câu trả lời.
- Reference có trạng thái `source_grounded_draft_not_expert_reviewed`, giữ nguyên từ dataset người dùng cung cấp.

## Usage và chi phí

- Qwen cục bộ: 1,208 prompt tokens, 72 generated tokens. Không phát sinh phí API cloud cho bước sinh này; chi phí điện/GPU cục bộ chưa đo.
- Judge: 9 request hoàn tất, đều được đối soát usage thực tế: 8,876 input tokens, 2,311 output tokens; 1,344 reasoning tokens đã nằm trong output tokens, không cộng hai lần; cached tokens = 0.
- Chi phí tính từ usage thực tế theo snapshot giá đã cấu hình: **0.006841 USD**. Không có reservation chưa đối soát. Đây là phép tính theo token và snapshot giá, không phải hóa đơn nhà cung cấp.
- Môi trường đánh giá riêng: `/app/evaluation/.venv-ragas`. Không nâng cấp môi trường Python ứng dụng. Judge chỉ được bật trong tiến trình đánh giá; cờ Judge của ứng dụng vẫn tắt.
- 9 kiểm thử runner/wiring đạt, không gọi API trong các kiểm thử này.

## Artifact

- [preflight.json](preflight.json): model/digest, kiểm tra corpus/hash, cấu hình Judge không chứa khóa.
- [knowledge-search.json](knowledge-search.json): kết quả truy xuất thô.
- [capture.json](capture.json): query, context, response, model và usage Qwen.
- [generation-request.json](generation-request.json): prompt chính xác gửi Qwen, không có reference answer.
- [generation-response.json](generation-response.json): phản hồi Ollama nguyên gốc.
- [scores.json](scores.json): bốn điểm thật, lỗi, Judge receipts, usage và ledger chi phí.
- [verification.json](verification.json): đối chiếu model/context/DB, phiên bản thư viện và hash artifact.

## Chạy lại trong một run-dir khác

Runner mới dùng lại `app.evaluation.ragas_adapter.RagasScorer`; không gọi exporter Web lịch sử hoặc các metric TA/TCA/TCF1/AGA. `--model` bắt buộc ở mọi stage và phải khớp manifest; đổi model hoặc digest giữa preflight/capture sẽ bị chặn. Capture và score không ghi đè các artifact đã có.

```text
docker compose exec -T backend /app/evaluation/.venv-ragas/bin/python -m scripts.ragas_kb35 --stage run --model qwen2.5:7b --case-id KB01 --run-dir reports/<new-7b-run-dir> --enable-judge
```

Có thể chạy riêng `--stage preflight`, `capture`, `score` và `verify` với cùng `--model`, `--case-id`, `--run-dir`. Stage `verify` chỉ đọc artifact/DB, không gọi lại retrieval, Qwen hoặc Judge.
