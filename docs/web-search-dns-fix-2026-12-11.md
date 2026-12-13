# Sửa DNS wt.wikipedia.org — 11/12/2026

## Nguyên nhân

DDGS được pin ở 9.16.0 (`backend/requirements.txt`). Chế độ `auto` thêm Wikipedia vào dispatcher. `Wikipedia.build_payload` tách `region` bằng dấu `-`, dùng phần thứ hai làm mã ngôn ngữ để tạo hostname. `wt-wt` vì vậy thành `wt.wikipedia.org`, không phải lỗi DNS của hostname Wikipedia hợp lệ. Việc đổi region sang toàn cầu ở lượt sửa trước chưa xét sự khác biệt giữa các backend; không sửa bằng tăng timeout, đổi DNS hoặc bỏ TLS verification.

## Thay đổi

`backend/app/mcp/tools/web_search.py`: truyền backend pool rõ ràng `duckduckgo,mojeek,yahoo`, đã đối chiếu payload builders của phiên bản đang cài. Không dùng `auto` để tránh encyclopedia engine hiểu sai region toàn cầu. Giữ nguyên query, phạm vi toàn cầu, permission, site/domain/publisher verification, guard truy vấn nguy hiểm, deadline và cơ chế một provider job qua cancellation. Provenance ghi đây là pool được cấu hình, không nhận là đã xác định backend gốc của từng kết quả.

Không ép Qwen chọn tool, không sửa mapping query→tool, farm/device scope, approval/interlock hoặc ledger. Không restart/deploy backend, commit/push hoặc gọi thiết bị.

## Kiểm thử

`backend/tests/unit/test_source_services_recovery.py`: kiểm tra engine resolution thật của DDGS không chọn Wikipedia; các payload builder không dựng hostname lỗi. Test dispatcher thật với HTTP search methods giả lập: một provider lỗi DNS, provider khác trả nguồn, kết quả hợp lệ vẫn được giữ; không gọi lại provider lỗi hoặc chạy Wikipedia.

84 test đạt, 14 cảnh báo DB coroutine cancellation trong pytest: `backend/reports/web_dns_fix_tests.xml`. Bao gồm Web provenance/policy, cancellation/single-flight, source recovery, duplicate guard và shared Qwen/Azure. Python compile và diff whitespace check đạt. Không đổi UI sản phẩm nên không chạy lại frontend build.

## Web thật

Gọi adapter mới trong tiến trình kiểm chứng độc lập, không restart backend đang chạy, với đúng câu hỏi “Nắng nóng bao nhiêu độ thì cây dứa bị chững lại, cháy lá cháy quả?” và `official_only=true`: **success, 3,37 giây, 3 nguồn chính phủ có publisher claim được lấy từ trang**, không có `wt.wikipedia.org`. Artifact: `backend/reports/source-services/web-dns-fix-live.json`.

Đây là kiểm tra tìm kiếm và provenance thực, không phải chứng minh snippets đã trả lời đầy đủ ngưỡng nhiệt độ hoặc toàn lượt tổng hợp Qwen đã thành công. Không chạy model hoặc API trả phí. Các lỗi DNS thật của hostname hợp lệ vẫn là lỗi dịch vụ; không chuyển chúng thành dữ liệu nghiệp vụ hoặc khẳng định không có thông tin.
