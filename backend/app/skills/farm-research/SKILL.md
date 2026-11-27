---
name: farm-research
description: >
  Tra cứu kiến thức kỹ thuật nông nghiệp, quy trình canh tác dứa MD2, tiêu chuẩn giống và tài liệu bảo vệ thực vật từ Cơ sở tri thức (RAG) hoặc tìm kiếm mở rộng trên Internet. Cung cấp trích dẫn nguồn kiểm chứng và tra cứu bảng tất định.
version: "1.0.0"
tools_required:
  - "knowledge.search"
  - "document.get"
  - "toc.query"
  - "table.query"
  - "web.search"
tags:
  - "research"
  - "rag"
  - "evidence"
  - "citations"
  - "table-qa"
metadata:
  domain: "agriculture"
  canonical_id: "S01"
---

# Kỹ Năng Nghiên Cứu Nông Nghiệp & Truy Xuất Bằng Chứng (S01: Farm Research)

## 1. Mục Tiêu & Điều Kiện Kích Hoạt
Kỹ năng này chịu trách nhiệm trả lời các câu hỏi kỹ thuật về quy chuẩn, kỹ thuật trồng dứa MD2/Queen, sinh lý CAM, phân bón, thuốc BVTV và các thông số định lượng dạng bảng.

## 2. Quy Trình Thực Thi Tuần Tự (Step-by-Step Workflow)
1. **Phân loại câu hỏi:**
   - Nếu câu hỏi liên quan đến bảng số liệu định lượng (tiêu chuẩn chồi giống, liều lượng NPK, bảng chỉ tiêu), ưu tiên gọi `table.query` để tra cứu tất định.
   - Nếu câu hỏi lý thuyết, kỹ thuật tổng quát, gọi `knowledge.search`.
2. **Đánh giá bằng chứng (Evaluate Evidence):**
   - Đọc các đoạn trích văn bản (`evidence_chunks`).
   - Nếu bằng chứng đủ tin cậy: Tổng hợp câu trả lời kèm trích dẫn chuẩn `[Nguồn: ...]` hoặc `[Bảng ..., Trang ...]`.
   - Nếu cơ sở tri thức nội bộ không đủ thông tin hoặc câu hỏi về thông tin bên ngoài: Kích hoạt `web.search`.
3. **Quy tắc trích dẫn & Chống ảo giác (Zero-Hallucination):**
   - Tuyệt đối không tự bịa đặt số liệu hay tên tài liệu không có trong kết quả trả về của tool.
