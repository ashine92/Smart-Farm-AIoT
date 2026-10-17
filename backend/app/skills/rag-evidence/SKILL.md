---
name: rag-evidence
description: "Quy trình trích xuất tài liệu ngữ nghĩa, đối chiếu bằng chứng khoa học và kiểm chứng trích dẫn nguồn cho câu trả lời của AI Agent."
version: "1.0.0"
tools_required:
  - "knowledge.search"
tags:
  - "rag"
  - "evidence"
  - "citations"
  - "grounding"
metadata:
  domain: "knowledge-retrieval"
  engine: "Qdrant Hybrid BGE-M3"
---

# Quy Trình Trích Xuất & Kiểm Chứng Bằng Chứng RAG (RAG Evidence)

## 1. Nguyên Tắc Cốt Lõi Về Bằng Chứng (Evidence Grounding)
Hệ thống AI Agent hỗ trợ kỹ thuật nông nghiệp đòi hỏi tính chính xác tuyệt đối. Một khuyến cáo sai về nồng độ thuốc bảo vệ thực vật hoặc kỹ thuật xử lý ra hoa có thể gây thiệt hại toàn bộ vụ mùa.

> [!CAUTION]
> **QUY TẮC CẤM TỰ BỊA TRÍCH DẪN (ZERO-TOLERANCE HALLUCINATION):**
> 1. Mọi khẳng định kỹ thuật nông học (liều lượng phân bón, phác đồ trị bệnh, thời điểm xử lý ra hoa) **BẮT BUỘC** phải có bằng chứng từ các tài liệu được RAG trích xuất.
> 2. Tuyệt đối **KHÔNG ĐƯỢC TỰ BỊA ĐẶT TRÍCH DẪN** (như tự đặt tên file `soda_md2.pdf` hoặc số trang không tồn tại).
> 3. Nếu tài liệu RAG trả về không chứa thông tin hoặc điểm tương đồng thấp (dưới ngưỡng chấp nhận), Agent **PHẢI** thẳng thắn thông báo: *"Cơ sở tri thức hiện tại chưa có thông tin kiểm chứng về câu hỏi này"*, không được dùng suy luận chủ quan để trả lời thay thế.

---

## 2. Quy Trình Trích Xuất & Xử Lý Tuần Tự (Step-by-Step Flow)

```mermaid
graph TD
    A[Nhận câu hỏi chuyên môn] --> B[Chuẩn hóa truy vấn tìm kiếm]
    B --> C[Gọi Tool: knowledge.search]
    C --> D{Kiểm tra kết quả trích xuất}
    D -->|Không có docs hoặc lỗi| E[Báo thiếu dữ liệu / Kích hoạt Fallback Web Search nếu được phép]
    D -->|Có tài liệu| F[Đánh giá điểm tin cậy & Lọc trùng lặp]
    F --> G[Đối chiếu bằng chứng từ các đoạn văn bản]
    G --> H[Soạn thảo câu trả lời kèm Trích dẫn chuẩn]
    H --> I[Kiểm tra lại bằng CitationGuardrail]
    I --> J[Xuất câu trả lời hoàn chỉnh]
```

### Bước 1: Chuẩn hóa truy vấn tìm kiếm
- Tách các từ khóa chuyên ngành (ví dụ: "bệnh thối nõn dứa", "Phytophthora", "xử lý ra hoa khí đá Ethrel").
- Tránh đưa vào câu chào hỏi hoặc đại từ nhân xưng gây loãng vector nhúng.

### Bước 2: Truy xuất tài liệu qua `knowledge.search`
- Sử dụng mô hình nhúng lai BGE-M3 (kết hợp Dense Vector 1024 chiều + Lexical Sparse Vector + Thuật toán RRF).
- Đặt ngưỡng tin cậy tối thiểu ($RRF \ge 0.004$).

### Bước 3: Đánh giá & Đối chiếu chéo (Cross-Referencing)
- Đọc các đoạn văn bản (chunks) được trả về.
- Xác định tài liệu nào có thông tin trực tiếp giải quyết câu hỏi.
- Loại bỏ các đoạn văn bản trùng lặp hoặc không liên quan ngữ cảnh.

### Bước 4: Tạo câu trả lời có trích dẫn minh bạch
- Định dạng trích dẫn chuẩn:
  - `[Tên_tài_liệu.pdf, Mục X]` hoặc `[Tài liệu 1]`.
- Nêu rõ các cảnh báo nếu tài liệu chỉ mang tính khuyến nghị chung hoặc cần điều chỉnh theo thổ nhưỡng từng vùng.
