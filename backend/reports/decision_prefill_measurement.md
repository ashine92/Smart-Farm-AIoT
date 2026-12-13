# Độ trễ Qwen trong chat Smart Farm

Đo ngày 9–10/12/2026. Câu hỏi cố định là “Liệt kê các trang trại tôi được phép truy cập, tối đa 10 trang trại.” Mỗi lượt dùng phiên chẩn đoán mới, cùng cách xác thực ADMIN, catalog thật, PostgreSQL và HTTP/SSE. Script xóa riêng phiên do nó vừa tạo. Không có cuộc gọi điều khiển trong benchmark này.

## Đối chiếu bản ghi chậm

Request `7f5a4caf-a419-4d41-bec0-852a5788e7d7` có retrieval 245,382 ms, ước lượng 2.156 token ngữ cảnh, nhận nội dung đầu tiên sau 94,572 s và kết thúc model sau 150,021 s với TIMEOUT. Không có execution. Ollama chưa trả gói cuối chứa thống kê. Không thể phân bổ chính xác 94,572 s cho hàng đợi, nạp model, prefill hoặc lập lịch đọc stream từ bản ghi đó.

## Điều kiện đo

Ollama 0.33.3, Qwen2.5:1.5b Q4_K_M, digest `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`. Context chạy 4.096. Runner báo hai thread và 100% CPU; Docker thấy bốn CPU, 5,673 GiB RAM. Có swap (24.220 KiB đang dùng tại một lần lấy mẫu). Đây không phải số liệu swap riêng của Ollama. Một mẫu khi chạy có Ollama 283,74% CPU, backend 112,88%. Công cụ tìm kiếm đã có cache theo fingerprint và một job embedding dùng chung.

Retrieval 10 s, quyết định Qwen 150 s, tool 30 s, ngân sách thời gian toàn lượt đang tắt trong cấu hình test. Hai loạt đều stream quyết định và không đổi runtime options. Lượt đầu từng loạt được trình bày riêng. Model đã resident trước loạt đầu; loạt sau diễn ra sau khởi động dịch vụ và có warm-up nền. Đây không phải hai cold start có điều kiện giống nhau.

## Từng lượt, giây

| Lượt | TTFT trước | Model trước | Tổng trước | TTFT sau | Model sau | Tổng sau |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | Chưa nhận token | 150,015 | 155,547 | 107,511 | 107,577 | 139,410 |
| 2 | 62,790 | 127,966 | 132,056 | 1,944 | 13,472 | 17,467 |
| 3 | 7,436 | 29,480 | 36,433 | 0,653 | 12,227 | 15,814 |
| 4 | 1,970 | 17,980 | 20,681 | 21,054 | 24,040 | 24,379 |
| 5 | 0,886 | 17,346 | 19,803 | 0,126 | 4,421 | 4,780 |
| 6 | 0,454 | 14,637 | 15,766 | 0,294 | 4,778 | 5,108 |
| 7 | 0,742 | 25,814 | 40,713 | 0,112 | 4,693 | 4,974 |
| 8 | 22,028 | 60,053 | 86,788 | 0,139 | 3,006 | 3,370 |
| 9 | Lỗi trước model | — | 6,159 | 0,135 | 3,044 | 3,247 |
| 10 | 8,569 | 39,544 | 52,847 | 0,151 | 3,193 | 3,513 |
| 11 | 4,007 | 20,679 | 22,184 | 0,153 | 3,396 | 3,630 |

Trước sửa, 9/11 lượt kết thúc bằng ANSWER. Sau sửa, cả 11 lượt dùng một quyết định, một execution farm.list với limit 10 và hiển thị bốn ID khác nhau. JSON kèm theo chứa thời gian, số token và bộ đếm theo lượt, đã lọc bản ghi nghiệp vụ.

## Diễn giải

Trong các lượt 2–11, trung vị số token prompt thực từ Ollama giảm từ 1.159 xuống 1.027 và số token sinh từ 30 xuống 24. Trung vị prefill giảm từ 1,664 s xuống 0,112 s; sinh nội dung từ 22,024 s xuống 3,769 s. Retrieval trung vị cũng thay đổi từ 691 xuống 72 ms và execution từ 483 xuống 81 ms dù mã handler không thay đổi. Hai loạt khác thời điểm và tải máy. Chưa thể quy toàn bộ chênh lệch cho việc rút gọn JSON hay cache prefix.

Lượt đầu sau sửa có 13,232 s load, 66,823 s prompt evaluation, 18,537 s generation, 103,199 s tổng phía Ollama. Backend nhận nội dung sau 107,511 s. Các đồng hồ này đo tại các ranh giới khác nhau. TTFT phía client có thể bao gồm cả chờ kết nối, hàng đợi và chờ backend đọc dữ liệu. Giữa lần nhận nội dung đầu và hoàn tất stream chỉ có 66 ms trong lượt này. Chưa xác minh phần nào do đọc theo cụm hay do backend bận.

## Tái lập

Bộ kiểm thử sau sửa đạt 166 test, gồm tích lũy evidence, chống lặp, approval, lưu hội thoại và các trường hợp provider Azure. Azure thật chưa được gọi. Không sửa frontend nên chưa chạy build frontend trong tác vụ này.

Qwen thật với handler mô phỏng hoàn thành hai bước trong 114,093 s và ba bước trong 144,907 s. Ca dịch vụ lỗi dừng TOOL_ERROR sau 118,871 s. Đây là dữ liệu mô phỏng, và retrieval trong các process kiểm chứng này fallback BM25 do catalog embedding chưa warm. Ca điều khiển mất 108,451 s, model ban đầu chọn history, backend từ chối CAPABILITY_MISMATCH rồi model chọn device.control, selection dẫn đến approval. Có hai quyết định, không execution điều khiển, không RPC.

Các ca bổ sung còn chưa đạt tiêu chí hiệu năng/chất lượng. Knowledge gọi weather thừa rồi mới knowledge, mất 323,067 s. Ca tưới sau sửa fixture farm gọi weather thừa rồi irrigation, kết thúc ANSWER sau 178,684 s; harness đánh dấu không đạt vì yêu cầu một công cụ đủ. Lần thử trước đó bị INVALID_TARGET vì DB mô phỏng không trả farm tại lớp policy. Đã sửa fixture để kiểm tra quan hệ farm tại policy, không thay validation sản xuất.

Các phép thử đại diện đã có lúc chồng nhau, khiến thời gian chờ tăng. Chúng chỉ chứng minh hành vi và giới hạn đang tồn tại. Chưa dùng các thời lượng đó làm phép so sánh hiệu năng trước/sau. Context contract bổ sung matching_candidates từ operation_kind của registry, vẫn cho phép các công cụ tiền đề. Chưa chứng minh thay đổi này đủ khắc phục chọn tool thừa.

Đã bổ sung dừng sớm khi model tiếp tục đề xuất một lời gọi thất bại đã bị từ chối lặp mà không có observation mới. Backend giữ một cơ hội tái quyết định, không thực thi lại handler. Test xác minh một handler lỗi chạy đúng một lần và dừng TOOL_ERROR sau ba quyết định.

Chạy tuần tự trên backend đang phục vụ phiên bản cần đo. Ghi ra tên file mới để bảo toàn các mẫu trước.

```powershell
docker compose exec -T backend python -m scripts.benchmark_qwen_chat_latency --count 11 --output qwen_latency_repeat.json
```

Đối chiếu `decision_prefill_before.json` và `decision_prefill_after.json`. Trường `provider_metrics` lấy thời lượng theo ns trực tiếp từ Ollama. `ttft_ms` lấy ở backend theo đồng hồ monotonic, tại lần nhận nội dung model đầu tiên; `first_sse_s` là lần client đọc sự kiện SSE đầu. Mốc HTTP gửi xong, nhận headers, chuẩn bị request và parse quyết định bổ sung không đọc body, headers hay thông tin xác thực. Đo HTTP chi tiết được bổ sung sau loạt 11 lượt.

## Kiểm tra lại tuần tự trên bản cuối

| Lượt | TTFT (s) | Model (s) | Tổng (s) | Kết quả |
|---:|---:|---:|---:|---|
| 1 | 78.737 | 90.486 | 98.144 | ANSWER |
| 2 | 0.588 | 13.251 | 14.271 | ANSWER |
| 3 | 0.453 | 9.524 | 10.213 | ANSWER |
| 4 | 0.432 | 20.703 | 21.645 | ANSWER |
| 5 | 1.263 | 24.032 | 25.057 | ANSWER |
| 6 | 2.205 | 15.048 | 16.232 | ANSWER |
| 7 | 1.409 | 11.721 | 12.448 | ANSWER |
| 8 | 0.271 | 23.654 | 25.355 | ANSWER |
| 9 | 3.449 | 24.719 | 27.763 | ANSWER |
| 10 | 4.341 | 27.960 | 29.529 | ANSWER |
| 11 | 1.203 | 13.558 | 14.598 | ANSWER |

Cả 11 lượt có đúng một execution farm.list, limit 10, bốn ID khác nhau. Loạt này chạy sau restart backend và có tải nền. Lượt đầu có 65,819 s prefill, 11,367 s generation, load 0,065 s. Gửi HTTP xong tại 12,946 ms, nhận headers tại 78.731,513 ms. Đây là bằng chứng ca chậm có chi phí prefill lớn dù model đã resident.

Lấy mẫu cuối có backend 293,75% CPU, Ollama 236,43% CPU trên VM bốn CPU. Chưa cô lập được chi phí từng tác vụ nền. Số đo này hỗ trợ khả năng tranh CPU, chưa chứng minh riêng BGE là nguyên nhân.

Các thay đổi chính nằm trong qwen_loop.py (JSON gọn, dùng lại schema, đo các pha, dừng lời gọi lỗi lặp), ollama_timing.py và farm_agent.py (client có HTTP timing), benchmark_qwen_chat_latency.py (lọc dữ liệu nhạy cảm, thống kê tổng quyết định), các harness simulator và test liên quan. Firmware không thay đổi. Chưa commit/push.
