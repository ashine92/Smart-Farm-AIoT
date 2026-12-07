# Qwen tool selection

## Luồng hiện tại và timeout đo thực tế — 2026-12-07

Chat Ollama hiện dùng `QwenTurn` trong `app/agents/qwen_loop.py`: retrieval →
quyết định JSON → backend validation/policy → tool → evidence → quyết định tiếp.
Các mục v1–v4 bên dưới là lịch sử triển khai, không phải cấu hình hiện hành.

Đã đo đúng câu hỏi: **“Liệt kê các trang trại tôi được phép truy cập, tối đa
10 trang trại.”** qua HTTP/SSE thật, PostgreSQL thật, catalog thật và Qwen2.5:1.5b
chạy CPU. Tài khoản được lấy từ chủ sở hữu câu hỏi trùng khớp gần nhất; không
thay scope/RBAC bằng fixture. Không xác nhận thao tác điều khiển. Chỉ các phiên
chat do benchmark tạo được dọn sau từng lượt.

Trần chẩn đoán ban đầu là 300 giây/quyết định và 900 giây/lượt, để tránh cắt mất
phần đuôi thời gian cần đo. Kết quả 10 lượt:

| Lượt | TTFT Qwen bước 1 / bước 2 (giây) | Tổng HTTP (giây) | Kết quả |
|---|---:|---:|---|
| 1 | 105.00 / 107.11 | 232.40 | Đúng |
| 2 | 0.46 / 2.17 | 44.43 | Đúng |
| 3 | 0.53 / 0.42 | 29.91 | Đúng |
| 4 | 0.53 / 0.47 | 23.00 | Đúng |
| 5 | 0.35 / 0.44 | 26.73 | Đúng |
| 6 | 0.70 / 0.60 | 27.97 | Đúng |
| 7 | 0.77 / 0.33 | 17.32 | Đúng |
| 8 | 2.00 / 0.16 | 16.22 | Đúng |
| 9 | 0.15 / 0.55 | 16.15 | Đúng |
| 10 | Chưa gọi model | 15.91 | Timeout trước model |

TTFT đo bằng đồng hồ monotonic đến **content token đầu tiên thực nhận từ model**,
không lấy sự kiện SSE progress làm token đầu. JSON quyết định chưa hoàn chỉnh
không được gửi ra frontend. Trace ghi riêng `phase=model` với `ttft_ms`,
`latency_ms`, trạng thái hoàn tất và số đo native Ollama. Client benchmark chạy
trong cùng container nên có thể đối chiếu thời điểm token đầu với HTTP start qua
cùng `CLOCK_MONOTONIC`; thời gian người dùng thấy câu trả lời được đo riêng.

Ở lượt 1, model đã resident trước phép đo. Nạp model chỉ khoảng 0.15/0.21 giây,
nhưng prompt evaluation mất 100.15/97.72 giây. Do đó timeout 45 giây có thể hết
trước token đầu, kể cả model chỉ có 1.5B tham số. Không coi lượt này là phép đo
forced cold-load trọng số model.

Cấu hình đã áp dụng trong `.env`, `.env.example` và mặc định `Settings`:

```dotenv
QWEN_TOOL_SELECTION_TIMEOUT=150
QWEN_TURN_TIMEOUT=300
QWEN_RETRIEVAL_TIMEOUT=10
QWEN_DECISION_STREAMING=true
TOOL_SEARCH_EMBEDDING_TIMEOUT=3
```

150 giây được lấy từ quyết định lâu nhất 115.236 giây × 1.25 rồi làm tròn lên
bội 10; 300 giây lấy từ tổng thành công lâu nhất 232.398 giây × 1.25 rồi làm tròn
lên bội 30. Retrieval/catalog có giới hạn riêng 10 giây vì lượt 10 không có lời
gọi model, nên tăng timeout Qwen đơn thuần không sửa được lỗi đó. Trace mới ghi
`phase=timeout`, `stage=catalog|retrieval|decision|tool|turn` để phân biệt lần sau.
Timeout embedding vẫn 3 giây, không tạo lại hàng loạt embedding job sau timeout.
Trong đợt đo này, trace ghi BM25 fallback vì catalog embedding chưa sẵn sàng;
không coi số liệu này là benchmark hybrid đã warm-up đầy đủ.

Đã restart backend và xác nhận thêm **3/3 lượt đúng**, lần lượt **48.23, 24.18,
51.25 giây**, với cấu hình mới. Cả 12 lượt thành công đều gọi `farm.list` với
`limit=10`, không lặp ID và trả 4 trang trại thực tế thuộc phạm vi tài khoản.
Ngân sách 300 giây là ngân sách điều phối; HTTP/context/ghi lịch sử còn có chi
phí riêng. Mẫu 13 lượt không phải bảo đảm SLA hoặc giới hạn tuyệt đối dưới mọi
tải máy.

Artifact: [10 lượt đầu](../backend/reports/qwen_latency_10_runs.json),
[3 lượt xác nhận](../backend/reports/qwen_latency_validation_3_runs.json),
[thống kê và cấu hình đề xuất](../backend/reports/qwen_latency_recommendation.json).

Chạy lại trong container backend đang hoạt động:

```bash
docker exec smartfarm-backend python -m scripts.benchmark_qwen_chat_latency --count 10
docker exec smartfarm-backend python -m scripts.benchmark_qwen_chat_latency --count 3 --output qwen_latency_validation_3_runs.json
docker exec smartfarm-backend python -m scripts.benchmark_qwen_chat_latency --summarize
```

## v4: backend hybrid discovery (default)

`QWEN_TOOL_SEARCH_MODE=pre_routed` discovers tools in the backend before one
Ollama selection call. It combines BM25 (including bilingual purpose/examples)
with multilingual BGE-M3 dense cosine rankings using reciprocal rank fusion
(`k=60`, equal weights). The shortlist is capped at three schemas and excludes
`system.search_tools`. The model still decides which tool to use and supplies
arguments; registry validation, permissions and action confirmation still apply.

Tool vectors are computed during the existing background embedding warm-up and
cached at `TOOL_SEARCH_EMBEDDING_CACHE=storage/mcp/tool_embeddings.json`. The cache
is invalidated when the embedding model or searchable tool metadata changes.
Query vectors have a bounded 128-entry process cache. Candidate ranking filters
permissions before returning any schemas or diagnostic scores.

`TOOL_SEARCH_EMBEDDING_TIMEOUT=3` bounds request-side semantic waiting; cold/busy
or failed embeddings fall back to BM25. Only one embedding job is allowed at a
time, including after a waiting request times out. This reuses the RAG embedding
model; it does not load another model or require Qdrant for tool discovery.
`TOOL_SEARCH_SEMANTIC_MIN_SCORE=0.3` excludes weak cosine matches; tune with a
representative evaluation set. Scores are ranking signals, not probabilities.

The existing `model_initiated` mode remains available for comparison and its
`system.search_tools` handler uses the same hybrid retrieval. Each Ollama
selection call has a 30-second timeout with a warning on expiration.
Backend mode omits verbose descriptions inside argument schemas in the model
prompt, retains required fields/types/enums, and caps generation at 128 tokens.
Ollama structured output constrains decisions to the supplied tool names and
the four supported actions. Registry schemas remain unchanged for execution.

Validation:

```bash
python -m pytest tests/unit/test_hybrid_tool_search.py tests/unit/test_qwen_tool_selection.py tests/unit/test_agronomic_tool_routing.py -q
```

Live six-query smoke check: `python -m scripts.benchmark_tool_search --select`.
The latter reports BM25/hybrid hits@3 and retrieval/selection latency, and never
executes the selected business tool. A smoke check is not a full accuracy benchmark.
`--selection-only` isolates Ollama selection using BM25 so the diagnostic process
does not load a second BGE-M3 model alongside a running API. Use separate retrieval
and selection measurements on memory-constrained machines.

Observed on the development machine: six bilingual retrieval cases placed the
expected tool in the top three for both BM25 with bilingual examples and hybrid
search. Warm hybrid searches took about 1.2–2.1 seconds. An isolated structured
Ollama selection chose `knowledge.search` for the previously failing planting
question in 8.2 seconds (388 prompt tokens, 41 output tokens). Running the full
diagnostic beside the API loads a second embedding model and caused timeouts;
these measurements therefore do not establish end-to-end answer latency or an
accuracy advantage over BM25.

## v3: domain and failure outcomes

Distinguish `out_of_domain` from `clarify` and technical selection failure.
Standalone general subject definitions (for example "vật lý là gì" / "what is
physics") are rejected without discovery. This narrow match must not reject
applied agricultural questions such as soil physics or heat transfer in a greenhouse.
Other unmatched questions are still classified by Qwen. Both discovery and selection
accept `{"action":"out_of_domain"}` before considering tools. Clarification asks
about the agricultural request generally, without assuming a sensor or device.
Model failure uses `reason=selection_failed` and a retry message instead of blaming
the user's wording. No tools/citations are produced for an out-of-domain answer.

## v2: bounded discovery

Default `QWEN_TOOL_SEARCH_MODE=model_initiated`: Qwen initially sees only
`system.search_tools`. Backend executes at most one discovery call (top 1–3),
then starts a fresh selection context containing only discovered, authorized
tool schemas. The second pass cannot call discovery again. Known deterministic
routes still skip discovery. `pre_routed` retains the previous BM25 path.

`QWEN_TOOL_SELECTION_NUM_CTX` defaults to 4096, capped by `OLLAMA_NUM_CTX`.
Every selection pass reserves 256 output tokens and 256 framing/safety tokens.
The UTF-8 byte length of system and user text must fit the remaining budget;
this is a conservative bound for Qwen's byte-level BPE, not an exact token count.
Drop whole tool entries that do not fit; reject oversized user queries without
calling the model. Do not truncate JSON schema or accumulate discovery results
in chat history. Failure, no authorized candidates, cancellation or malformed
discovery output yields clarification. This budget covers tool selection only;
RAG evidence and chat history retain their separate budgeting paths.

Validation must cover both selection passes, permissions, invalid responses,
oversized tool schemas/user input, and prevention of repeated discovery.

## v1

For Ollama queries that do not match deterministic rules, ask Qwen to select
from the authorized BM25 tool shortlist. Only explicit small talk bypasses selection.
Keep deterministic tool mappings for recognized intents.

Output must be a single JSON object:

- Tool: `{"action":"call_tool","tool_name":"knowledge.search","arguments":{"query":"original question"}}`
- Conversation or out-of-domain: `{"action":"direct_answer"}`
- Insufficient information: `{"action":"clarify"}`

Success criteria: factual agricultural questions use retrieved evidence, real sensor
requests use telemetry tools, conversation needs no tool, and selections outside the
authorized shortlist never execute. Support Vietnamese and English without requiring
the input to match router regexes. Always retain authorized `knowledge.search` as a
candidate for unmatched questions. Model failures produce clarification, not factual
answers without evidence. Existing permissions and action confirmations still apply.

Model settings: configured Ollama model (default `qwen2.5:1.5b`), temperature 0,
2048-token selection context, 256 output tokens, 30-second selection timeout per model call.
Unit tests mock model output; real-model tool accuracy requires an Ollama integration run.
