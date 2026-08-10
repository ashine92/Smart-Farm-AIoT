# Smart Farm AIoT - Qdrant & BAAI/bge-m3 Hybrid RAG Architecture

## 1. Tổng quan Kiến trúc (Architecture Overview)

Hệ thống RAG nâng cấp của **Smart Farm AIoT** chuyển đổi toàn diện từ ChromaDB + Fixed Chunking sang kiến trúc **Qdrant Hybrid Vector Store (Dense + Learned Sparse) kết hợp BAAI/bge-m3, Structure-Aware Chunking, Reranking và Evidence Aggregation**.

```text
Raw Documents (/knowledge_base)
         │
         ▼
Document Processing (SHA-256 + Metadata Extraction: Crop, Cultivar, Specificity)
         │
         ▼
Structure-Aware / Parent-Child Chunking
         │
         ▼
BAAI/bge-m3 (Dense 1024-dim + Learned Sparse Lexical Weights)
         │
         ▼
Qdrant Hybrid Indexing (Payload Filtering + Orphan Point Cleanup)
         │
────────────────────────────────────────────────────────────────────────
                      RETRIEVAL PIPELINE (RUNTIME)
────────────────────────────────────────────────────────────────────────
                   User Question / Multi-intent Query
                                  │
                                  ▼
             Query Processor (Decomposition & Classification)
                                  │
                                  ▼
           Attentive Routing (Crop / Variety / Topic Filters)
                                  │
                                  ▼
        Qdrant Hybrid Search (Reciprocal Rank Fusion - RRF)
                                  │
                                  ▼
        Cross-Encoder Reranking (BAAI/bge-reranker-large)
                                  │
                                  ▼
         Parent Chunk Expansion (Window Context Enrichment)
                                  │
                                  ▼
     Evidence Aggregator (Deduplication, Specificity Boost, Citations)
                                  │
                                  ▼
                          Farm AI Agent (LLM)
```

---

## 2. Các Thành phần Cốt lõi (Core Components)

### 2.1. Embedding Engine (`app.rag.embedding`)
- **Mô hình**: `BAAI/bge-m3` đa ngữ (Vietnamese & English).
- **Dense Vector**: 1024 chiều, chuẩn hóa Cosine similarity.
- **Sparse Vector**: Learned token weights trực tiếp từ BGE-M3 (không dùng BM25 cổ điển làm sparse vector chính).
- **Process Singleton**: Khởi tạo duy nhất 1 instance trong tiến trình backend với Thread-safety, offload CPU/CUDA sang `asyncio.to_thread`.

### 2.2. Chiến lược Phân đoạn Văn bản (`app.rag.chunking`)
- **Structure-Aware Chunking**:
  - Nhận diện tiêu đề `#`, `##`, `###` và xây dựng `section_path` (ví dụ: `["Kỹ thuật Canh tác Dứa MD2", "Phân bón", "Giai đoạn 3 tháng"]`).
  - Giữ nguyên cấu trúc bảng biểu Markdown (Markdown Tables) không bị phân rã giữa các hàng.
  - Bảo toàn cụm thông số kỹ thuật (Hành động + Điều kiện + Liều lượng).
- **Parent-Child Chunking**:
  - Parent Chunks (600 - 1000 tokens): Ngữ cảnh lớn phục vụ tổng hợp LLM.
  - Child Chunks (100 - 200 tokens): Khối nhỏ phục vụ đối sánh vector chính xác cao.

### 2.3. Qdrant Hybrid Vector Store (`app.rag.vector_store`)
- Quản lý collection `smart_farm_knowledge` với:
  - Dense Vector: `size=1024`, `distance=Cosine`.
  - Named Sparse Vector: `name="sparse"`.
- Payload Schema chuẩn hóa: `doc_id`, `chunk_id`, `parent_id`, `crop`, `cultivar`, `topic`, `variety_specificity`, `heading`, `section_path`, `content_hash`, `processing_version`.
- Hỗ trợ Payload Filtering (Attentive Routing) kết hợp Reciprocal Rank Fusion (RRF).
- Xóa sạch orphan points khi tái lập chỉ mục tài liệu.

### 2.4. Trình xử lý truy vấn & Bằng chứng (`app.rag.query_processor` & `app.rag.aggregator`)
- **Query Decomposition**: Tự động bóc tách các câu hỏi phức hợp nhiều ý thành các Sub-queries đơn lẻ nhưng bảo toàn ngữ cảnh giống cây trồng (`cultivar="MD2"`).
- **Specificity Priority**: Ưu tiên theo thứ bậc: `MD2_SPECIFIC (1.25x)` > `GENERAL_PINEAPPLE (1.10x)` > `GENERAL_CROP (1.0x)`.
- **Citations & Provenance**: Trả về trích dẫn tài liệu với độ đặc hiệu, tên file, tiêu đề mục, và điểm số liên quan.

### 2.5. Cơ chế Tự phục hồi & Graceful Fallback (`app.rag.fallback`)
- Khi Qdrant hoặc GPU không khả dụng, hệ thống tự động chuyển đổi sang quét tìm kiếm tài liệu cục bộ tại `/knowledge_base` mà không gây dừng ứng dụng.

---

## 3. Cấu hình Môi trường (.env)

```env
# Vector Database (Qdrant)
QDRANT_URL=http://qdrant:6333
QDRANT_API_KEY=
QDRANT_COLLECTION=smart_farm_knowledge

# Embedding & RAG Pipeline
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DEVICE=cpu
RERANKER_MODEL=BAAI/bge-reranker-large
RAG_HYBRID_SEARCH=true
RAG_QUERY_DECOMPOSITION=true
RAG_PARENT_EXPANSION=true
RAG_RERANK_ENABLED=true
RAG_CHUNKING_STRATEGY=structure_aware
RAG_MAX_CONTEXT_TOKENS=3500
```

---

## 4. Chạy Kiểm thử và Đo lường Hiệu năng

```bash
# Chạy Unit Tests
python -m unittest discover backend/tests

# Chạy RAG Evaluation Benchmark
cd backend
python -m tests.rag_eval.eval_runner
```
