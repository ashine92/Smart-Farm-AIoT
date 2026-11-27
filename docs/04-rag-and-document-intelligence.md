# 04. RAG, Document Intelligence & Hệ thống Kiểm duyệt Tri thức 2 Bước

Tài liệu này mô tả chi tiết đường ống **Document Intelligence** (trích xuất văn bản, ghép nối bảng biểu liên trang, trích xuất hình ảnh minh họa từ PDF), quy trình **Kiểm duyệt Tri thức Nông học 2 Bước (2-Step Expert Approval / Separation of Duties)** và hệ thống **Tìm kiếm Lai Qdrant Hybrid Search (Dense `BAAI/bge-m3` + Sparse BM25)** kết hợp lớp bảo vệ trích dẫn **`CitationGuardrail`**.

---

## 1. Kiến trúc Đường ống Document Intelligence (`backend/app/services/doc_processor.py`)

Tài liệu kỹ thuật nông nghiệp (Quy trình canh tác dứa MD2 của Bộ NN&PTNT, tiêu chuẩn TCVN 11892-1:2026 VietGAP, danh mục thuốc BVTV được phép sử dụng) thường có cấu trúc phức tạp gồm văn bản nhiều cột, bảng liều lượng phân bón kéo dài qua nhiều trang và hình ảnh triệu chứng sâu bệnh.

```
   [File PDF / Markdown tải lên qua /knowledge]
                         │
                         ▼
   ┌─────────────────────────────────────────────┐
   │ 1. Dual-Engine PDF Extraction               │
   │  • Local: PyMuPDF (fitz) + pdfplumber       │
   │  • Cloud (Optional): LlamaCloud v2 REST API │
   │    + Quota Tracker (/knowledge/parser-quota)│
   └─────────────────────┬───────────────────────┘
                         │
        ┌────────────────┼────────────────┐
        ▼                ▼                ▼
┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ Text Chunks  │ │ Table Stitch │ │ Figure Extr. │
│ (Semantic +  │ │ (Ghép bảng   │ │ (Trích xuất  │
│  Heading)    │ │  liên trang) │ │  ảnh & chú   │
│              │ │              │ │  thích)      │
└──────┬───────┘ └──────┬───────┘ └──────┬───────┘
       │                │                │
       └────────────────┼────────────────┘
                        ▼
   ┌─────────────────────────────────────────────┐
   │ 2. Lưu Staging vào PostgreSQL               │
   │  • documents (status='pending_review')      │
   │  • document_chunks, document_tables,        │
   │    document_figures                         │
   └─────────────────────┬───────────────────────┘
                         │
                         ▼
   ┌─────────────────────────────────────────────┐
   │ 3. Quy trình Kiểm duyệt 2 Bước (Expert SoD) │
   │  • Chuyên gia (EXPERT) rà soát tại /review  │
   │  • Chỉnh sửa Markdown / Bảng nếu cần        │
   │  • Phê duyệt (Approve) ──► Index vào Qdrant │
   └─────────────────────────────────────────────┘
```

### 1.1. Hai Chế độ Bóc tách PDF (Local vs. LlamaCloud v2)
1. **Chế độ Local (`PyMuPDF` + `pdfplumber`)**:
   - Dùng `PyMuPDF (fitz)` để bóc tách luồng văn bản tốc độ cao, nhận diện kích thước font chữ để tái tạo cây phân cấp tiêu đề (`H1`, `H2`, `H3`) và trích xuất các đối tượng hình ảnh nhúng (`XObject`).
   - Dùng `pdfplumber` để phát hiện đường kẻ bảng (ruling lines), trích xuất cấu trúc dòng/cột của bảng biểu chính xác và chuyển thành cả hai định dạng: **Markdown Table** và **Structured JSON (`headers`, `rows`)**.
2. **Chế độ Đám mây nâng cao (`LlamaCloud v2 REST API`)**:
   - Tích hợp khách hàng REST bất đồng bộ trực tiếp tới `https://api.cloud.llamaindex.ai/api/v2/parse` để xử lý các tài liệu PDF scan, bảng không có đường kẻ hoặc công thức hóa học phức tạp.
   - **Theo dõi hạn mức (`Parser Quota Tracker`)**: Endpoint `GET /api/v1/knowledge/parser-quota` thống kê số trang đã parse trong tháng so với hạn mức miễn phí (`10,000 credits/tháng`), tự động fallback về chế độ Local khi hết quota.

---

## 2. Ghép nối Bảng Liên trang (Multi-Page Table Stitching) & Table QA

### 2.1. Thuật toán Ghép bảng Liên trang
Trong tài liệu PDF, một bảng "Lịch bón phân cho dứa MD2 từ tháng 1 đến tháng 14" thường bị cắt ngang ở cuối trang $N$ và tiếp tục ở đầu trang $N+1$. `doc_processor.py` tự động nối bảng khi thỏa mãn đồng thời 3 điều kiện:
1. Bảng $T_1$ nằm ở vùng cuối trang $N$ và bảng $T_2$ nằm ở vùng đầu trang $N+1$.
2. Số lượng cột của $T_1$ và $T_2$ bằng nhau (`len(T1.headers) == len(T2.headers)`).
3. Dòng đầu tiên của $T_2$ lặp lại tiêu đề của $T_1$ (độ tương đồng chuỗi $\ge 0.85$) hoặc không có dòng tiêu đề riêng mà khớp kiểu dữ liệu từng cột với dòng cuối của $T_1$.

Khi ghép nối thành công:
- Bảng hợp nhất được lưu vào bảng `document_tables` với `page_start = N`, `page_end = N+1`.
- Nếu dòng đầu của $T_2$ là tiêu đề lặp lại, hệ thống tự động loại bỏ dòng trùng lặp này trước khi xuất chuỗi Markdown và JSON.

### 2.2. Truy vấn Bảng Tất định (`backend/app/mcp/tools/table_tool.py`)
Thay vì chỉ nhúng bảng biểu dưới dạng văn bản thuần (dễ làm LLM đọc nhầm cột hoặc lệch dòng), hệ thống cung cấp 2 MCP Tools chuyên biệt cho phép `FarmAgent` truy vấn cấu trúc bảng trong PostgreSQL (`document_tables`):
- **`table.query_tables(query, document_id)`**: Tìm kiếm các bảng nông học liên quan đến từ khóa (ví dụ: `"liều lượng Kali Sunfat K2SO4"`, `"thời gian cách ly thuốc trừ nấm"`), trả về cấu trúc cột và dữ liệu dòng chính xác kèm số trang trích dẫn.
- **`table.list_tables(document_id)`**: Liệt kê danh mục toàn bộ các bảng số liệu đã được phê duyệt trong một tài liệu chuẩn.

---

## 3. Quy trình Kiểm duyệt Tri thức 2 Bước (2-Step Expert Approval & Separation of Duties)

Để ngăn chặn tuyệt đối hiện tượng **"Garbage-In, Hallucination-Out"** (tài liệu sai lệch hoặc lỗi OCR được nạp thẳng vào Vector DB khiến AI tư vấn sai liều lượng hóa chất), hệ thống áp dụng nguyên tắc **Phân tách Trách nhiệm (Separation of Duties - SoD)** gắn chặt với mô hình **5-Role RBAC**:

| Bước | Vai trò thực hiện | Trang giao diện / API | Quyền hạn RBAC & Hành động |
| :--- | :--- | :--- | :--- |
| **Bước 1: Tải lên & Bóc tách (Staging)** | `MANAGER`, `ADMIN` (hoặc `EXPERT`) | `/knowledge` (`POST /api/v1/knowledge/upload`) | Quyền `kb.upload`. Tài liệu được bóc tách thành các đoạn (`document_chunks`), bảng (`document_tables`) và hình ảnh (`document_figures`) với trạng thái **`pending_review`**. **Chưa được phép nạp vào Qdrant.** |
| **Bước 2: Thẩm định & Phê duyệt (Approval)** | `EXPERT`, `ADMIN` | `/review` (`GET /api/v1/review/queue`, `POST /api/v1/review/{id}/approve`) | Quyền `kb.review_content` & `kb.approve`. Chuyên gia nông học đối chiếu bản gốc PDF với các chunk/table đã bóc tách, sửa lỗi chính tả hoặc công thức trực tiếp trên trình soạn thảo, sau đó nhấn **Approve** (Phê duyệt) hoặc **Reject** (Từ chối kèm lý do). |

Ngay khi chuyên gia nhấn **Approve**:
1. Trạng thái tài liệu chuyển sang `approved`, ghi nhận `reviewed_by` (ID của chuyên gia) và `reviewed_at`.
2. Hệ thống tự động sinh vector nhúng đa ngôn ngữ `BAAI/bge-m3` (1024 chiều) cho toàn bộ các đoạn văn bản và tóm tắt bảng biểu đã duyệt, đẩy vào collection `agronomy_knowledge` của **Qdrant** với cờ metadata `status = "approved"`.

---

## 4. Tìm kiếm Lai Qdrant Hybrid Search (`backend/app/services/qdrant_service.py`)

Khi người dùng đặt câu hỏi kỹ thuật canh tác hoặc khi `FarmAgent` gọi công cụ `knowledge.search_kb`, hệ thống thực hiện **Tìm kiếm Lai (Hybrid Search)** trên Qdrant kết hợp hai luồng truy hồi:

1. **Dense Vector Search (Ngữ nghĩa sâu)**:
   - Mô hình embedding: **`BAAI/bge-m3`** (`1024` chiều, khoảng cách Cosine).
   - Bắt được sự tương đồng ngữ nghĩa ngay cả khi nông dân dùng từ địa phương (ví dụ: *"cây khóm bị thối đọt"* khớp với tài liệu chuẩn *"Bệnh thối nõn dứa do nấm Phytophthora nicotianae"*).
2. **Sparse BM25 / Keyword Filter (Khớp từ khóa chính xác)**:
   - Ưu tiên tuyệt đối các mã hiệu tiêu chuẩn (`TCVN 11892-1:2026`), tên hoạt chất hóa học (`Fosetyl-aluminium`, `Mancozeb`, `Ethephon`), công thức phân bón (`K2SO4`, `DAP 18-46-0`) và giai đoạn sinh trưởng.
3. **Bộ lọc Metadata bắt buộc (`Mandatory Approval Filter`)**:
   - Mọi truy vấn Qdrant đều gắn điều kiện cứng `FieldCondition(key="status", match=MatchValue(value="approved"))`. Các tài liệu đang chờ duyệt (`pending_review`) hoặc bị từ chối (`rejected`) hoàn toàn vô hình đối với AI Agent.

---

## 5. Lớp Bảo vệ Chống Ảo giác & Trích dẫn (`CitationGuardrail`)

Sau khi `FarmAgent` tổng hợp câu trả lời từ các đoạn tri thức truy hồi được, phản hồi phải đi qua bộ kiểm tra **`CitationGuardrail`** trước khi trả về giao diện người dùng:

- **Bắt buộc gắn thẻ nguồn tham chiếu**: Mọi khuyến nghị về liều lượng phân bón, thuốc bảo vệ thực vật, thời gian cách ly (PHI) hoặc tiêu chuẩn VietGAP đều phải đính kèm trích dẫn chuẩn xác tới tên tài liệu, số trang và mã bảng/đoạn (`[Nguồn: Quy trình kỹ thuật canh tác dứa MD2 - Trang 14, Bảng 3.2]`).
- **Hiển thị trực quan trên giao diện `/chat`**: Giao diện `Chat.jsx` tự động bóc tách khối `citations` từ gói tin SSE `done` để hiển thị các thẻ nguồn tham chiếu tương tác (Interactive Citation Cards) kèm độ tin cậy (score) và nội dung trích đoạn gốc để người dùng kiểm chứng ngay lập tức.

---

## 6. Tác giả (Author)

* **Họ và tên**: **Nguyễn Ánh** (`ashine92`)
* **Email**: [nguyenatm0902@gmail.com](mailto:nguyenatm0902@gmail.com)
* **GitHub**: [https://github.com/ashine92/Smart-Farm-AIoT](https://github.com/ashine92/Smart-Farm-AIoT)
