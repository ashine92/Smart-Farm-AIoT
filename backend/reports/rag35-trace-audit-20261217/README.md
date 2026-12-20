# RAG 35 (KB35) – kiểm tra pipeline & audit Faithfulness

Ngày: 2026-12-17. Bộ 35 câu `backend/data/kb35.json` **không bị sửa**. Không có lệnh nào gọi judge trả phí trong task này.

## 1. Trạng thái chạy

| Hạng mục | Trạng thái | Lý do |
|---|---|---|
| RAGAS CP / CR / F / RR (judge Azure gpt-5-mini) | **BLOCKED – không chạy lại** | `RAGAS_JUDGE_ENABLED=false`; judge trả phí và task không cấp ủy quyền chi phí. Không quy về 0. |
| Capture lại retrieval + generation (Qwen 2.5 7B cục bộ, judge tắt) | xem mục 4 | miễn phí, chỉ dùng Ollama + BGE-M3 cục bộ |
| Audit trên run cũ 2026-12-13 | DONE | `kb35-faithfulness-trace-audit.json` (chỉ đọc artifact) |

Số liệu RAGAS tham chiếu duy nhất hiện có là run cũ: `reports/ragas-kb02-35-qwen25-7b-20261213-batch01/KB01-KB35-results.json` (KB01 gộp từ `ragas-kb01-qwen25-7b-20261213-0123`), qwen2.5:7b, top_k 3, judge gpt-5-mini, chi phí judge ≈ 0.306 USD. Trung bình: CP 0.824, CR 0.798, **F 0.808**, RR 0.818 (35/35 SCORED).

## 2. Cấu hình pipeline đã kiểm tra (đọc code)
* Retrieval hybrid: BGE-M3 dense + sparse trên Qdrant, BM25 riêng, hợp nhất RRF (k=60); `hybrid_search_enabled=True`, `dense_weight=sparse_weight=0.5`; top_k 3.
* Chunking `structure_aware`, chunk tối đa ~800 ký tự (`app/rag/chunking.py`).
* Reranker `BAAI/bge-reranker-v2-m3` có code nhưng `reranker_enabled=False` và **model chưa có trong cache của container** (chỉ có bge-m3) → không chạy ablation rerank (sẽ phải tải model, ngoài phạm vi).
* Không có chế độ dense-only tách biệt: pipeline luôn trộn BM25 → không chạy ablation dense-only mà không sửa code.
* Lỗi nhỏ phát hiện: `app/rag_benchmark/dataset.py` có `DEFAULT_DATASET = backend/data/rag_benchmark/kb35.json` (không tồn tại); file thật là `backend/data/kb35.json`. Module này còn hard-code `qwen2.5:1.5b`. Run chuẩn trước đây dùng `scripts/ragas_kb35*.py`, không dùng module này. Chưa sửa (không ảnh hưởng kết quả; ghi nhận để quyết định).

## 3. Vì sao Faithfulness thấp? (audit run 2026-12-13, tín hiệu tất định)
Tín hiệu: `reference_doc_hit`, `all_reference_docs_hit`, `reference_number_recall` (tỉ lệ số trong đáp án tham chiếu có mặt trong context), `response_unsupported_numbers` (số trong câu trả lời không có trong context/câu hỏi), `abstains`.

| Nhóm | n | F TB | CR TB | doc hit | all docs hit | number recall | case có số không có trong context | từ chối |
|---|---|---|---|---|---|---|---|---|
| F < 0.8 | 11 | 0.536 | 0.712 | 1.000 | 0.909 | 0.927 | 4 | 2 |
| F ≥ 0.8 | 24 | 0.933 | 0.837 | 0.958 | 0.958 | 0.781 | 10 | 1 |
| Tất cả | 35 | 0.808 | 0.798 | 0.971 | 0.943 | 0.830 | 14 | 3 |

Kết luận có giới hạn:
* Nhóm F thấp **không** có retrieval kém hơn (doc hit 1.0, number recall 0.927 còn cao hơn nhóm F cao) → F thấp chủ yếu không do miss tài liệu.
* KB01, KB03 (F = 0): mọi số trong câu trả lời có trong context; verdict từng statement của judge **không được lưu** nên không quy được nguyên nhân (có thể do judge tách statement/diễn giải). Không kết luận thêm.
* KB28 (F 0.348, CR 0): câu trả lời liệt kê các bước 2–6 không có trong context → lỗi tổng hợp của generation.
* KB12 (F 0.5, CR 0): thiếu bảng tài liệu MD2-2019 trong top 3 (doc miss duy nhất của nhóm) + câu trả lời tự mâu thuẫn.
* Theo nhóm: `cultivation_conditions` F 0.565 thấp nhất; `tables_synthesis` 0.975 cao nhất.
* Quan sát thêm: context top-3 của KB02 (pH đất cho dứa) có chunk về "Đảng sâm" – nhiễu retrieval khác cây trồng, phù hợp với việc chưa bật reranker.

## 4. Capture lại (judge tắt) – `reports/rag35-capture-only-20261217/`
Lệnh: `scripts/ragas_kb35.py --stage preflight` rồi `--stage capture`, `--model qwen2.5:7b`, top_k 3, không `--enable-judge`. Preflight mỗi case: `READY_FOR_CAPTURE`, `capture_blockers: []`, `judge_blockers` = judge tắt + RAGAS không có trong Python của container (đúng chủ đích). Model digest `845dbda0…` giống run cũ. **35/35 CAPTURED, 0 lỗi, chi phí API 0.** Audit: `rag35-capture-only-20261217/audit/kb35-capture-only-trace-audit.json`.

| Tín hiệu tất định (35 case) | Run 2026-12-13 | Capture lại 2026-12-17 |
|---|---|---|
| reference_doc_hit | 0.971 | 0.971 |
| all_reference_docs_hit | 0.943 | 0.943 |
| reference_number_recall TB | 0.830 | 0.843 |
| case có số không có trong context | 14 | 12 |
| câu trả lời từ chối/thiếu thông tin | 3 | 4 |
| CP / CR / F / RR | 0.824 / 0.798 / 0.808 / 0.818 | **NOT_RUN (judge BLOCKED)** |

Độ ổn định so với run cũ (cùng corpus đã đóng băng, cùng model digest, code RAG không đổi từ 2026-12-13 ngoài mô tả schema):
* Văn bản 3 chunk truy xuất: giống hệt cả thứ tự 3/35, cùng tập 4/35; phân bố số chunk trùng {0:1, 1:11, 2:19, 3:4}. Mức tài liệu không đổi (doc hit giống nhau từng case).
* Câu trả lời giống hệt từng ký tự: 5/35 (Ollama không cố định seed trong script này ⇒ không kỳ vọng giống hệt).
* Nguyên nhân thay đổi thứ hạng chunk **chưa xác định** (khả năng: trạng thái index Qdrant/BM25 thay đổi do tài liệu khác được nạp; không kiểm chứng được mà không đọc toàn bộ index). Hệ quả: điểm RAGAS cũ không còn mô tả chính xác context hiện tại; muốn số liệu F/CR mới phải chạy judge (trả phí).
* Thời gian trung vị: retrieval 1.25 s, generation 6.62 s / case.

Thay đổi trạng thái từ chối (abstain) giữa hai run: KB13, KB22, KB27 chuyển sang từ chối; KB12, KB16 thôi từ chối — nhất quán với việc context top-3 thay đổi.

## 5. Khuyến nghị (chưa áp dụng)
1. Lưu verdict từng statement của judge trong run có judge để quy được nguyên nhân F = 0.
2. Thử reranker (cần tải model) và lọc theo cây trồng/metadata trước khi fusion.
3. Sửa `DEFAULT_DATASET` và model trong `app/rag_benchmark` hoặc đánh dấu module là legacy.
