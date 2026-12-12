# Sửa nguồn Web, catalog và timeout KB — 11/12/2026

## Đối chiếu nguyên nhân

Trace thật trước sửa: `backend/reports/synthesis-flow-live/internal-validation.json` ghi `published_catalog` 119,56 ms, tải scope/chunks 892,54 ms, rồi hết 28,81 giây tại `bm25`. Đây không phải timeout Qdrant/FAO-56. Profile đọc toàn bộ 10 tài liệu, 5.118 chunk, 3.299.552 ký tự trong `backend/reports/source-services/diagnostic-before.json`: BM25 chạy riêng mất 4,14 giây. Cũ dùng default executor chung với embedding, PDF và HTTP; span BM25 gộp cả thời gian chờ worker, không phân biệt được queue với CPU.

Web cố định `region=vn-vi` dù nguồn kỹ thuật có thể bằng ngôn ngữ khác. Thử cùng câu hỏi, giữ site restrictions nhưng dùng `wt-wt`, DDGS trả nguồn chính phủ. DDGS 9.16.0 thực tế dùng nhiều provider, không chỉ DuckDuckGo; provenance cũ ghi DuckDuckGo không chính xác. Exception `DDGSException('No results found.')` trước đây bị biến thành lỗi dịch vụ chung.

Publisher verifier đọc toàn bộ HTML rồi bỏ trang nếu vượt 100 KB, kể cả đã có `og:site_name` ở head. Mỗi nguồn tạo một AsyncClient/TLS transport đồng bộ trên event loop. Lỗi catalog cũ chỉ có `CatalogUnavailableError`, thiếu nguyên nhân/giai đoạn cụ thể; chưa đủ dữ liệu để kết luận chỉ một nguyên nhân DB. Catalog còn tải schema DB của cả tool đã có schema runtime. Giữ deadline availability 1,5 giây và fail closed.

Sau sửa worker BM25, phép đo chịu tải ghi BM25 3,33 giây, queue 0,84 ms nhưng cold embedding vẫn tạo công việc vượt thời gian chờ; source enrichment sau đó hết deadline. Artifact: `backend/reports/source-services/stressed-before-cold-guard.json`. Hai tiến trình kiểm tra lạnh chạy đồng thời gây áp lực tài nguyên và Docker API trả 500. Đã dừng đúng hai worker kiểm thử bằng SIGTERM sau khi xác minh PID/tên lệnh qua WSL; Docker hồi phục. Không restart Docker, backend hoặc container khác.

## Thay đổi mã

- `backend/app/mcp/tools/web_search.py`: tìm toàn cầu `wt-wt`, giữ nguyên site/domain/publisher và policy chặn truy vấn nguy hiểm. Một HTTP client dùng chung cho xác minh publisher; tạo TLS transport ngoài event loop qua helper hiện có. Parse metadata tăng dần, dừng khi đủ issuer hoặc đạt 100 KB, không đọc thêm body lớn. Thiếu publisher/domain phù hợp vẫn bị loại. Không tạo HTTP client nếu không có host tin cậy. Không trả success khi bộ nguồn đã xác minh rỗng.
- Web phân biệt empty response với timeout/lỗi provider. Empty search chỉ nói lượt tìm chưa có nguồn, không khẳng định thông tin không tồn tại. Provenance ghi DDGS multi-provider. Một provider job đang chạy được giữ qua cancellation; cùng query dùng chung job, query khác báo busy, không tạo thêm job khi lượt trước chưa kết thúc.
- `backend/app/rag/retrieval/approved_scope.py`: một executor riêng, tối đa một worker BM25; cùng query/snapshot chia sẻ job đang chạy qua cancellation. Trace `bm25_worker` tách `queue_ms` và thời gian thực thi. Giữ cache bounded, crop filter và cơ chế approved scope trước/sau retrieval.
- `backend/app/rag/pipeline.py`: nếu embedding chưa khởi tạo, dùng evidence BM25 thật đã có, kiểm tra lại candidate scope/generation trước khi phát hành, ghi `fallback_reason=EMBEDDING_NOT_READY`, `initialization_owner=startup_warmup`. Không khởi tạo model embedding lạnh trong request rồi bỏ mặc tác vụ sau timeout. Warm-up hiện có vẫn phụ trách nạp model; khi sẵn sàng, đường vector/hybrid hiện có vẫn hoạt động.
- `backend/app/mcp/core/catalog.py`: không tải schema DB của các tool đã đăng ký runtime; vẫn đọc enabled/OAuth/server mới mỗi lần và giữ schema của tool DB-only/external. Không dùng cache quyền hoặc fallback permissive. Trace availability ghi phase, loại lỗi và thời gian, không ghi credential/SQL parameters.

Không tăng timeout tool/model/tổng lượt, không reset ledger Azure/RAGAS, không đổi model/provider, farm/device scope, approval/interlock hoặc provenance. Không đổi selection thành approval. Không gọi thiết bị, commit/push/deploy.

## Xác minh nguồn thật

Script `backend/scripts/verify_source_services.py` gọi registry thực với tài khoản của lịch sử lỗi, quyền hiện có và các document IDs từ nguồn gốc. Không gọi model hoặc thiết bị. `backend/reports/source-services/after.json`:

| Phần | Kết quả |
|---|---|
| Catalog, ba lần | 38,23 / 12,89 / 81,87 ms; 105 tool usable; không lỗi availability |
| KB | success, 3 tài liệu hợp lệ, 14.293,66 ms trong deadline 30 giây |
| BM25 | 1.837,77 ms xử lý, queue 0,45 ms |
| Vector khi cold | không nạp model; ghi fallback thật, 0,024 ms |
| Revalidate candidate | 122,65 ms; vẫn kiểm tra DB hiện tại |
| Source enrichment | 11.616,93 ms; hoàn tất, không bỏ provenance để tăng tốc |
| Web cùng registry | 10.864,38 ms, `no_results`, 0 nguồn đã xác minh; không coi là thành công dữ liệu |

Kiểm tra Web trực tiếp trên máy, cùng adapter/query gốc và `official_only=true`, trả success trong 12,91 giây với 3 nguồn chính phủ có publisher claim lấy từ trang: `backend/reports/source-services/web-after.json`. Đây là search snippets có nguồn, không phải full-text verification hoặc chứng minh đã trả lời đúng ngưỡng nhiệt độ. Provider miễn phí vẫn có thể trả no_results ở lượt khác; không mở rộng sang nguồn không đạt policy chỉ để có kết quả.

## Kiểm thử và giới hạn

Các test mới kiểm tra global region, issuer ở head của trang lớn, giới hạn đọc, không nâng nguồn thương mại thành chính thức, empty-vs-provider-error, default executor bị chiếm, cancellation/single-flight của KB và Web, schema runtime/external và thu hồi enabled mới. Test cold embedding yêu cầu BM25 có revalidation và cấm gọi vector/model initialization.

Bộ hồi quy cuối: **292 passed**, 43 warnings, 29,84 giây; artifact `backend/reports/source_services_regression.xml`. Gồm shared Azure/Qwen, source recovery, duplicate/repeated failure, deadlines/cancel/finalization, scope, approval/resume/replay và P0. Cảnh báo còn lại là coroutine DB cancellation trong môi trường pytest. Test không gọi model/mạng thật; `EVALUATION_BUDGET_ENABLED=false` chỉ đặt trên tiến trình pytest, ledger runtime giữ nguyên. Kiểm tra Python trên host đã dừng vì event-loop socketpair bị chặn trong sandbox; dùng kết quả Docker đã hồi phục, không coi lần host đó là test đạt.

Lượt Qwen Web đầu tiên bị gián đoạn do tải cold embedding, nên không dùng làm bằng chứng thành công. Sau khi dịch vụ hồi phục và đọc nguồn thật đã được kiểm tra, lệnh chạy lại Qwen thật qua Web bị công cụ quyền thực thi từ chối với thông báo `rejected by user`; không thử đường khác để vượt việc từ chối. Vì vậy chưa xác minh toàn lượt Qwen thành công trên bản sửa cuối. Trace của test harness giờ được lưu trước các assertion/screenshot để không mất bằng chứng khi UI test thất bại.

Không sửa giao diện sản phẩm trong lượt này; chỉ chỉnh harness Web và backend. Các thay đổi sẵn có trong workspace được giữ nguyên. Không tìm thấy `AGENTS.md` khi kiểm tra workspace/các thư mục cha.
