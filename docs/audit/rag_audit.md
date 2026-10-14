# BÁO CÁO AUDIT HIỆN TRẠNG HỆ THỐNG AGRICULTURAL RAG
**Dự án:** Smart Farm AIoT — Hệ thống Quản trị Canh tác Dứa MD2  
**Đối tượng Audit:** Toàn bộ Pipeline Retrieval-Augmented Generation (RAG) hiện có  
**Ngày thực hiện:** Tháng 10/2026  
**Trạng thái:** Đã kiểm thử và phân tích thực tế  

---

## 1. Tổng quan Kiến trúc RAG Hiện tại

Hệ thống RAG trong Smart Farm AIoT được thiết kế nhằm cung cấp tri thức nông học chính xác cho AI Agent (Farm Agent) để trả lời các câu hỏi về quy trình chăm sóc, phân bón, tưới tiêu và sâu bệnh hại trên cây dứa MD2.

### 1.1. Các thành phần chính trong mã nguồn:
- **Embedding Service (`backend/app/rag/embeddings/bge_m3.py`):**
  - Sử dụng mô hình `BAAI/bge-m3` đa ngữ (Multilingual), hỗ trợ đồng thời Dense Vector (1024 chiều) và Sparse Lexical Weights (tương tự BM25 learned lexical).
  - Có cơ chế singleton `get_instance()`, quản lý tải trọng qua PyTorch / HuggingFace Transformers hoặc fallback.
- **Vector Store (`backend/app/rag/stores/qdrant_store.py`):**
  - Qdrant Cloud / Local Cluster lưu trữ point vectors với dense & sparse vectors.
  - Hỗ trợ Hybrid Search kết hợp dense score và sparse score theo trọng số $W_{dense} \cdot S_{dense} + W_{sparse} \cdot S_{sparse}$.
  - Metadata payload: `doc_id`, `chunk_id`, `title`, `topic`, `confidence_tier`, `text`.
- **RAG Pipeline Orchestrator (`backend/app/rag/pipeline.py`):**
  - Đóng gói quy trình: Query Encoding $\rightarrow$ Hybrid Retrieval $\rightarrow$ Confidence Filtering $\rightarrow$ Metadata Formatting.
  - Cơ chế lọc điểm tin cậy `filtered_low_confidence` nhằm loại bỏ các đoạn văn bản có độ tương đồng dưới ngưỡng.
- **Fallback Retriever (`backend/app/rag/retrieval/fallback.py`):**
  - Khi Qdrant không khả dụng hoặc chưa khởi tạo, hệ thống kích hoạt Full-Text Search dựa trên SQLite / PostgreSQL làm phương án dự phòng.
- **MCP Tool Wrapper (`backend/app/mcp/tools/rag_tool.py`):**
  - Công cụ `search_knowledge` được đăng ký vào MCP Tool Registry với schema rõ ràng (`query`, `limit`), trả về danh sách `evidence` kèm provenance metadata để Agent trích dẫn nguồn.

---

## 2. Kết quả Thử nghiệm Thực tế & Benchmarking

Từ kết quả chạy `backend/scripts/diagnose_rag.py` và `backend/scripts/test_benchmark_retrieval.py`:

### 2.1. Hiện trạng Kho Dữ liệu (Knowledge Base Documents)
Hiện tại cơ sở dữ liệu chỉ mới tích hợp và lập chỉ mục **2 tài liệu hướng dẫn kỹ thuật**:
1. `1d403507-0647-44c6-a1c0-0ae981b67f3d`: *"Kỹ thuật trồng và chăm sóc dứa MD2"* (TT Nghiên cứu & Phát triển Nông nghiệp Bền vững, áp dụng cho TP.HCM và vùng tương đương).
2. `5d7c93c7-ba11-44dc-b586-22d6dc305661`: *"Quy trình kỹ thuật trồng và chăm sóc cây dứa trên địa bàn tỉnh Lâm Đồng"* (UBND tỉnh Lâm Đồng).

### 2.2. Kiểm thử Truy xuất (Retrieval Performance) với các truy vấn sâu bệnh:
- **Truy vấn 1:** *"Triệu chứng bệnh héo đỏ Wilt trên cây dứa là gì?"*
  - **Kết quả:** Truy xuất trúng đoạn mô tả bệnh héo đỏ (Wilt) do rệp sáp bông (*Dysmicoccus brevipes*) truyền virus PMWaV trong tài liệu TP.HCM.
  - **Điểm Dense & Sparse:** Đạt điểm hybrid > 0.65, vượt qua ngưỡng tin cậy.
- **Truy vấn 2 (English / Tên khoa học):** *"PMWaV symptoms in pineapple"*, *"Pineapple mealybug wilt disease"*
  - **Kết quả:** Điểm tương đồng giảm đáng kể (~0.42 - 0.51) do tài liệu nguồn hoàn toàn bằng tiếng Việt và không chứa nhiều từ khóa tiếng Anh/viết tắt đồng nghĩa.
- **Truy vấn 3 (Chuyên sâu sinh lý / Chế độ tưới):** *"Đặc điểm bốc thoát hơi nước cơ chế CAM của dứa MD2 và hệ số Kc giai đoạn ra hoa"*
  - **Kết quả:** **Thất bại hoàn toàn (Zero Hits hoặc Low Confidence)**. Tài liệu hiện có chỉ ghi các hướng dẫn chung như *"tưới đủ ẩm"*, *"không để úng"*, không hề có số liệu định lượng về $ET_0$, hệ số $K_c$, độ ẩm giới hạn hay cơ chế CAM.

---

## 3. Các Điểm Yếu và Lỗ Hổng Kỹ Thuật Được Phát Hiện

| Thành phần | Hiện trạng | Hạn chế / Rủi ro | Mức độ nghiêm trọng |
| :--- | :--- | :--- | :--- |
| **Quy mô KB** | Chỉ có 2 tài liệu chung | Thiếu trầm trọng dữ liệu chuyên sâu dứa MD2: sinh lý CAM, phân bón theo DAP, tưới nhỏ giọt, nấm *Phytophthora* | **CAO (High)** |
| **Chiến lược Chunking** | Chunking văn bản cố định theo ký tự/đoạn | Mất ngữ cảnh phân cấp (Parent-Child). Bảng biểu liều lượng phân bón bị cắt rời khỏi tiêu đề bảng | **TRUNG BÌNH (Medium)** |
| **Reranker** | Chưa có Reranker (chỉ dùng Bi-Encoder BGE-M3) | Điểm số hybrid dễ bị sai lệch khi từ khóa xuất hiện nhiều lần nhưng ngữ cảnh không liên quan | **TRUNG BÌNH (Medium)** |
| **Mở rộng Truy vấn** | Không có Query Expansion / Synonym Mapping | Người dùng gõ "bệnh chết ngọn" không khớp với "bệnh thối nõn Phytophthora" | **TRUNG BÌNH (Medium)** |
| **Grounding & Guardrails** | Prompt Agent khuyến khích trích dẫn nhưng chưa ép buộc cấu trúc JSON kiểm tra chéo | Agent có nguy cơ suy đoán (hallucination) khi điểm tương đồng ở ranh giới | **CAO (High)** |

---

## 4. Đề xuất Lộ trình Khắc phục

1. **Giai đoạn 1 (Ngay lập tức):** Bổ sung tài liệu chuyên khảo về Dứa MD2 vào Knowledge Base:
   - Giáo trình canh tác dứa xuất khẩu (sinh lý CAM, chu kỳ sinh trưởng 16-18 tháng).
   - Hướng dẫn phòng trừ bệnh thối rễ, thối ngọn (*Phytophthora nicotianae*), héo đỏ virus (*PMWaV*).
   - Bảng phân bổ dinh dưỡng N-P-K-Mg-Ca qua hệ thống tưới nhỏ giọt (Fertigation).
2. **Giai đoạn 2:** Tích hợp bộ Reranker nhẹ (ví dụ `bge-reranker-v2-m3` hoặc FlashRank) sau vòng lọc Qdrant.
3. **Giai đoạn 3:** Xây dựng từ điển đồng nghĩa nông học (Agricultural Synonym Expansion) chuyên biệt cho dứa MD2.
