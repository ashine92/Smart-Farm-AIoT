# Sửa 7 test lỗi, collection và deploy

Ngày 13/12/2026, Asia/Ho_Chi_Minh. Không thay expected để làm xanh; không gọi judge, API agent hoặc RPC. Giữ baseline, gate v2 và cấu hình đánh giá hiện có.

## Nguyên nhân và thay đổi

| Lỗi ban đầu | Nguyên nhân xác minh | Sửa |
|---|---|---|
| Document chunk thiếu reference | Handler trả chunk nhưng không gọi document_reference với metadata/version của row đã đọc | `document_tool.py` ghi reference document và từng chunk, snippet, page, section, version; không dựng điểm retrieval |
| Source link đọc draft | Endpoint content/PDF không kiểm tra publication/visibility của người đọc | Giữ sửa `document_scope.document_visible` và áp dụng trong content/PDF/metadata/document.get. Visitor chỉ đọc approved+published/active, không superseded; admin/owner có quyền đọc quản lý; inactive luôn bị chặn |
| Report mất used sources/manifest | Handler ghi file riêng, bỏ đường persist có ownership và provenance | `filesystem_tool.py` dùng inherit_report_sources + persist_markdown với tool context. Lỗi persistence trả error; không báo tải file thành công. Nhánh context không xuất Markdown giả dưới đuôi PDF/Excel |
| expected_version TypeError | Content endpoint chưa có optional version guard | `knowledge.py` nhận expected_version; kiểm tra visibility trước, version đổi trả409 thay vì phục vụ sai nguồn |
| Daily cache contract | Điều kiện farm_id chặn cache resolver trước khi thử cache đã được cung cấp; fallback đi network | `weather_tool.py` gọi resolver cache khi không có tọa độ explicit. Resolver thật vẫn từ chối farm_id không hợp lệ; không tạo cache/địa chỉ giả. Cache theo scope vẫn do resolver kiểm tra |
| Hai synthesis schedule tests | Câu “Đạm, kali chia thế nào” bị nhận thành sensor_read vì tên nutrient + “thế nào”, khiến r2 bị loại khỏi knowledge_parts và validator báo SYNTHESIS_UNKNOWN_REQUIREMENT | `action_contract.py` nhận ý hỏi chia phân/đạm/kali là knowledge cue. Giữ grounding số liệu, protocol/cultivar/stage và targeted reread; không bỏ validator hoặc trộn tài liệu |
| Collection CatalogUnavailableError | Catalog thiếu public failure type và API đọc ghi DB/mở session mới, tải ORM chứa credential | `catalog.py`, mới `catalog_db.py`, `chat.py`: projection read-only, tái sử dụng request session, schema khi cần, query OAuth readiness dạng boolean không tải token, freshness không cache enabled. Timeout/lỗi trả503 CATALOG_UNAVAILABLE + Retry-After1; cancellation vẫn là cancellation. Không sync/write trong GET |

Regression mở rộng phát hiện thêm `NameError: Farm` trong notification broadcast. `notification_service.py` bổ sung import model Farm; không gửi notification thật. Giữ thêm sửa history channel của lượt audit trước (`read_context.py`/`qwen_loop.py`) và deploy cùng source đã kiểm chứng.

## Kiểm chứng

- Bộ chứa các lỗi ban đầu và collection: **59 passed**, `backend/reports/internal-tools-20261213/fix-seven-tests.xml`.
- Mở rộng lần đầu:187passed/1failed; phát hiện missing import Farm. Bằng chứng thất bại được giữ ở `fix-seven-expanded.xml`.
- Notification sau sửa:5passed tại `notification-followup.xml`.
- Bộ cuối cùng,9 suite liên quan: **188 passed,1 warning**, không lỗi collection tại `fix-seven-final.xml`. Đây là bộ bao gồm các test trên, không cộng trùng số lượng.
- Các suite được chạy với socket bị chặn; các hành vi external dùng fixture/mock transport, không tạo kết quả benchmark. Full evidence test ở `/tmp/internal-tools-regression-final`, tách kho runtime.
- Projection mới chạy SELECT trên PostgreSQL thực:127 rows, không tải credential; không thực thi business handler.

## Deploy

Kiểm tra SQLite read-only ngay trước restart: không có cycle SCHEDULED/RECOVERY_OFF/STARTING/EXECUTING. Restart backend để nạp source; không đổi model/budget hoặc phát lệnh bơm.

Health HTTP200. Startup attestation mới và source hash registry khớp. Hash các source deploy, thời gian kiểm tra và kết quả health tại `backend/reports/internal-tools-20261213/deploy-verification.json`.

396 file baseline ban đầu:0changed,0unreadable, đối soát SHA256 tại `baseline-integrity-post-deploy.json`. Không sửa score/capture/reference/frozen manifest cũ.

## Giới hạn

Không tuyên bố mọi test trong repository đã chạy. Chưa kiểm chứng UI hoặc RPC trên thiết bị thật sau deploy; chưa capture/chấm agent mới. Authenticated GET catalog sau restart chưa kiểm tra vì file token RAM không còn; GET catalog endpoint đã được regression ASGI với SQL thực SQLite, RBAC, timeout, cancellation và không ghi DB. Không sử dụng credential từ artifact cũ.

JSON/Excel audit trước đó là snapshot lịch sử với lỗi tại thời điểm xuất; dùng báo cáo và XML mới này để biết trạng thái khắc phục. Việc duyệt reference v2, capture/chấm toàn bộ65 ca vẫn là bước riêng; không sửa điểm cũ hoặc suy ra điểm agent tăng từ test offline.
