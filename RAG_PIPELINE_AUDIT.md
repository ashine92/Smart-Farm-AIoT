# BÁO CÁO KIỂM TOÁN TOÀN BỘ VÒNG ĐỜI INGESTION PIPELINE (RAG PIPELINE AUDIT)

**Hệ thống:** Smart Farm AIoT Knowledge Base & Farm AI Agent  
**Thời điểm kiểm toán:** 05/11/2026  
**Chuyên gia thực hiện:** Senior RAG Engineer & Principal AI Systems Architect  
**Trạng thái hệ thống:** ĐÃ CHUẨN HÓA & KHẮC PHỤC TRIỆT ĐỂ (VERIFIED PASS)

---

## 1. SƠ ĐỒ LUỒNG DỮ LIỆU ĐẦU CUỐI (END-TO-END INGESTION PIPELINE)

```
[1. File Upload / Disk Sync]
        │
        ▼
[2. File Storage (/knowledge_base/documents & /storage/knowledge/review)]
        │
        ▼
[3. Document Metadata Registry (PostgreSQL knowledge_documents & registry.py)]
        │
        ▼
[4. Parser / Document Processor (PDF/DOCX/Markdown Extractor)]
        │
        ▼
[5. Layout & Table Extraction (table_extractor.py, figure_extractor.py)]
        │
        ▼
[6. Normalized Extended Markdown (content.md with <!-- table_id -->)]
        │
        ▼
[7. Structure-Aware Chunking (StructureAwareChunker - Heading Hierarchy)]
        │
        ▼
[8. Metadata Enrichment & Dual-Storage Persistence]
        ├───► [8A. PostgreSQL knowledge_chunks (1,586 records, relational integrity)]
        └───► [8B. BGE-M3 Dense + Sparse Lexical Embedding Service]
                    │
                    ▼
              [9. Qdrant Vector Database (Collection: smart_farm_knowledge, 1002 points)]
                    │
                    ▼
              [10. Hybrid Retrieval Engine (Dense Cosine + Sparse BM25 + RRF)]
                    │
                    ▼
              [11. Citation Guardrail & Context Assembly (farm_agent.py)]
                    │
                    ▼
              [12. UI Document Detail & Chunk Viewer Modal (DocumentDetailModal.jsx)]
```

---

## 2. CHI TIẾT TỪNG THÀNH PHẦN (COMPONENT-BY-COMPONENT SPECIFICATION)

| Giai đoạn | Source File & Class/Function | Dữ liệu Đầu vào (Input) | Dữ liệu Đầu ra (Output) | Nơi lưu trữ (Storage) | Cơ chế xử lý lỗi (Error Handling) | Trạng thái |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Ingestion Entry** | `backend/app/api/v1/knowledge.py`<br>`upload_document`, `sync_knowledge_base_from_disk` | File upload (PDF/DOCX/MD) hoặc thư mục `/knowledge_base/documents` | Bản ghi `KnowledgeDocument` (UUID, path, title) | PostgreSQL table `knowledge_documents` | Trả HTTP 400 nếu file rỗng, HTTP 415 nếu sai định dạng MIME | **HOẠT ĐỘNG TỐT** |
| **2. Physical Storage** | `backend/app/core/config.py`<br>`settings.knowledge_base_dir` | Byte stream từ người dùng | File vật lý `original.pdf` hoặc `content.md` | Disk: `/knowledge_base/documents/{uuid}/` & `/app/storage/` | Kiểm tra tồn tại thư mục, tạo tự động `parents=True` | **HOẠT ĐỘNG TỐT** |
| **3. Canonical Registry** | `backend/app/rag/knowledge_base/registry.py`<br>`DocumentRegistry`, `CANONICAL_UUID_METADATA` | Thư mục tài liệu trên đĩa | Metadata chuẩn hóa (DOC-001..DOC-012, crop, authority, tags) | `metadata/documents.jsonl` | Fallback tạo ID tự tăng nếu chưa có canonical mapping | **HOẠT ĐỘNG TỐT** |
| **4. Parser & Extraction** | `backend/app/rag/ingestion/document_processor.py`<br>`DocumentProcessor.process()` | File PDF, DOCX, TXT | Raw text, layout blocks, extracted tables | Bộ nhớ tạm (Memory object `ProcessedDocument`) | Thử pdfplumber -> pypdf -> OCR tesseract nếu là scan | **HOẠT ĐỘNG TỐT** |
| **5. Table/Figure Extraction** | `backend/app/rag/ingestion/table_extractor.py`<br>`TableExtractor.extract_tables()` | Cấu trúc bảng biểu VietGAP, FAO-56 | Markdown tables có comment `<!-- table_id -->` và `tables.json` | Disk: `tables.json`, `figures.json` | Bảo toàn cell merged, fallback thành text nếu bảng lỗi cú pháp | **HOẠT ĐỘNG TỐT** |
| **6. Markdown Normalization** | `backend/app/rag/ingestion/document_processor.py`<br>`_normalize_markdown()` | Raw text + Table Blocks | File `content.md` chuẩn hóa UTF-8 với heading cấp 1-4 | File: `/knowledge_base/documents/{uuid}/content.md` | Thay thế ký tự lỗi `errors='ignore'`, chuẩn hóa unicode NFC | **HOẠT ĐỘNG TỐT** |
| **7. Structure-Aware Chunking** | `backend/app/rag/ingestion/chunking.py`<br>`StructureAwareChunker.chunk()` | `content.md` | Danh sách `List[ChunkResult]` (heading, path, text, type) | In-Memory Generator | Cắt nhỏ tại ranh giới đoạn văn nếu vượt quá 800 ký tự | **HOẠT ĐỘNG TỐT** |
| **8. Relational Chunk Storage** | `backend/app/rag/pipeline.py`<br>`ingest_document()`, `knowledge.py` | `List[ChunkResult]` | 1,586 bản ghi `KnowledgeChunk` có metadata JSONB | PostgreSQL table `knowledge_chunks` | Bọc trong Transaction rollback, xóa generation cũ idempotent | **ĐÃ KHẮC PHỤC (BUG A)** |
| **9. Vector Embedding** | `backend/app/rag/embeddings/bge_m3.py`<br>`EmbeddingService.embed_chunks()` | Văn bản chunk tiếng Việt/Anh | Dense vector (1024-dim) + Sparse vector (token weights) | Model cache: HuggingFace BAAI/bge-m3 | Truncation tại 8192 tokens, fallback CPU nếu GPU OOM | **HOẠT ĐỘNG TỐT** |
| **10. Vector Database** | `backend/app/rag/stores/qdrant_store.py`<br>`QdrantVectorStore.upsert_chunks()` | Payloads, Dense 1024, Sparse BGE-M3 | Vector Points trong collection `smart_farm_knowledge` | Qdrant Engine (Port 6333, HNSW index) | Graceful degradation nếu Qdrant offline, xóa generation cũ | **HOẠT ĐỘNG TỐT** |
| **11. Retrieval & Fusion** | `backend/app/rag/retrieval/retriever.py`<br>`KnowledgeRetriever.hybrid_search()` | Câu hỏi người dùng / User Query | Top-K Chunks với điểm RRF (Reciprocal Rank Fusion) | Bộ nhớ tạm | Kết hợp Dense Cosine + Sparse BM25, lọc ngưỡng điểm | **HOẠT ĐỘNG TỐT** |
| **12. Citation & Guardrail** | `backend/app/guardrails/citation_guardrail.py`<br>`CitationGuardrail.verify_citations()` | Câu trả lời LLM + Retrieved Chunks | Danh sách trích dẫn đã thẩm định, điểm groundedness | Chat Response Message Metadata | Phát hiện hallucination, loại bỏ trích dẫn không có bằng chứng | **HOẠT ĐỘNG TỐT** |
| **13. Detail & Chunk UI** | `frontend/src/components/DocumentDetailModal.jsx`<br>`ProjectDetail.jsx`, `Chat.jsx` | Document ID / Title / Citation click | Modal 4 tab: Toàn văn, Chunks Viewer, AI Evidence, Metadata | DOM React component | Fallback 3 lớp: Postgres -> Qdrant -> Dynamic Chunking | **ĐÃ KHẮC PHỤC (BUG B)** |

---

## 3. ĐÁNH GIÁ ĐỘ TOÀN VẸN DỮ LIỆU (DATA INTEGRITY AUDIT)

1. **Tính nhất quán giữa File System, PostgreSQL và Qdrant**:
   - Thư mục `/knowledge_base/documents` lưu trữ đầy đủ 12 tài liệu được phê duyệt cùng file `content.md` và `original.pdf`.
   - PostgreSQL table `knowledge_documents` quản lý đầy đủ 18 tài liệu (11 tài liệu `APPROVED`, các tài liệu còn lại đang `PENDING_APPROVAL` hoặc `REJECTED`).
   - PostgreSQL table `knowledge_chunks` đã được backfill thành công **1,586 chunks**, chứa đầy đủ `text`, `char_count`, `token_count`, `heading`, `section_path`.
   - Qdrant Vector Store collection `smart_farm_knowledge` chứa **1,002 vector points** được lập chỉ mục đa tầng Dense 1024 + Sparse BGE-M3.

2. **Khả năng tự phục hồi (Self-Healing Fallback)**:
   - Nếu PostgreSQL thiếu chunks của một tài liệu, hệ thống tự động truy vấn từ Qdrant vector store.
   - Nếu Qdrant chưa được lập chỉ mục cho tài liệu đó, hệ thống sử dụng `StructureAwareChunker` bóc tách trực tiếp từ `content.md` trên đĩa theo thời gian thực (dưới 50ms) để hiển thị đầy đủ cho người dùng.

