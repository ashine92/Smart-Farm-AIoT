# THIẾT KẾ KIẾN TRÚC NÂNG CẤP AGRICULTURAL RAG 2.0
**Dự án:** Smart Farm AIoT — Hệ thống Quản trị Canh tác Dứa MD2  
**Đối tượng:** Nâng cấp Năng lực Tri thức Nông học & Độ Tin cậy của AI Agent  
**Ngày lập:** Tháng 10/2026  

---

## 1. Mục tiêu và Nguyên tắc Thiết kế

Hệ thống RAG chuyên biệt cho Nông nghiệp Công nghệ cao (Agricultural RAG) đòi hỏi độ chính xác tuyệt đối đối với các thông số nhạy cảm như: liều lượng hoạt chất bảo vệ thực vật, thời gian cách ly (PHI), tỷ lệ phối trộn phân bón NPK theo ngày sau trồng (DAP), và nồng độ xử lý kích hoa.

### Các nguyên tắc cốt lõi:
1. **Zero Hallucination on Dosages (Không suy đoán liều lượng):** Nếu tài liệu không ghi rõ liều lượng, Agent bắt buộc phải báo thiếu dữ liệu hoặc yêu cầu tham vấn kỹ sư nông nghiệp.
2. **Hierarchical Context Preservation (Bảo toàn ngữ cảnh phân cấp):** Bảng biểu dinh dưỡng không bao giờ bị cắt rời khỏi tiêu đề giai đoạn sinh trưởng.
3. **Multi-hop Semantic Grounding (Neo ngữ nghĩa đa chặng):** Kết nối giữa tên bệnh dân gian, triệu chứng ngoài đồng, tác nhân vi sinh và tên hoạt chất khoa học.

---

## 2. Sơ đồ Luồng Xử lý Toàn diện (End-to-End Pipeline)

```
                            [Người Dùng / Farm Manager]
                                         │
                                         ▼
                     ┌───────────────────────────────────────┐
                     │ 1. Bộ Chuẩn hóa & Mở rộng Truy vấn    │
                     │    - Tra cứu từ điển nông học MD2     │
                     │    - Mở rộng từ đồng nghĩa (Synonyms) │
                     └───────────────────┬───────────────────┘
                                         │
                         ┌───────────────┴───────────────┐
                         ▼                               ▼
             ┌───────────────────────┐       ┌───────────────────────┐
             │ Dense Query Embedding │       │ Sparse Lexical Vector │
             │ (BGE-M3 Dense 1024-d) │       │ (BGE-M3 Sparse Terms) │
             └───────────┬───────────┘       └───────────┬───────────┘
                         │                               │
                         └───────────────┬───────────────┘
                                         ▼
                     ┌───────────────────────────────────────┐
                     │ 2. Hybrid Retrieval (Qdrant Engine)   │
                     │    - Candidate Selection (Top-20)     │
                     │    - Metadata Filtering (topic, crop) │
                     └───────────────────┬───────────────────┘
                                         │
                                         ▼
                     ┌───────────────────────────────────────┐
                     │ 3. Neural Reranker (Cross-Encoder)    │
                     │    - BGE-Reranker-V2-M3 / FlashRank   │
                     │    - Lọc Top-5 chunks có liên quan    │
                     └───────────────────┬───────────────────┘
                                         │
                                         ▼
                     ┌───────────────────────────────────────┐
                     │ 4. Confidence Tier Gatekeeper         │
                     │    - Kiểm tra ngưỡng tin cậy          │
                     │    - Gắn nhãn Provenance Citation     │
                     └───────────────────┬───────────────────┘
                                         │
                                         ▼
                     ┌───────────────────────────────────────┐
                     │ 5. Grounded Prompt Generation         │
                     │    - Ép Agent trích dẫn nguồn văn bản │
                     │    - Cảnh báo an toàn nông nghiệp     │
                     └───────────────────────────────────────┘
```

---

## 3. Chi tiết Nâng cấp Các Khối Chức năng

### 3.1. Phân khúc Văn bản Theo Cấu trúc Ngữ nghĩa (Semantic & Hierarchical Chunking)
- **Vấn đề hiện tại:** Chunking theo kích thước ký tự cố định làm đứt gãy bảng liều lượng phân bón hoặc bảng nhận diện sâu bệnh.
- **Giải pháp:**
  - Triển khai **Markdown Section-Aware Splitter**: Chia chunk theo cây tiêu đề `#`, `##`, `###`.
  - **Parent-Child Retrieval:** Lưu trữ các đoạn con (Child Chunks ~300 tokens) để tìm kiếm chính xác bằng vector, nhưng khi đưa vào ngữ cảnh LLM thì lấy toàn bộ đoạn cha (Parent Chunk ~1000 tokens) để bảo đảm đầy đủ bối cảnh điều kiện tiên quyết (ví dụ: *"chỉ phun khi trời râm mát"*).

### 3.2. Từ điển Đồng nghĩa Nông học (Agricultural Synonym Expansion)
Tạo module `backend/app/rag/query_expansion.py` với bảng tra cứu chuyên ngành dứa:

```python
AGRICULTURAL_SYNONYMS = {
    "héo đỏ": ["héo wilt", "PMWaV", "rệp sáp bông", "Dysmicoccus brevipes", "héo rũ"],
    "thối nõn": ["thối tim", "thối ngọn", "Phytophthora nicotianae", "Phytophthora cinnamomi", "heart rot"],
    "ép hoa": ["xử lý ra hoa", "cảm ứng mầm hoa", "khí đá", "CaC2", "Ethrel", "Ethephon"],
    "kali": ["K2SO4", "kali sunfat", "độ ngọt", "Brix", "kali clorua"],
    "suy kiệt nước": ["stress hạn", "depletion", "RAW", "TAW", "hạn rễ"]
}
```

### 3.3. Tích hợp Reranker Nhẹ (Neural Cross-Encoder)
- Thay vì chỉ dựa vào tích vô hướng cosin giữa query vector và document vector (vốn bị nhiễu do hiện tượng từ khóa giả), Reranker sẽ nhận đồng thời cặp `(Query, Candidate_Document)` để tính điểm tương quan ngữ nghĩa sâu.
- **Lựa chọn mô hình:**
  - Lựa chọn 1: `BAAI/bge-reranker-v2-m3` (được tối ưu hoàn hảo cùng họ với embedding BGE-M3 hiện tại).
  - Lựa chọn 2: `FlashRank` (thực thi trên CPU cực nhanh, độ trễ < 30ms, không cần GPU).

### 3.4. Ràng buộc Prompting Chống Suy đoán (Hallucination Guardrails)
Cập nhật mẫu Prompt trong `backend/app/agents/prompts.py`:

```markdown
NGUYÊN TẮC AN TOÀN TRÍCH DẪN THỰC ĐỊA:
1. Bạn là Chuyên gia Nông học AIoT. Bạn CHỈ ĐƯỢC PHÉP đưa ra khuyến nghị khi có tài liệu minh chứng trong phần [TÀI LIỆU MINH CHỨNG].
2. Mọi số liệu về liều lượng (gam/gốc, lít/ha, nồng độ %), ngày sau trồng (DAP), và tên hoạt chất thuốc BVTV BẮT BUỘC phải kèm trích dẫn định dạng: `[Nguồn: <Tên tài liệu>, Mục: <Mục>]`.
3. Nếu tài liệu minh chứng không đề cập hoặc điểm tin cậy thấp, bạn PHẢI NÓI RÕ: "Hiện tại tài liệu chuyên môn của hệ thống chưa có quy định cụ thể về vấn đề này. Đề nghị tham vấn kỹ sư nông nghiệp phụ trách nông trại trước khi thực hiện."
```
