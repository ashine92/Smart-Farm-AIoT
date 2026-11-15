# Chương 4. Thực Nghiệm và Đánh Giá Hệ Thống (Chiến Dịch Kiểm Toán Mới — 15/11/2026)

Bộ tài liệu này trình bày toàn bộ phương pháp luận, kết quả thực nghiệm định lượng mới nhất (thực hiện từ ngày **15/11/2026** trên phiên bản mã nguồn `dd9b737f663328eeddcfe5cc4ebc9e7bb38fb6ef`), phân tích khoa học và báo cáo kiểm toán độc lập cho đề tài **Hệ thống Nông nghiệp Thông minh AIoT ứng dụng cho Canh tác Dứa MD2**.

---

## Cấu Trúc Tài Liệu Chương 4

| Tệp Tài Liệu | Mục Tương Ứng Trong Đồ Án | Nội Dung Trọng Tâm |
| :--- | :--- | :--- |
| [4.1-methodology.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.1-methodology.md) | **4.1. Mô hình và phương pháp thực nghiệm** | Mục tiêu thực nghiệm (4.1.1), môi trường phần cứng/phần mềm thực tế (4.1.2), kịch bản phân loại `AUTO_TEST` / `HYBRID` / `HUMAN_REQUIRED` / `BLOCKED` và tiêu chí đánh giá (4.1.3). |
| [4.2-iot-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.2-iot-evaluation.md) | **4.2. Hệ thống thu thập và giám sát IoT** | Độ chính xác cảm biến (4.2.1), độ ổn định và độ trễ truyền dữ liệu ThingsBoard Cloud (4.2.2), kiểm toán lưu trữ đa trạm, Forward-Fill LOCF và phân tích thời gian chạy bơm tích phân (4.2.3). |
| [4.3-rag-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.3-rag-evaluation.md) | **4.3. Knowledge Base và RAG** | Khả năng truy xuất Hybrid Dense + Sparse `BAAI/bge-m3` trên Qdrant (4.3.1), độ chính xác câu trả lời & Document Intelligence bảng/hình (4.3.2), phân rã thời gian phản hồi (4.3.3). |
| [4.4-agent-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.4-agent-evaluation.md) | **4.4. AI Agent** | Định tuyến `IntentRouter` & truy vấn dữ liệu (4.4.1), mô hình khuyến nghị tưới tiêu khoa học `pyfao56` (4.4.2), điều phối công cụ MCP (4.4.3), điều khiển IoT (4.4.4) và khóa an toàn liên động Zero-Trust (4.4.5). |
| [4.5-integration-evaluation.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.5-integration-evaluation.md) | **4.5. Chatbot và hệ thống tích hợp** | Tương tác hội thoại đa luồng SSE (4.5.1), độ trễ REST API & TTFT/Total Latency (4.5.2), kiểm thử quy trình hoạt động đầu cuối và phòng chống Prompt Injection / RBAC (4.5.3). |
| [4.6-results-discussion.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/4.6-results-discussion.md) | **4.6. Phân tích và thảo luận** | Tổng hợp kết quả thực nghiệm (4.6.1), đối chiếu mức độ đáp ứng mục tiêu nghiên cứu (4.6.2), phân tích hạn chế khách quan và yếu tố ảnh hưởng (4.6.3). |
| [human-required.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/human-required.md) | **Phụ lục Quy trình Đo Thực Địa** | Hướng dẫn chi tiết dụng cụ, quy trình đo và mẫu biểu chờ con người điền cho các phép đo vật lý tại hiện trường. |
| [evidence-index.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/evidence-index.md) | **Chỉ Mục Truy Xuất Bằng Chứng** | Ánh xạ 1-1 giữa từng nhận định khoa học, bảng số liệu trong Chương 4 với mã Test ID và đường dẫn tệp bằng chứng gốc trong `15-11-2026-test/`. |
| [final-audit-report.md](file:///d:/Study/DH/DoAnTotNghiep/demo/smart-farm-aiot/15-11-2026-docs/final-audit-report.md) | **Báo Cáo Kiểm Toán Tổng Hợp** | Thống kê tỷ lệ `PASS` / `FAIL` / `BLOCKED` / `NOT_VERIFIED`, các phát hiện kỹ thuật quan trọng và đánh giá mức độ sẵn sàng bảo vệ đồ án. |
