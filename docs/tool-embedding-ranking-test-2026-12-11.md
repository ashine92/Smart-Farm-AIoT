# Kiểm tra xếp hạng tool bằng embedding thật

## Cập nhật: đã bật và nạp lại theo yêu cầu tiếp theo

Đã đổi đúng `TOOL_SEARCH_EMBEDDING_ENABLED=false` thành `true` trong `.env`, restart `smartfarm-backend`, kiểm tra health `healthy` và cấu hình đọc được true. Trước restart, ledger chỉ có bốn chu kỳ COMPLETED, không có lịch bơm chờ.

Trong lúc warm-up, API trả BM25 với `semantic_fallback_reason=catalog_not_ready` đúng thiết kế. Sau khi log xác nhận warm-up catalog 28 tool hoàn tất, đã gọi endpoint có sẵn `POST /api/v1/mcp/tools/system.search_tools/execute` bằng user ADMIN đang tồn tại, không sửa quyền và không gọi model sinh câu trả lời hoặc tool nghiệp vụ.

Câu hỏi “Liệt kê các thiết bị đang OFFLINE trong trang trại hiện tại.” trả HTTP 200, `is_error=false`, **`retrieval_method=hybrid_rrf`**, `semantic_scores.database.get_devices=0.7509`, đứng đầu shortlist là `database.get_devices`, retrieval **718,61 ms**. Đây là worker API thực đang phục vụ, không phải tiến trình probe riêng. Evidence: `backend/reports/tool_embedding_running_api.json`.

Các phần dưới ghi lại phép thử và cấu hình trước khi bật.

## Cấu hình hiện tại

Backend đọc `tool_search_embedding_enabled=false`; `.env` đặt `TOOL_SEARCH_EMBEDDING_ENABLED=false` (dòng 155 tại lúc kiểm tra). `.env.example` ghi true nhưng không phải cấu hình đang áp dụng. Cache production có 28 tool, vector 1024 chiều; cache tồn tại không đồng nghĩa tính năng đang bật.

Baseline trong bài kiểm tra dùng cấu hình hiện tại cho `retrieval_method=bm25`. Không có semantic_fallback_reason vì embedding bị tắt, không phải một lần encoder bị timeout.

## Phép thử

Chạy `backend/scripts/verify_tool_embedding_live.py` trong tiến trình riêng, context của user hiện có và catalog được RBAC lọc (27 tool). Không thực thi tool nghiệp vụ, không gọi Azure/Qwen, không gửi RPC và không đổi cấu hình backend đang chạy.

Probe chỉ bật cờ embedding trong bộ nhớ của chính tiến trình kiểm tra và khôi phục nó trước khi thoát. Dùng weights BAAI/bge-m3 cục bộ trên CPU (`HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`), cache tạm riêng và cấm phương thức sinh mock vectors. Model thực nạp thành công, class `M3Embedder`; tạo 27 vector tool có 1024 chiều. Thời gian cold warm-up gồm nạp model và encode catalog: **276,593 giây**.

Giữ nguyên request timeout production **3 giây**, semantic min score **0,3**. Mỗi câu hỏi được thử lần đầu rồi thử lại với query cache. Cả bốn lần đầu đều hoàn tất trong deadline và có semantic scores, không chỉ gắn nhãn hybrid khi không có semantic contribution.

| Nội dung câu hỏi | Tool đứng đầu hybrid | Điểm semantic của tool đó | Câu hỏi mới | Query đã cache |
|---|---|---:|---:|---:|
| Diện tích, địa chỉ, GPS trang trại | farm.get | 0,72155 | 1463,37 ms | 3,60 ms |
| Thiết bị OFFLINE | database.get_devices | 0,750888 | 722,30 ms | 16,24 ms |
| Năm chỉ số cảm biến mới nhất | database.query_sensors | 0,623455 | 954,98 ms | 13,30 ms |
| Câu hỏi tiếng Anh về đào rãnh bón lót | knowledge.search | 0,474774 | 1067,84 ms | 5,50 ms |

Tất cả có `retrieval_method=hybrid_rrf`, `semantic_scores` không rỗng và `fallback_reason=null`. Điểm semantic là độ tương đồng vector, không phải xác suất chọn đúng hoặc điểm đánh giá câu trả lời.

## Kết luận và giới hạn

Hệ thống có khả năng xếp hạng bằng embedding thật. Việc chỉ thấy BM25 hiện tại phù hợp với cấu hình đang tắt tính năng. Thử nghiệm này chứng minh pipeline embedding/RRF hoạt động trên bốn query, không chứng minh model luôn chọn đúng hoặc mọi shortlist đều đúng. Shortlist vẫn có ứng viên nhiễu; capability validation và quyền khi thực thi vẫn cần giữ nguyên.

Không bật embedding trong `.env`, không restart/deploy. Để phiên Web dùng tính năng cần bật cấu hình thật và nạp lại backend; phải chờ catalog warm-up sẵn sàng. Bài kiểm tra không đọc bộ nhớ của worker API đang phục vụ Web nên không kết luận riêng về trạng thái index trong worker đó.

Evidence đầy đủ: `backend/reports/tool_embedding_live.json`.
