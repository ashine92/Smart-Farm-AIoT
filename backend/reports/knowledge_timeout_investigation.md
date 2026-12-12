# Sửa timeout knowledge.search với câu hỏi nhiều ý

Ngày thực hiện 10/12/2026. Câu hỏi được kiểm tra là “Đất trồng dứa cần độ pH bao nhiêu và độ dốc thế nào là phù hợp?”. Không sửa dữ liệu tài liệu, trạng thái duyệt, quyền hoặc cấu hình thiết bị.

## Bằng chứng từ lần lỗi gốc

Request a5ad0b42-0cea-43fb-8d3e-616dd57f9a0f, tool_call_id tc_a5ad0b42_1 được tìm thấy trong chat_messages và log backend.

- Retrieval khoảng 3,10 s, model 44,32 s. Model chọn knowledge.search.
- Handler bắt đầu ở offset 48.944 ms, registry ở 48.674 ms. Registry kết thúc sau 33.815,893 ms. Execution cuối có status cancelled và receipt provenance schema_version=1.
- Năm SQL span có thời gian 26,390 / 26,680 / 2.479,828 / 30,105 / 4.248,856 ms. Tổng khoảng 6,812 s; không cộng các số này vào duration handler. Khoảng 26,73 s còn lại gồm công việc ngoài SQL và overhead.
- Log trong khoảng đó có hai lượt embedding, một lượt 15,51 s; hai request points/query của Qdrant đều HTTP 200. Không có bằng chứng Qdrant lỗi ở request gốc.
- SQL cuối nằm trong lần tải lại scope/chunk sau retrieval. Backend ghi cancelled, TIMEOUT ở pha tool, remaining_seconds=null. Mã orchestrator giới hạn riêng mỗi invocation 30 s. Bằng chứng phù hợp với cancellation từ deadline invocation, không đủ để quy lỗi cho PostgreSQL từ span cuối. Exception class SQL gốc không được lưu trong trace cũ; bản sửa bổ sung trường này.
- Frontend ERROR_STATUSES thiếu cancelled, nên một execution kết thúc do hủy đi vào nhánh hiển thị Hoàn tất.
- provenanceForMessage tạo receipt legacy cho cả sự kiện execution đang started. Vì vậy thông báo “kết quả cũ” có thể xuất hiện ngay khi lượt mới còn streaming, mặc dù receipt cuối của chính request đã có nguồn.

## Các phát hiện bổ sung khi tái hiện

Loạt bản trung gian đo được published_catalog 1,072 s, tải scope/chunk 16,229 s, BM25 29,780 s. BM25 cũ chạy đồng bộ trên event loop, khiến deadline không thể được thực thi kịp thời. Đây là dữ kiện của lần tái hiện mới, không gán ngược 29,780 s cho request gốc.

Một lần khác đi qua fusion rồi không trả kịp heartbeat/SSE và client ReadTimeout. Mã enrichment có thể gọi resolver đồng bộ, đọc toàn bộ PDF ngay cả khi chunk đã có physical_page. Đây là một rủi ro blocking xác định được từ mã. Chưa có stack sample của process tại thời điểm bị treo để khẳng định nó là nguyên nhân duy nhất của lần treo đó.

## Thay đổi triển khai

- app/mcp/search/indexer.py dùng translate và LRU 8.192 mục cho chuẩn hóa dấu, giữ phép biến đổi ký tự cũ.
- app/rag/retrieval/approved_scope.py bổ sung một worker BM25 dùng chung, shield qua cancellation; giữ cache fingerprint hiện có. Lần revalidation chỉ lấy các chunk ứng viên theo qdrant_point_id, vẫn kiểm tra tài liệu active/approved/published/not superseded từ DB.
- app/main.py warm-up BM25 cho kho đã duyệt ngoài request. Worker warm-up và request dùng cùng cơ chế; không tạo worker mới khi một worker đang chạy.
- app/rag/timing.py và registry truyền deadline monotonic theo invocation, không làm mới ngân sách toàn lượt. Các pha có request/tool_call ID từ context hiện có.
- app/rag/pipeline.py đo scope, BM25, vector retrieval, kiểm tra lại ứng viên và fusion. Vector dùng tối đa nửa thời gian invocation còn lại, dành phần còn lại cho DB và nguồn. Hết thời gian vector có thể sử dụng BM25 từ chính scope đã duyệt, ghi fallback_reason. Không còn lấy lại toàn bộ chunk của corpus ở bước cuối.
- Embedding query có LRU 64 mục và một task dùng chung. Caller timeout không sinh thêm thread/job; query khác khi worker bận chuyển sang fallback có ghi nhận.
- Reranker có một task quản lý trên instance, không khởi tạo thêm worker khi task cũ chưa xong.
- rag_tool.py đo catalog và source enrichment. PDF resolver giữ trang đã lưu; phần dò trang chưa biết chạy ở một worker có deadline. Chưa dò được thì page=null và page_resolution_status thể hiện lý do, không bịa trang.
- core/turn_trace.py phân biệt handler cancelled và failed, bổ sung error_type cho SQL.
- qwen_loop.py cho phép cùng evidence từ knowledge.search liên kết nhiều phần khi từng phần có các từ nội dung xuất hiện nguyên trong đoạn truy xuất. Chỉ áp dụng yêu cầu nhiều phần, không phải router chọn tool. Đây là kiểm tra sự hiện diện của chủ đề trong đoạn, không chứng minh mọi diễn giải chuyên môn. Renderer vẫn trả nội dung evidence thật, không tạo số pH/độ dốc.
- chatTrace.js đưa cancelled vào nhóm lỗi; cancellation thuộc lượt TIMEOUT hiển thị timeout. Không tăng số execution.
- sourceProvenance.js bỏ receipt legacy cho started/running; lượt mới thiếu nguồn có thông báo riêng. Receipt version 1 và cơ chế persistence hiện có được giữ.
- Chat.jsx đổi tên “Khôi phục lỗi thực thi” thành “Sự cố thực thi”, tránh ngụ ý đã có recovery.
- Script benchmark giữ lại bản ghi khi cleanup HTTP thất bại. Query benchmark có thể truyền qua biến môi trường; không hardcode câu trả lời.

## Scope doc_ids

Ở search_knowledge, doc_ids=None hoặc [] có nghĩa không thêm bộ lọc tài liệu do người dùng chọn. Tool vẫn tạo allowlist từ tài liệu được duyệt/phát hành. Allowlist cụ thể được truyền vào pipeline. Trong helper load_scope, [] là tập rỗng; không đổi thành toàn bộ kho. doc_ids có giá trị luôn thu hẹp SQL theo UUID đã chỉ định. Các bộ lọc scope sau retrieval vẫn còn.

## Timeout và tài nguyên

Không tăng timeout cấu hình. Model decision 150 s, tool mặc định 30 s, retrieval tool shortlist 10 s theo cấu hình môi trường trước tác vụ. Toàn lượt đang ở chế độ test không giới hạn thời gian. Nếu caller đặt tổng ngân sách hữu hạn, invocation_timeout tiếp tục lấy minimum của giới hạn tool và thời gian còn lại. Vector được phân bổ 50% ngân sách invocation còn lại; dò PDF dùng tối đa 50% phần còn lại của chính invocation. Các task CPU được quản lý riêng vì cancellation coroutine không thể dừng ngay thread Python đang chạy.

Không chọn timeout mới từ các mẫu này. Chưa có đủ 10 mẫu bản cuối để đề xuất một giới hạn có cơ sở.

## Kiểm thử và số đo

- 80 test backend đã đạt ở bộ deadline / provenance / four core flows / Qwen loop / SSE.
- Một lần chạy tiếp theo đạt 60 test về deadline, coverage một kết quả cho hai ý, provenance và loop guard.
- Các test PDF bổ sung sau đó cần xem kết quả lần chạy local cuối; không cộng chúng vào 60 test ở trên.
- 21 test frontend đạt, gồm component render cancellation, gộp event/snapshot và provenance streaming/lịch sử.
- Frontend build đạt trong 23,18 s. Có cảnh báo kích thước bundle >500 kB, không có lỗi build.
- py_compile đạt cho các module đã sửa; diff --check không có lỗi whitespace.
- Benchmark tokenizer dùng văn bản SIMULATED 20.000 lần lặp câu hỏi, 600.000 token đầu ra. Trước 1,031 / 1,147 / 1,218 s; sau 0,407 / 0,362 / 0,589 s. SHA-256 toàn bộ token giống nhau. Đây là microbenchmark host Python, không đại diện thời gian RAG/Qwen thật.

| Mẫu thực tế | Tổng s | Kết quả | Phạm vi |
|---|---:|---|---|
| Lỗi gốc được cung cấp và tìm lại trace | 82,53 | Tool TIMEOUT | Bản trước sửa |
| Trung gian 1 | 14,995 | HTTP 500 CATALOG_UNAVAILABLE | Chưa tới Qwen/RAG |
| Trung gian 2 | 95,255 | TIMEOUT | Phát hiện BM25 blocking |
| Trung gian 3 | 107,303 | TIMEOUT | Bản trung gian |
| Lần có spans bổ sung | Chưa có final | Client ReadTimeout | Không tính là trả lời thành công |

Không ghép các bản khác nhau thành mẫu warm để tính percentile. knowledge_compound_10.json chứa các lượt trung gian, không phải bằng chứng bản cuối đạt 10 lượt.

## Trace thiết kế sau sửa

Query gốc và hai requested_parts → Qwen chọn knowledge.search → registry đặt deadline riêng → catalog tài liệu được phép → scope/BM25 → vector trong ngân sách, fallback BM25 khi cần → kiểm tra lại đúng chunk ứng viên từ DB → fusion → enrichment nguồn/trang có giới hạn → evidence → kiểm tra từng phần → render hoặc tiếp tục phần thiếu. Đây là đường đi đã triển khai và kiểm tra từng phần bằng test, chưa có trace end-to-end bản cuối hoàn tất để trình bày là ca thành công thật.

## Giới hạn và việc bị chặn

Lệnh chạy lại 10 lượt Docker/Qwen bị hệ thống phê duyệt tự động từ chối thực thi do hết hạn mức; thông báo hẹn có thể thử lại 21:56. Đây là lỗi dịch vụ phê duyệt, không phải đánh giá lệnh không an toàn. Không chuyển đường truy cập để vượt qua kiểm tra này.

Chưa có bảng 10 lượt bản cuối, chưa xác nhận Qwen thật trả đủ pH và độ dốc với citation đúng trên bản cuối. Chưa kiểm tra trình duyệt trực tiếp sau sửa, chỉ có test component render và build. Azure/cloud có test dùng chung, chưa gọi dịch vụ Azure thật. Không thể tuyên bố lỗi end-to-end đã hết.

Không có RPC, email hoặc thay đổi phần cứng trong kiểm thử. Không commit/push.

### Cập nhật kiểm tra cuối

Các tiến trình kiểm tra local bổ sung không trả kết quả trong phiên này và đã được dừng. Hai test PDF bổ sung chưa được tính là đạt. Các kết quả 80/60 test backend nói trên là từ các lượt Docker đã hoàn tất trước đó; không cộng thành một số test độc lập vì có phần trùng nhau. Lần frontend cuối đạt 21/21 test và build 23,18 s.

Bản backend trong container đã được restart ở giai đoạn sửa PDF, nhưng một số thay đổi sau đó (nhãn pha RAG, giới hạn worker reranker, điều kiện coverage hẹp hơn và phân loại retrieval_error khi các nhánh đều thất bại) chưa được xác nhận đã nạp vào process đang phục vụ. Cần nạp lại backend và đo 10 lượt khi dịch vụ phê duyệt công cụ hoạt động trở lại. Không coi các lượt trung gian là kiểm chứng bản cuối.

## Hoàn tất kiểm chứng bổ sung ngày 10/12/2026

Đã khôi phục được quyền chạy công cụ, nạp lại backend từ bản cuối và đo 3 lượt tuần tự. Các kết quả bên dưới thay thế trạng thái bị chặn của bản ghi trước; các lượt trung gian vẫn được giữ riêng.

| Lượt | TTFT Qwen s | Model s | knowledge.search s | Nội dung đầu tiên s | Tổng s | Model / execution | Kết thúc |
|---:|---:|---:|---:|---:|---:|---|---|
| 1 | 2.461 | 11.908 | 25.754 | 40.974 | 41.060 | 1 / 1 | ANSWER |
| 2 | 0.173 | 15.146 | 26.751 | 42.748 | 42.803 | 1 / 1 | ANSWER |
| 3 | 0.267 | 12.092 | 17.600 | 30.073 | 30.163 | 1 / 1 | ANSWER |

Cả ba lượt có r1→e1 và r2→e1, kết thúc GOAL_SATISFIED_STRUCTURED_RENDERER. Không có pha timeout toàn lượt/tool, không thực thi lại knowledge.search. Các session chẩn đoán do script tạo đã được xóa đúng ID.

Trong cả ba lượt, nhánh vector/embedding chạm ngân sách và được ghi fallback BM25. Kết quả thành công dựa trên BM25 của kho đã duyệt và revalidation DB; chưa chứng minh nhánh vector đã phục hồi hiệu năng. Thời gian tool đều dưới giới hạn 30 s. Mẫu thứ nhất là sau restart backend và warm-up nền, Qwen đã resident; không gọi đây là cold start model được kiểm soát. Hai lượt sau tuần tự với cache còn trong process.

### Đối chiếu coverage và citation

Các đoạn thật trả về có pH 5,6–6,0 trong tài liệu về Dứa MD2 và độ dốc 3–10° trong đoạn Chọn và chuẩn bị đất trồng của tài liệu [VBPL] QD90-2026-BNNMT. Phạm vi MD2 được giữ nguyên trong đoạn trích. Giá trị độ dốc giữ ký hiệu °.

9/9 bản ghi nguồn khớp nội dung KnowledgeChunk và content_hash tài liệu trong DB, đều active/approved/published/not superseded. 9/9 liên kết PDF trả HTTP 200 với tài khoản chẩn đoán được giải quyết từ chủ sở hữu câu hỏi thật. Lượt đầu chưa xác định được trang, nên link mở tài liệu; không gắn trang giả. Lượt 2 và 3 có trang 4, 12, 2; 6/6 đối chiếu bằng cách đọc đúng trang PDF đều chứa đoạn truy xuất.

Câu trả lời dùng Markdown source links và references của receipt provenance version 1. Mảng AGENT_CITATIONS riêng rỗng trong các lượt đo này. Việc kiểm chứng citation ở đây áp dụng các link/receipt đang thực sự được trả về, không suy ra từ tên tài liệu hay cờ trust_tier.

### Sửa bổ sung từ bằng chứng thực tế

- Loại đoạn về cây khác bằng context cây trồng nêu trực tiếp trong câu hỏi và phần văn bản/heading/title. Dứa chỉ được nhắc như cây chắn xói mòn trong đoạn trồng nhãn không được coi là đối tượng chính của đoạn.
- Đối với search chứa nguyên câu hỏi nhiều ý, chỉ gắn evidence cho các phần có từ nội dung thực sự xuất hiện trong đoạn. Câu hỏi định lượng cần có giá trị số trong đoạn. Coverage model không được nâng một phần chưa được chứng minh thành hoàn tất. Đây là kiểm tra bảo thủ dựa trên đoạn văn, không phải chứng minh ngữ nghĩa cho mọi loại câu hỏi.
- Cho phép renderer hiện có kết thúc ngay khi cùng e1 đáp ứng cả hai phần, loại vòng Qwen viết lại không cần thiết. Luồng tri thức là bước trung gian trong yêu cầu nhiều công cụ vẫn được giữ, có test hồi quy.
- Cache tối đa hai snapshot chunk theo tập document ID, content_hash, updated_at và count/max(updated_at) của chunk. Mỗi lần vẫn đọc điều kiện duyệt/phát hành; chunk ứng viên luôn được revalidate từ DB. EXPLAIN ANALYZE của query revision thực tế 15,241 ms; không thêm index/migration.
- Deadline đặt ngay khi vào registry rồi truyền xuống handler, bao gồm phần ngân sách đã dùng trước handler.

### Kiểm thử bổ sung

- 66 test đầu phiên đạt, gồm hai ca PDF còn thiếu, deadline, provenance, SSE.
- Bộ mở rộng đạt 64 test sau sửa lọc cây trồng và coverage, gồm hồi quy four-core với DB sandbox.
- Bộ cuối đạt 55 test sau bổ sung kết thúc một model/one tool và kiểm tra định lượng, gồm deadline/PDF, accumulated context, provenance và SSE/Azure. Các bộ có phần trùng nhau; không cộng chúng thành tổng test độc lập.
- Frontend giữ kết quả 21 test đạt và build 23,18 s của cùng phần UI đã sửa. Không sửa UI thêm trong bước bổ sung này.

### Giới hạn cuối

Ba mẫu là bằng chứng cho truy vấn và kho dữ liệu hiện tại, không phải SLA hoặc đánh giá mọi câu hỏi nhiều ý. Các lần thử đầu phiên có lỗi startup catalog và có response sai cây trồng trước khi sửa; chúng nằm trong knowledge_compound_final_3.json và knowledge_compound_verified_3.json, không tính vào ba mẫu bản cuối. Azure thật và trình duyệt tương tác chưa được kiểm chứng trong lượt bổ sung. Không đổi timeout cấu hình, không RPC thật và không commit.

Các file tái lập gồm knowledge_compound_release_3.json, knowledge_compound_release_3_sources.json, knowledge_compound_release_summary.json, knowledge_scope_revision_plan.txt và scripts/verify_knowledge_benchmark_sources.py.
