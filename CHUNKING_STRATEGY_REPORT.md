# BÁO CÁO CHI TIẾT CHIẾN LƯỢC PHÂN ĐOẠN TÀI LIỆU (CHUNKING STRATEGY REPORT)

**Hệ thống:** Smart Farm AIoT Knowledge Base  
**Tập trung:** Cây dứa MD2, Tiêu chuẩn VietGAP, Mô hình Cân bằng Nước FAO-56  
**Module chịu trách nhiệm:** `backend/app/rag/ingestion/chunking.py` & `table_extractor.py`

---

## 1. PHƯƠNG PHÁP PHÂN ĐOẠN THỰC TẾ TRONG SOURCE CODE

Hệ thống sử dụng chiến lược **Structure-Aware Markdown Hierarchy Chunking** kết hợp **Table-Aware Semantic Chunking**, được hiện thực hóa qua lớp `StructureAwareChunker` và `TableAwareChunker`.

Phương pháp này **KHÔNG** sử dụng cắt lát ngây thơ theo số lượng ký tự cố định (Fixed-size character chunking) vì cách cắt ngây thơ sẽ xé nát bảng liều lượng phân bón VietGAP, cắt đôi công thức tính toán FAO-56 hoặc làm mất ngữ cảnh của các tiêu đề chương mục.

```
                    Tài liệu kỹ thuật Markdown (content.md)
                                      │
                                      ▼
                ┌───────────────────────────────────────────┐
                │  Phân tích Cây Phân cấp Tiêu đề (# H1..H4)│
                └───────────────────────────────────────────┘
                                      │
                 ┌────────────────────┴────────────────────┐
                 ▼                                         ▼
   ┌───────────────────────────┐             ┌───────────────────────────┐
   │ Khối Bảng biểu / Quy tắc  │             │ Khối Văn bản / Đoạn văn   │
   │ (Bảng VietGAP, FAO-56)    │             │ (Mô tả sinh lý, triệu chứng)│
   └───────────────────────────┘             └───────────────────────────┘
                 │                                         │
                 ▼                                         ▼
   Giữ nguyên toàn vẹn Bảng                  Cắt tại ranh giới đoạn văn
   (Preserve as Single Unit)                 (Max 800 ký tự, Min 150 ký tự)
                 │                                         │
                 └────────────────────┬────────────────────┘
                                      ▼
             Gắn Breadcrumb Tiêu đề: ["KỸ THUẬT CANH TÁC", "3.8. SÂU BỆNH"]
                                      │
                                      ▼
                Tạo ChunkResult (Chunk Index, Heading, Tokens, Hash)
```

---

## 2. CÁC THÔNG SỐ VÀ CẤU HÌNH KỸ THUẬT (PARAMETERS & SPECIFICATIONS)

| Tham số (Parameter) | Giá trị (Value) | Giải thích kỹ thuật |
| :--- | :--- | :--- |
| **Max Chunk Size** | `800 ký tự` (~150 - 200 tokens) | Phù hợp tối ưu với cửa sổ ngữ cảnh và mật độ thông tin của SLM Qwen2.5-1.5B và bộ nhúng BGE-M3. |
| **Min Chunk Size** | `150 ký tự` (~35 tokens) | Ngăn ngừa việc tạo ra các mẩu chunk quá ngắn gây loãng không gian vector và giảm điểm tương đồng. |
| **Heading Preservation** | `Breadcrumbs List[str]` | Mọi chunk đều thừa kế toàn bộ cây tiêu đề (vd: `['KỸ THUẬT CANH TÁC DỨA THEO VietGAP', '3.8. QUẢN LÝ SÂU BỆNH HẠI', '3.8.2. Phòng trừ sâu bệnh hại']`). |
| **Table Preservation** | `Nguyên vẹn 100%` | Toàn bộ bảng markdown được đóng gói trong một chunk kiểu `ChunkType.TABLE` kèm mã định danh `<!-- table_id: ... -->`. |
| **Tokenizer** | BAAI/bge-m3 / HuggingFace Fast | Hỗ trợ đa ngôn ngữ (Tiếng Việt và Tiếng Anh), tokenization subword chính xác các thuật ngữ nông học. |
| **Dense Vector Dim** | `1024 chiều` (Cosine Similarity) | Biểu diễn ngữ nghĩa sâu sắc về sinh học thực vật và kỹ thuật nông nghiệp. |
| **Sparse Vector** | BGE-M3 Lexical Weights | Khớp chính xác các từ khóa số liệu: `NPK 12-6-18`, `4.5 - 5.5`, `Fosetyl-aluminium`, `Brix >= 14°`. |

---

## 3. XỬ LÝ CÁC DẠNG DỮ LIỆU ĐẶC THÙ NÔNG NGHIỆP

### 3.1. Bảng VietGAP và Bảng Tham số FAO-56
- **Vấn đề**: Các bảng phân bón, lịch tưới nước và bảng tiêu chí vi sinh vật có nhiều cột và dòng liên thuộc mật thiết với nhau. Nếu cắt ngang bảng, AI sẽ nhầm lẫn liều lượng phân bón của giai đoạn phân hóa hoa sang giai đoạn nuôi quả.
- **Giải pháp**: `table_extractor.py` nhận diện cấu trúc bảng, tính toán tổng chiều dài. Nếu bảng vượt quá kích thước thông thường, thuật toán tách theo từng cụm hàng logic (row-aware chunking) nhưng **luôn sao chép kèm Header của bảng** ở mỗi chunk con.

### 3.2. Tiếng Việt có Dấu và Thuật ngữ Khoa học Quốc tế
- Tài liệu dứa MD2 chứa đan xen giữa tiếng Việt chuẩn (có dấu) và các danh pháp khoa học La-tinh (`Phytophthora nicotianae`, `Dysmicoccus brevipes`, `Ananas comosus`), cùng các chỉ số hóa học (`K2SO4`, `P2O5`, `CaC2`).
- Bộ chunker sử dụng regex hỗ trợ dải Unicode Tiếng Việt `\u00C0-\u1EF9`, đảm bảo không làm đứt gãy từ có dấu hoặc làm hỏng các chỉ số hóa học.

### 3.3. Đơn vị Đo lường Nông học
- Giữ nguyên khối các đơn vị ghép: `mm/ngày`, `kg/ha`, `dS/m`, `°Brix`, `triệu chồi/ha`. Không ngắt câu giữa số lượng và đơn vị đo (ví dụ: `25 - 30` không bị tách rời khỏi `cm`).

